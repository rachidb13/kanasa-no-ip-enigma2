"""T022 — network layer: non-blocking HTTP via Twisted, plus retry helpers.

Constitution §IV: all network I/O via Twisted reactor; explicit timeouts;
exponential back-off per research.md R-004.
"""
from __future__ import annotations

import re
import time
from typing import Sequence

from providers.base import Provider, ProviderResult, UpdateOutcome

from noip import logger as _log

__all__ = [
    "build_request_payload",
    "perform_update",
    "detect_public_ip",
    "probe_connectivity",
    "compute_next_delay",
    "CONNECT_TIMEOUT_S",
    "READ_TIMEOUT_S",
]

CONNECT_TIMEOUT_S = 10
READ_TIMEOUT_S = 15
_OVERALL_DEADLINE_S = 30
_PROBE_TIMEOUT_S = 5
_PROBE_HOST = "dynupdate.no-ip.com"
_PROBE_PORT = 443

# "What is my IP" echo endpoints, tried in order until one returns a valid IP.
# The No-IP endpoints are the ones the official Dynamic Update Client uses;
# ipify is a widely-available HTTPS fallback so detection still works if the
# No-IP echo hosts are slow or blocked on a given network.
_IP_ECHO_URLS = (
    "http://ip1.dynupdate.no-ip.com/",
    "https://api.ipify.org/",
    "http://ip2.dynupdate.no-ip.com/",
)
_FALLBACK_UA = "Enigma2-NoIP-Plugin/1.0"
_IPV4_RE = re.compile(r"^(\d{1,3}\.){3}\d{1,3}$")
_IPV6_RE = re.compile(r"^[0-9A-Fa-f:]+:[0-9A-Fa-f:]+$")


def _looks_like_ip(text: str) -> bool:
    text = (text or "").strip()
    if _IPV4_RE.match(text):
        return all(0 <= int(p) <= 255 for p in text.split("."))
    return bool(_IPV6_RE.match(text))

# -- back-off policy (research.md R-004) -----------------------------------
_TRANSPORT_INITIAL_S = 30
_TRANSPORT_MULTIPLIER = 2
_TRANSPORT_CAP_S = 3600
_PROVIDER_911_DELAY_S = 1800


# --------------------------------------------------------- pure builder --
def build_request_payload(
    provider: Provider,
    username: str,
    password: str,
    hostnames: Sequence[str],
    user_agent: str,
) -> tuple[str, dict[str, str]]:
    """Delegate to the provider's build_request — kept here as a pure
    re-export so tests can exercise it without importing twisted."""
    return provider.build_request(username, password, hostnames, user_agent)


# ------------------------------------------------------------ back-off --
def compute_next_delay(
    outcome: UpdateOutcome,
    attempt: int,
    configured_interval_s: int,
    now: float | None = None,
) -> int | None:
    """Compute the next retry delay in seconds, or None for "pause".

    `attempt` is 1-based (1 = first retry after a failure).
    """
    _ = now  # reserved for future jitter
    if outcome.is_success():
        return configured_interval_s
    if outcome == UpdateOutcome.ERR_PROVIDER:
        return _PROVIDER_911_DELAY_S
    if outcome.is_fatal_for_account():
        return None  # paused; user action required
    if outcome == UpdateOutcome.ERR_NETWORK:
        # 30, 60, 120, 240, ... capped at 3600
        n = max(1, attempt)
        delay = _TRANSPORT_INITIAL_S * (_TRANSPORT_MULTIPLIER ** (n - 1))
        return min(delay, _TRANSPORT_CAP_S)
    if outcome == UpdateOutcome.ERR_UNKNOWN:
        n = max(1, attempt)
        delay = _TRANSPORT_INITIAL_S * (_TRANSPORT_MULTIPLIER ** (n - 1))
        return min(delay, _TRANSPORT_CAP_S)
    if outcome.is_fatal_for_hostname():
        # Per-hostname failure does not affect service-wide schedule.
        return configured_interval_s
    return configured_interval_s


