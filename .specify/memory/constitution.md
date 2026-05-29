<!-- SYNC IMPACT REPORT
Version change: [unversioned template] → 1.0.0
Added sections:
  - Core Principles (7 principles defined)
  - Technical Constraints
  - Development Workflow
  - Governance
Modified principles: N/A (first ratification)
Removed sections: N/A
Templates updated:
  ✅ .specify/templates/plan-template.md — Constitution Check gates updated
  ✅ .specify/templates/spec-template.md — constraints note added
  ✅ .specify/templates/tasks-template.md — principle-driven task types noted
Deferred TODOs: none
-->

# enigma2-noip-plugin Constitution

## Core Principles

### I. OpenATV / OpenPLI Compatibility

Every component MUST run unmodified on both OpenATV and OpenPLI firmware images.
Dependencies MUST be limited to what is available in the standard Enigma2 Python
environment on both distributions. No third-party IPK packages may be assumed
present at runtime unless explicitly bundled in the plugin package. Code MUST be
validated against the minimum Python runtime shipped with current OpenATV ≥ 6.x
and OpenPLI ≥ 8.x releases before merge.

**Rationale**: The target audience operates heterogeneous receiver farms; a plugin
that silently breaks one firmware variant will cause unrecoverable misconfigurations
in the field.

### II. Python 3.12 Compatibility

All source files MUST be syntactically and semantically valid Python 3.12. No
deprecated or removed APIs (e.g., `distutils`, `asynchat`, `asyncore`) may be used.
Type annotations are ENCOURAGED for public interfaces. Modern syntax (`walrus
operator`, `match/case`) is permitted and preferred where it improves clarity.

**Rationale**: Enigma2 images are converging on Python 3.12; forward-compatible
code avoids emergency rewrites when older runtimes are dropped.

### III. Lightweight Memory Usage

The resident memory footprint of the running plugin MUST NOT exceed **8 MB** above
the Enigma2 baseline at steady state. Object caches MUST be bounded (e.g., ring
buffers, LRU caches with explicit `maxsize`). Large data structures MUST be released
after use; `del` + `gc.collect()` MUST be called where lifetime is ambiguous.
Profile-driven evidence of compliance MUST accompany any PR that adds a new
persistent data structure.

**Rationale**: Enigma2 STBs typically have 256–512 MB total RAM shared across the
GUI, media pipeline, and plugin layer. Memory leaks cause receiver restarts.

### IV. Non-Blocking Network Operations

All network I/O (DNS lookups, HTTP requests to No-IP API, connectivity probes) MUST
be performed asynchronously using Enigma2's Twisted-based reactor or
`eTimer`-driven state machines. Blocking calls (`urllib` I/O, `socket.connect`
without timeout, synchronous `requests`) are FORBIDDEN in the main thread. Timeouts
MUST be set on every outbound connection (default: 10 s connect, 15 s read). Failed
requests MUST be retried with exponential back-off (base 2, cap 3600 s).

**Rationale**: Any blocking call on the Enigma2 main thread freezes the entire GUI
and zap operations, risking watchdog reboots.

### V. Stable Autostart Services

The background update service MUST survive Enigma2 GUI restarts without leaking
timers or duplicate instances. Autostart registration MUST use the official
`config.plugins.noip.autostart` ConfigElement rather than init.d scripts, to
remain compatible with both systemd and sysvinit targets. The service MUST detect
and self-heal stale timer states on startup.

**Rationale**: Receivers are rarely rebooted; a leaked timer firing every 5 minutes
will saturate the No-IP API rate limit and result in account bans.

### VI. Clean Enigma2 UI Integration

All screens MUST inherit from `Screen` and MUST register skins via a standard
`<PluginName>.xml` skin file — not via inline Python strings. Key mappings MUST
follow Enigma2 keymap conventions (`KEY_OK`, `KEY_EXIT`, etc.). Screens MUST NOT
alter global skin variables or monkey-patch `config` namespaces outside their own
`config.plugins.noip.*` subtree.

**Rationale**: Non-standard UI code causes visual breakage with custom skins and
makes the plugin incompatible with future Enigma2 API changes.

### VII. Modular Architecture

The plugin MUST follow the directory layout in `enigma2-noip-plugin/src/`: `noip/`
for domain logic, `ui/` for screens, `locale/` for translations, and `plugin.py`
as the sole Enigma2 entry point. Modules MUST NOT import from `ui/` into `noip/`
(one-way dependency rule). Each module MUST declare `__all__`. New capabilities
MUST be added as new modules, not by expanding existing modules beyond their stated
responsibility.

**Rationale**: Modular boundaries allow `noip/` logic to be tested on a desktop
Python 3.12 environment without an Enigma2 runtime, shortening the feedback loop.

## Technical Constraints

- **Language**: Python 3.12 exclusively.
- **Target platforms**: OpenATV ≥ 6.x, OpenPLI ≥ 8.x on ARMv7/MIPS STBs.
- **Async runtime**: Twisted reactor (bundled with Enigma2); no asyncio event loop.
- **Permitted stdlib**: `os`, `sys`, `re`, `json`, `time`, `logging`, `base64`,
  `hashlib`, `urllib.parse` (URL building only — no blocking I/O).
- **Forbidden at runtime**: `requests`, `httpx`, `aiohttp`, `asyncio`, `distutils`.
- **Locale**: GNU gettext via `gettext.translation()`; `.po`/`.mo` files MUST live
  in `src/locale/<lang>/LC_MESSAGES/enigma2-noip-plugin.mo`.
- **Configuration**: Enigma2 `ConfigElement` API only; no raw file I/O for settings.
- **Logging**: All output MUST route through `noip.logger`; `print()` is FORBIDDEN
  in production code.

## Development Workflow

- Every PR MUST include evidence tested on at least one of OpenATV or OpenPLI
  (screenshot, log excerpt, or CI artefact).
- Memory profile MUST be attached for any PR adding a persistent cache or timer.
- UI changes MUST include a skin XML diff.
- `build.sh` / `Makefile` MUST produce a valid `.ipk` installable via the Enigma2
  package manager.
- Branch naming: `feature/<###>-<slug>` or `fix/<###>-<slug>`.
- Commit messages MUST follow Conventional Commits (`feat:`, `fix:`, `docs:`, etc.).
- `tests/` MUST contain smoke tests for `noip/` modules runnable on desktop Python
  3.12 (`pytest`, no Enigma2 stubs required).

## Governance

This Constitution supersedes all other development guidance for
`enigma2-noip-plugin`. Amendments require:

1. A PR updating this file with a reasoned justification in the PR description.
2. Version increment per the versioning policy below.
3. Corresponding update to any affected template files listed in the Sync Impact
   Report header of this document.

**Versioning policy**:
- MAJOR: Removal or redefinition of an existing principle.
- MINOR: Addition of a new principle or materially expanded constraint.
- PATCH: Wording clarification, typo fix, formatting.

**Compliance review**: Each PR reviewer MUST verify the change does not violate
Principles I–VII before approving. Post-merge violations MUST be addressed in the
next sprint and MUST NOT be deferred more than two iterations.

**Version**: 1.0.0 | **Ratified**: 2026-05-29 | **Last Amended**: 2026-05-29
