# Phase 0 Research: No-IP DDNS Plugin

**Date**: 2026-05-29
**Spec**: [spec.md](./spec.md) | **Plan**: [plan.md](./plan.md)

Each entry follows: **Decision / Rationale / Alternatives considered**.

---

## R-001: HTTP client for No-IP API calls

**Decision**: Use `twisted.web.client.Agent` with an explicit
`HTTPConnectionPool` configured for `maxPersistentPerHost=1` and a per-request
`Deferred` chain.

**Rationale**:
- Enigma2 already bundles Twisted and runs its main loop on the Twisted reactor;
  using it for HTTP avoids spawning threads and guarantees non-blocking I/O
  (Constitution §IV).
- `Agent` supports HTTPS, custom headers (User-Agent, Authorization), and
  per-call timeouts via `cancelDeferred` triggered from an `eTimer`.

**Alternatives considered**:
- `urllib.request.urlopen` — REJECTED: blocking; would freeze Enigma2 GUI
  during DNS resolution and TLS handshake.
- `requests` / `httpx` / `aiohttp` — REJECTED: third-party deps forbidden by
  Constitution §I and §Technical Constraints.
- `asyncio` + `aiohttp` — REJECTED: Constitution §Technical Constraints
  forbids `asyncio`; would conflict with the Twisted reactor.
- Background `threading.Thread` wrapping `urllib` — REJECTED: heavier, harder
  to cancel cleanly on plugin uninstall, fights the reactor model.

---

## R-002: Scheduling the periodic updater

**Decision**: Single `eTimer` instance per `UpdaterService` singleton; restart
via `start(interval_ms, singleShot=True)` after each update completes; cancel
via `stop()` on service shutdown and on GUI restart.

**Rationale**:
- `eTimer` is the native Enigma2 scheduling primitive and is testable from
  within the plugin lifecycle.
- One-shot re-arming (rather than periodic mode) keeps the "next fire" clock
  honest after a manual update, a network back-off, or a debug-mode trigger —
  no drift, no stale period.
- Singleton + explicit `stop()` in `prerm`/`sessionend` is the only reliable
  way to satisfy SC-007 (zero timer leaks across 10 GUI restarts).

**Alternatives considered**:
- Twisted `LoopingCall` — REJECTED: leaks across Enigma2 session restarts
  unless explicitly torn down, and the teardown hooks differ across firmwares.
- `task.deferLater` chained recursively — REJECTED: harder to introspect and
  cancel from the UI thread; `eTimer` integrates with the Enigma2 watchdog.

---

## R-003: Provider abstraction shape

**Decision**: Abstract base class `Provider` (in `providers/base.py`) with:
- `id: str` (class attribute, e.g., `"noip"`)
- `display_name: str`
- `default_user_agent: str`
- `build_request(credentials, hostnames) -> (url, headers)`
- `parse_response(http_status, body_text) -> ProviderResult`

Concrete providers register themselves into `providers/registry.py` via a
`register()` call at import time. The updater asks the registry for the
configured provider's id and never imports concrete providers directly.

**Rationale**:
- Satisfies FR-023 (extensibility) and Constitution §VII (modularity) without
  forcing premature abstractions. Each provider has only two pure functions to
  implement; everything else (retry, schedule, logging) is centralized.
- Pure-function design makes provider parsing trivially unit-testable on
  desktop Python without Enigma2 stubs.

**Alternatives considered**:
- Plugin discovery via `pkgutil.iter_modules` — REJECTED: overkill for v1
  (single provider) and adds import surprises in restricted Enigma2 envs.
- Provider stored as serialized config blob — REJECTED: tightly couples config
  schema to provider internals; breaks FR-023's "no silent migration" clause.

---

## R-004: Retry / back-off policy

**Decision**: Token-bucket-style exponential back-off with explicit override
for provider-directed cool-downs:

| Trigger                       | Initial delay | Multiplier | Cap     |
|-------------------------------|--------------:|-----------:|--------:|
| Network/transport error       | 30 s          | 2          | 3600 s  |
| Provider `911`                | 1800 s (30 min) | 1 (flat) | 1800 s  |
| Provider `abuse`              | ∞ (paused; user re-enable required) | — | — |
| Provider `badauth` / `nohost` | ∞ for that hostname (user fix required) | — | — |
| `good` / `nochg`              | back to configured interval | — | — |

**Rationale**:
- Aligns with No-IP's published guidance (do not retry rapidly after `911`;
  never retry after `badauth`/`nohost`/`abuse` without user action).
- Cap of 1 hour on transport errors keeps the plugin responsive when an
  outage ends while not hammering the API.
- FR-013 catch-up update is triggered from the connectivity probe, not the
  back-off timer, so a 1-hour back-off does not delay recovery.

**Alternatives considered**:
- Fixed retry interval — REJECTED: causes thundering-herd patterns on
  shared upstream outages.
- Decorrelated jitter (AWS-style) — REJECTED: marginal benefit at this
  request volume; added complexity not worth it for v1.

---

## R-005: Connectivity probe (network-recovery detection)

**Decision**: Lightweight TCP-connect probe to `dynupdate.no-ip.com:443` every
60 s when the service is in `BACKED_OFF` or `WAITING_FOR_NETWORK` state; uses
`reactor.connectTCP` with `timeout=5`. On success, cancels back-off and
triggers an immediate update.

**Rationale**:
- A successful TCP connect is the cheapest reliable signal that DNS + routing
  + TLS are healthy. Probing only when "interesting" keeps cost negligible.
- Reusing the provider hostname (rather than 8.8.8.8 / 1.1.1.1) avoids false
  positives where the path to a public resolver is up but the No-IP service
  itself is unreachable.

**Alternatives considered**:
- Subscribe to Enigma2 `Network.NetworkChanged` notifier — DEFERRED: API
  surface differs across OpenATV/OpenPLI/DreamOS; we will subscribe **in
  addition to** the probe where the API exists (graceful adapter pattern),
  but the probe is the source of truth.
- ICMP ping — REJECTED: many Enigma2 images run unprivileged and cannot
  raw-socket.

---

## R-006: Credential storage and password masking

**Decision**: Store username in `ConfigText`; store password in `ConfigPassword`
(which provides UI masking automatically). At-rest encryption is NOT attempted
in v1 — the `settings` file on Enigma2 is already protected by filesystem
permissions, and adding a custom symmetric cipher with a key derived from box
data would create a false sense of security (the key would live next to the
ciphertext).

**Rationale**:
- `ConfigPassword` directly satisfies FR-003 (visual masking) without custom
  UI code.
- The threat model is "shoulder-surfing on the receiver", not "filesystem
  forensics" — the latter would require a hardware-rooted key not available
  on commodity STBs.
- Logger redaction (R-008) is the second line of defence.

**Alternatives considered**:
- Symmetric encryption with a key derived from MAC address — REJECTED: trivial
  to reverse on an attacker-owned image; security theatre.
- Storing only an OAuth token — REJECTED: No-IP DDNS API does not support
  OAuth; HTTP Basic is the documented authentication method.

---

## R-007: Hostname validation rules

**Decision**: Accept input as a comma-separated list. Per hostname, validate
against `^(?=.{1,253}$)(?!-)[A-Za-z0-9-]{1,63}(?<!-)(\.[A-Za-z0-9-]{1,63})+$`
(RFC 1123 label rules + at least one dot). Lowercase before sending. Reject
duplicates, empty entries, IDN/punycode in v1 (No-IP hostnames are ASCII).

**Rationale**:
- Catches the common errors (spaces, missing TLD) flagged in Edge Cases
  without inventing an unbounded validator.
- ASCII-only matches No-IP's hostname catalogue.

**Alternatives considered**:
- DNS lookup at save time — REJECTED: blocks the UI and fails on legitimate
  brand-new hostnames not yet propagated.

---

## R-008: Logging and password redaction