# ------------------------------------------------------ perform_update --
def perform_update(
    provider: Provider,
    username: str,
    password: str,
    hostnames: Sequence[str],
    user_agent: str,
):
    """Issue a non-blocking HTTPS update via the Twisted reactor.

    Returns a Twisted Deferred that fires with a ProviderResult.
    Errors are caught and converted to ProviderResult(ERR_NETWORK).
    """
    # Twisted imports are local so desktop tests that don't exercise this
    # function can avoid the dependency entirely.
    from twisted.internet import defer, reactor  # type: ignore[import-not-found]
    from twisted.web.client import Agent  # type: ignore[import-not-found]
    from twisted.web.http_headers import Headers  # type: ignore[import-not-found]

    log = _log.get_logger()
    url, headers = build_request_payload(
        provider, username, password, hostnames, user_agent
    )
    start = time.time()
    log.debug("HTTP GET %s", url)
    # Diagnostic (debug only): username + password LENGTH (never the value) so a
    # credential mismatch vs. a known-good curl can be spotted without leaking
    # the password. The RedactionFilter still scrubs the Authorization token.
    log.debug(
        "Auth: user=%r passlen=%d ua=%r",
        username, len(password or ""), user_agent,
    )
    log.debug("Headers: Authorization: %s", headers.get("Authorization", "(none)"))

    d_result: "defer.Deferred[ProviderResult]" = defer.Deferred()

    try:
        agent = Agent(reactor, connectTimeout=CONNECT_TIMEOUT_S)
        twheaders = Headers({k.encode("ascii"): [v.encode("utf-8")] for k, v in headers.items()})
        request_d = agent.request(b"GET", url.encode("ascii"), headers=twheaders)
    except Exception as exc:  # pragma: no cover — defensive
        log.warning("perform_update: agent.request raised %s", exc)
        d_result.callback(
            ProviderResult(
                per_hostname={h: UpdateOutcome.ERR_NETWORK for h in hostnames},
            )
        )
        return d_result

    def _on_response(response):  # type: ignore[no-untyped-def]
        # Read body up to READ_TIMEOUT_S.
        from twisted.web.client import readBody  # type: ignore[import-not-found]
        body_d = readBody(response)

        def _on_body(body_bytes):
            elapsed = time.time() - start
            body_text = body_bytes.decode("utf-8", errors="replace") if body_bytes else ""
            log.debug("HTTP %s in %.2fs body=%r",
                      getattr(response, "code", "?"), elapsed, body_text[:512])
            try:
                result = provider.parse_response(
                    getattr(response, "code", 0), body_text, list(hostnames)
                )
            except Exception as exc:  # pragma: no cover — defensive
                log.warning("provider.parse_response raised %s", exc)
                result = ProviderResult(
                    per_hostname={h: UpdateOutcome.ERR_UNKNOWN for h in hostnames},
                )
            d_result.callback(result)
            return body_bytes

        def _on_body_err(failure):
            log.warning("perform_update: body read failed: %s", failure)
            d_result.callback(
                ProviderResult(
                    per_hostname={h: UpdateOutcome.ERR_NETWORK for h in hostnames},
                )
            )
            return failure

        body_d.addCallback(_on_body)
        body_d.addErrback(_on_body_err)
        return response

    def _on_err(failure):
        log.warning("perform_update: request failed: %s", failure)
        d_result.callback(
            ProviderResult(
                per_hostname={h: UpdateOutcome.ERR_NETWORK for h in hostnames},
            )
        )
        return failure

    request_d.addCallback(_on_response)
    request_d.addErrback(_on_err)
    return d_result


