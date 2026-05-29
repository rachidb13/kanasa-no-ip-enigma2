"""T021 — NoIPProvider: official No-IP Dynamic DNS API.

Implements the contract defined in contracts/noip-api-contract.md.

Endpoint: https://dynupdate.no-ip.com/nic/update
Authentication: HTTP Basic per FR-010.
Response handling: per FR-011 + ERR_BAD_AGENT.
"""
from __future__ import annotations

import base64
from typing import Sequence
from urllib.parse import quote

from providers.base import Provider, ProviderResult, UpdateOutcome
from providers.registry import register

__all__ = ["NoIPProvider"]

_ENDPOINT = "https://dynupdate.no-ip.com/nic/update"
_DEFAULT_UA = "Enigma2-NoIP-Plugin/1.0 (contact@example.com)"
_911_RETRY_AFTER_S = 1800  # 30 minutes per No-IP guidance
_RAW_TRUNCATE = 512


@register
class NoIPProvider(Provider):
    """Official No-IP Dynamic DNS update provider."""

    id = "noip"
    display_name = "No-IP"
    default_user_agent = _DEFAULT_UA

    # ---------------------------------------------------- build_request --
    def build_request(
        self,
        username: str,
        password: str,
        hostnames: Sequence[str],
        user_agent: str,
    ) -> tuple[str, dict[str, str]]:
        hostlist = ",".join(hostnames)
        url = f"{_ENDPOINT}?hostname={quote(hostlist, safe='')}"
        token = base64.b64encode(
            f"{username}:{password}".encode("utf-8")
        ).decode("ascii")
        headers = {
            "Authorization": f"Basic {token}",
            "User-Agent": user_agent or _DEFAULT_UA,
            "Host": "dynupdate.no-ip.com",
        }
        return url, headers

    # --------------------------------------------------- parse_response --
    def parse_response(
        self,
        http_status: int,
        body_text: str,
        targeted_hostnames: Sequence[str],
    ) -> ProviderResult:
        raw = (body_text or "")[:_RAW_TRUNCATE]
        hosts = list(targeted_hostnames)

        # HTTP status takes precedence for non-200 categories.
        match http_status:
            case 401:
                return ProviderResult(
                    per_hostname={h: UpdateOutcome.ERR_AUTH for h in hosts},
                    raw_truncated=raw,
                )
            case 429:
                return ProviderResult(
                    per_hostname={h: UpdateOutcome.ERR_PROVIDER for h in hosts},
                    retry_after_seconds=_911_RETRY_AFTER_S,
                    raw_truncated=raw,
                )
            case s if 500 <= s < 600:
                return ProviderResult(
                    per_hostname={h: UpdateOutcome.ERR_PROVIDER for h in hosts},
                    retry_after_seconds=_911_RETRY_AFTER_S,
                    raw_truncated=raw,
                )
            case 200:
                return self._parse_200_body(raw, hosts)
            case _:
                return ProviderResult(
                    per_hostname={h: UpdateOutcome.ERR_NETWORK for h in hosts},
                    raw_truncated=raw,
                )

    # -------------------------------------------------------- helpers --
    def _parse_200_body(self, body: str, hosts: list[str]) -> ProviderResult:
        """Parse a 200 OK body into per-hostname outcomes."""
        if not body.strip():
            return ProviderResult(
                per_hostname={h: UpdateOutcome.ERR_UNKNOWN for h in hosts},
                raw_truncated=body,
            )

        lines = [ln.strip() for ln in body.strip().splitlines() if ln.strip()]

        # Defensive: line count must align with hostname count for multi-host
        # responses. If not, mark every hostname ERR_UNKNOWN rather than
        # mis-attributing (Constitution §III — fail safely).
        if len(hosts) > 1 and len(lines) != len(hosts):
            return ProviderResult(
                per_hostname={h: UpdateOutcome.ERR_UNKNOWN for h in hosts},
                raw_truncated=body,
            )

        per_host: dict[str, UpdateOutcome] = {}
        detected_ip: str | None = None
        retry_after: int | None = None

        # Single-hostname → single line (or multiple equal-length).
        if len(hosts) == 1 and len(lines) >= 1:
            outcome, ip = self._parse_line(lines[0])
            per_host[hosts[0]] = outcome
            if ip:
                detected_ip = ip
            if outcome == UpdateOutcome.ERR_PROVIDER:
                retry_after = _911_RETRY_AFTER_S
            return ProviderResult(
                per_hostname=per_host,
                detected_ip=detected_ip,
                retry_after_seconds=retry_after,
                raw_truncated=body,
            )

        for host, line in zip(hosts, lines, strict=False):
            outcome, ip = self._parse_line(line)
            per_host[host] = outcome
            if ip and not detected_ip:
                detected_ip = ip
            if outcome == UpdateOutcome.ERR_PROVIDER:
                retry_after = _911_RETRY_AFTER_S

        return ProviderResult(
            per_hostname=per_host,
            detected_ip=detected_ip,
            retry_after_seconds=retry_after,
            raw_truncated=body,
        )

    @staticmethod
    def _parse_line(line: str) -> tuple[UpdateOutcome, str | None]:
        """Parse one response line into (outcome, optional IP)."""
        if not line:
            return UpdateOutcome.ERR_UNKNOWN, None
        parts = line.split()
        token = parts[0].lower()
        ip = parts[1] if len(parts) >= 2 else None

        match token:
            case "good":
                return UpdateOutcome.OK_UPDATED, ip
            case "nochg":
                return UpdateOutcome.OK_NOCHANGE, ip
            case "nohost" | "notfqdn" | "!donator":
                return UpdateOutcome.ERR_NOHOST, None
            case "badauth":
                return UpdateOutcome.ERR_AUTH, None
            case "badagent":
                return UpdateOutcome.ERR_BAD_AGENT, None
            case "abuse":
                return UpdateOutcome.ERR_ABUSE, None
            case "911":
                return UpdateOutcome.ERR_PROVIDER, None
            case _:
                return UpdateOutcome.ERR_UNKNOWN, None