**Decision**: Custom `noip.logger` module wrapping `logging.handlers.
RotatingFileHandler` (single file at `/tmp/noip.log`, max 256 KB, 1 backup).
A `RedactionFilter` rewrites any record whose message contains the configured
password to replace it with `***`. The Authorization header is never logged as
a whole; only the username is logged, never the password component, even at
debug level.

**Rationale**:
- Rotation cap protects `/tmp` (typically a small tmpfs).
- Filter-based redaction is centralized — provider code, network code, and
  updater code do not have to remember to scrub. Defence-in-depth on FR-021.

**Alternatives considered**:
- Per-call manual scrubbing — REJECTED: easy to forget; failure mode is
  silent and severe (password leak).
- Syslog — REJECTED: not universally available across target firmwares.

---

## R-009: Autostart registration

**Decision**: Register a `PluginDescriptor` with
`where=[PluginDescriptor.WHERE_AUTOSTART, PluginDescriptor.WHERE_SESSIONSTART]`
in `plugin.py`. The autostart entrypoint reads `config.plugins.noip.autostart`
and only starts the `UpdaterService` singleton when the flag is `True`. On
service start, it cancels any pre-existing `eTimer` referenced via a module-
level weakref to prevent duplicates after GUI restarts.

**Rationale**:
- `WHERE_AUTOSTART` survives reboots; `WHERE_SESSIONSTART` covers GUI restart
  alone. Both are the canonical Enigma2 hooks across OpenATV/OpenPLI/DreamOS.
- Singleton + weakref pattern is the proven recipe for SC-007 (zero leaks).

**Alternatives considered**:
- `/etc/init.d` script — REJECTED by Constitution §V.
- `systemd` unit — REJECTED: not all target firmwares run systemd (DreamOS,
  older OpenPLI).

---

## R-010: Packaging format

**Decision**: Single-architecture-agnostic `.ipk` package (Python sources are
portable). `CONTROL/control` declares
`Package: enigma2-plugin-extensions-noip`, `Architecture: all`,
`Depends: enigma2 (>= 2.7), python3-core`. `postinst` runs `update-rc.d`-free
ConfigElement registration trigger; `prerm` calls `UpdaterService.shutdown()`
to cancel timers cleanly.

**Rationale**:
- `Architecture: all` is correct for a pure-Python plugin and avoids
  ARMv7/MIPS twin-build complexity.
- Aligns with the layout used by the OpenATV/OpenPLI plugin feeds.

**Alternatives considered**:
- Per-arch builds — REJECTED: no native code, no benefit.
- `.tar.gz` install — REJECTED: bypasses the package manager and breaks
  SC-010 (clean uninstall).

---

## R-011: Localization mechanism

**Decision**: GNU gettext via `gettext.translation('enigma2-noip-plugin',
localedir=os.path.join(PLUGIN_PATH, 'locale'), fallback=True)`. All UI strings
wrapped in `_()`. Ship `.pot` template + English `.po`/`.mo`.

**Rationale**:
- Standard Enigma2 idiom; community translators already know the workflow.

**Alternatives considered**: none worth tabulating.

---

## R-012: DreamOS compatibility strategy

**Decision**: Best-effort. Isolate any DreamOS-specific divergence in
`noip/_dreamos_compat.py` (created only if needed during target testing).
`plugin.py` detects DreamOS via `os.path.exists('/etc/dreambox-release')` and
conditionally swaps adapters. Failing tests on DreamOS do NOT block v1 release
provided OpenATV and OpenPLI both pass.

**Rationale**:
- Spec lists DreamOS as a goal; constitution treats it as best-effort.
  Isolation prevents DreamOS bugs from contaminating the supported targets.

**Alternatives considered**:
- Drop DreamOS entirely — REJECTED: user explicitly requested it.
- First-class DreamOS — DEFERRED: would require dedicated CI runner; not
  in v1 scope.

---

## Summary

All `NEEDS CLARIFICATION` items from the Technical Context are resolved.
No new clarifications surfaced during research. Ready for Phase 1 design.