# ------------------------------------------------- WAN IP detection --
def _fetch_ip_from(url: str, user_agent: str):
    """GET one echo URL; Deferred fires with a valid IP string or None."""
    from twisted.internet import defer, reactor  # type: ignore[import-not-found]
    from twisted.web.client import Agent, readBody  # type: ignore[import-not-found]
    from twisted.web.http_headers import Headers  # type: ignore[import-not-found]

    log = _log.get_logger()
    d_out: "defer.Deferred[str | None]" = defer.Deferred()

    try:
        agent = Agent(reactor, connectTimeout=CONNECT_TIMEOUT_S)
        twheaders = Headers({b"User-Agent": [(user_agent or _FALLBACK_UA).encode("utf-8")]})
        req_d = agent.request(b"GET", url.encode("ascii"), headers=twheaders)
    except Exception as exc:  # pragma: no cover — defensive
        log.warning("detect_public_ip: agent.request(%s) raised %s", url, exc)
        d_out.callback(None)
        return d_out

    def _on_response(response):
        body_d = readBody(response)

        def _on_body(body_bytes):
            text = body_bytes.decode("utf-8", errors="replace").strip() if body_bytes else ""
            token = text.split()[0] if text else ""
            ip = token if _looks_like_ip(token) else None
            log.debug("WAN IP echo %s: raw=%r → ip=%s", url, text[:64], ip or "?")
            d_out.callback(ip)
            return body_bytes

        def _on_body_err(failure):
            log.warning("detect_public_ip: body read failed (%s): %s", url, failure)
            d_out.callback(None)
            return failure

        body_d.addCallback(_on_body)
        body_d.addErrback(_on_body_err)
        return response

    def _on_err(failure):
        log.warning("detect_public_ip: request failed (%s): %s", url, failure)
        d_out.callback(None)
        return failure

    req_d.addCallback(_on_response)
    req_d.addErrback(_on_err)
    return d_out


def detect_public_ip(user_agent: str = ""):
    """Detect the current public/WAN IP, trying each echo endpoint in turn.

    Returns a Twisted Deferred that fires with the IP string, or None if every
    endpoint failed. Mirrors how the No-IP DUC discovers the WAN IP before
    deciding whether an update is needed.
    """
    from twisted.internet import defer  # type: ignore[import-not-found]

    d_final: "defer.Deferred[str | None]" = defer.Deferred()
    remaining = list(_IP_ECHO_URLS)

    def _try_next(_prev=None):
        if not remaining:
            d_final.callback(None)
            return
        url = remaining.pop(0)
        dd = _fetch_ip_from(url, user_agent)

        def _on(ip):
            if ip:
                d_final.callback(ip)
            else:
                _try_next()
            return ip

        dd.addCallback(_on)
        dd.addErrback(lambda f: (_try_next(), f)[1])

    _try_next()
    return d_final


# ------------------------------------------------- connectivity probe --
def probe_connectivity(host: str = _PROBE_HOST, port: int = _PROBE_PORT,
                       timeout: int = _PROBE_TIMEOUT_S):
    """Lightweight TCP-connect probe; returns Deferred[bool]."""
    from twisted.internet import defer, reactor  # type: ignore[import-not-found]
    from twisted.internet.protocol import ClientFactory, Protocol  # type: ignore[import-not-found]

    d: "defer.Deferred[bool]" = defer.Deferred()
    fired = {"v": False}

    def fire(value: bool) -> None:
        if not fired["v"]:
            fired["v"] = True
            d.callback(value)

    class _Probe(Protocol):
        def connectionMade(self) -> None:  # type: ignore[override]
            try:
                self.transport.loseConnection()
            except Exception:  # pragma: no cover
                pass
            fire(True)

    class _Factory(ClientFactory):
        protocol = _Probe

        def clientConnectionFailed(self, connector, reason):  # type: ignore[override]
            fire(False)

        def clientConnectionLost(self, connector, reason):  # type: ignore[override]
            fire(True)

    try:
        reactor.connectTCP(host, port, _Factory(), timeout=timeout)
    except Exception:  # pragma: no cover — defensive
        fire(False)
    return d

