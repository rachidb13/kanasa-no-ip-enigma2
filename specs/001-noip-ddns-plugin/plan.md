# Implementation Plan: No-IP Dynamic DNS Updater Plugin for Enigma2

**Branch**: `001-noip-ddns-plugin` | **Date**: 2026-05-29 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/001-noip-ddns-plugin/spec.md`

## Summary

Deliver a production-ready Enigma2 plugin that keeps one or more No-IP hostnames
pointed at the receiver's current WAN IP. The plugin exposes a Setup screen
(ConfigListScreen) and a Status screen (Screen), runs a non-blocking background
updater driven by `eTimer` with Twisted-based HTTP, persists settings via
`ConfigElement`, and ships as a single installable `.ipk` for OpenATV ≥ 6.x,
OpenPLI ≥ 8.x, and (best-effort) DreamOS. A provider abstraction layer isolates
No-IP behind a contract so DuckDNS / Dynu / Cloudflare DDNS can be added later
without touching UI or scheduler code.

## Technical Context

**Language/Version**: Python 3.12 (mandated by Constitution §II)

**Primary Dependencies**: Enigma2 Twisted reactor (`twisted.web.client.Agent`),
Enigma2 `ConfigElement` API, Enigma2 `eTimer`, GNU gettext for localization.
Standard library only otherwise: `urllib.parse`, `base64`, `re`, `json`,
`logging`, `gc`, `os`.

**Storage**: Enigma2 `ConfigElement` persistence under `config.plugins.noip.*`
(no raw file I/O for settings). Log file at `/tmp/noip.log` (volatile, by
design — flash-wear avoidance).

**Testing**: `pytest` on desktop Python 3.12 with Enigma2 imports stubbed for
the `noip/` modules (provider parser, retry policy, validators, ring buffer).
Smoke run on target image required for UI/lifecycle stories.

**Target Platform**: OpenATV ≥ 6.x, OpenPLI ≥ 8.x on ARMv7/MIPS STBs;
DreamOS best-effort via isolated adapter (Constitution §I).

**Project Type**: Enigma2 plugin (autostart service + UI screens)

**Performance Goals**: Resident memory ≤ 8 MB above baseline at steady state;
"Update Now" UI feedback ≤ 30 s; post-network-recovery update ≤ 60 s; zero UI
blocking during updates (Constitution §III, §IV).

**Constraints**: No `asyncio`; no `requests`/`httpx`/`aiohttp`; no third-party
IPKs at runtime; passwords never logged or displayed in plaintext;
`config.plugins.noip.*` namespace exclusively (Constitution §II, §IV, §VI).

**Scale/Scope**: 1–50 hostnames per installation; update interval 1 min–24 h;
single-receiver deployments through small farms; persistent ring buffer
capped at 50 update records.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| # | Principle | Gate Question | Status |
|---|-----------|--------------|--------|
| I | OpenATV/OpenPLI Compatibility | Stdlib + bundled deps only; validated on both firmwares? | ✅ stdlib + Twisted (bundled) only; DreamOS isolated in adapter |
| II | Python 3.12 Compatibility | All APIs present and non-deprecated in 3.12? | ✅ no `distutils`, no `asynchat`; uses `match/case` for response handling |
| III | Lightweight Memory Usage | ≤ 8 MB overhead; bounded caches? | ✅ ring buffer cap 50; single updater singleton; no caches |
| IV | Non-Blocking Network Operations | Twisted reactor / eTimer; timeouts; back-off? | ✅ `twisted.web.client.Agent` w/ deferred; 10 s connect / 15 s read; exp back-off cap 1 h |
| V | Stable Autostart Services | `config.plugins.noip.autostart` ConfigElement; self-heal? | ✅ `PluginDescriptor.WHERE_AUTOSTART` + ConfigElement; singleton service detects+cancels stale timers on start |
| VI | Clean Enigma2 UI Integration | `Screen` subclass + XML skins; no global pollution? | ✅ `NoIPSetup(ConfigListScreen, Screen)` + `NoIPStatus(Screen)`; skins in `NoIPPlugin.xml`; only `config.plugins.noip.*` |
| VII | Modular Architecture | One-way `noip/ → ui/` rule; `__all__` declared? | ✅ providers/updater/config/logger isolated; ui/ imports from noip/; `__all__` in every module; `plugin.py` is sole entry point |

**Phase 0 gate**: ✅ all pass.
**Phase 1 re-check** (after design): ✅ all pass — no new violations introduced.

## Project Structure

### Documentation (this feature)

```text
specs/001-noip-ddns-plugin/
├── plan.md              # This file (/speckit-plan command output)
├── spec.md              # Feature specification
├── research.md          # Phase 0 output (technology decisions)
├── data-model.md        # Phase 1 output (entities + state)
├── quickstart.md        # Phase 1 output (install + verify)
├── contracts/           # Phase 1 output
│   ├── provider-interface.md
│   ├── noip-api-contract.md
│   └── config-schema.md
├── checklists/
│   └── requirements.md
└── tasks.md             # Phase 2 output (/speckit-tasks — NOT created here)
```

### Source Code (repository root)

```text
enigma2-noip-plugin/
├── src/
│   ├── plugin.py                 # Enigma2 entry point (PluginDescriptor MENU + AUTOSTART)
│   ├── noip/
│   │   ├── __init__.py
│   │   ├── config.py             # ConfigElement schema under config.plugins.noip.*
│   │   ├── logger.py             # /tmp/noip.log writer w/ rotation + redaction
│   │   ├── network.py            # Twisted Agent wrapper, connectivity probe, retry policy
│   │   ├── updater.py            # Updater service singleton + eTimer scheduler
│   │   ├── validators.py         # Hostname + interval + credential validation
│   │   └── ring_buffer.py        # Bounded UpdateRecord history
│   ├── providers/
│   │   ├── __init__.py
│   │   ├── base.py               # Provider abstract contract
│   │   ├── registry.py           # Provider registry (id → class)
│   │   └── noip.py               # NoIPProvider implementation
│   ├── ui/
│   │   ├── __init__.py
│   │   ├── setup_screen.py       # ConfigListScreen for credentials + hostnames + interval
│   │   ├── main_screen.py        # Status screen + Update Now / Test Connection actions
│   │   ├── messages.py           # Provider-code → human-readable string mapping (i18n)
│   │   └── NoIPPlugin.xml        # Skin XML (no inline strings)
│   └── locale/
│       ├── enigma2-noip-plugin.pot
│       └── en/LC_MESSAGES/enigma2-noip-plugin.po
├── tests/
│   ├── test_validators.py
│   ├── test_ring_buffer.py
│   ├── test_noip_provider_parser.py
│   ├── test_retry_policy.py
│   └── test_logger_redaction.py
├── packaging/
│   ├── CONTROL/
│   │   ├── control               # Package metadata
│   │   ├── postinst              # Post-install (register autostart symlink if needed)
│   │   └── prerm                 # Pre-remove (cancel timers, clean ConfigElement)
│   └── ipk-layout/               # Mirrors /usr/lib/enigma2/python/Plugins/Extensions/NoIP/
├── docs/
│   └── screenshots/
├── build.sh
├── Makefile
└── README.md
```

**Structure Decision**: Single Enigma2 plugin project. Source rooted at
`enigma2-noip-plugin/src/` matching the directory tree mandated by Constitution
§VII. Tests live alongside source and run on desktop Python 3.12 without an
Enigma2 runtime — every `noip/` and `providers/` module MUST be importable with
`enigma2` modules stubbed. `ui/` modules are NOT covered by automated tests
(they require an Enigma2 runtime); they get smoke-test coverage via the
quickstart procedure on a real receiver image.

## Complexity Tracking

> No violations. All seven principles pass; this section is intentionally empty.

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| *(none)*  | —          | —                                    |
