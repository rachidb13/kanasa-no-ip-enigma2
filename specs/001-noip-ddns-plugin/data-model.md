# Data Model — No-IP DDNS Plugin

**Date**: 2026-05-29
**Source spec**: [spec.md](./spec.md) §Key Entities

All structures live in-process inside the plugin runtime. Persistent fields
(marked **persisted**) are backed by `ConfigElement` instances; transient
fields (marked **runtime**) live only in the `UpdaterService` singleton.

---

## Entity: AccountCredentials

| Field          | Type            | Persistence | Validation                           |
|----------------|-----------------|-------------|--------------------------------------|
| `username`     | `str`           | persisted (`ConfigText`)     | non-empty after trim; ≤ 100 chars    |
| `password`     | `str`           | persisted (`ConfigPassword`) | non-empty; inner whitespace preserved |
| `provider_id`  | `str`           | persisted (`ConfigSelection`)| must exist in provider registry; v1 default `"noip"` |

**Invariants**:
- Password is NEVER logged in plaintext (R-008) and NEVER rendered unmasked
  (FR-003).
- `username` is lowercased only at request time (some providers are
  case-sensitive on display name but case-insensitive on auth — preserve as
  entered).

---

## Entity: Hostname

| Field            | Type     | Persistence | Validation                              |
|------------------|----------|-------------|-----------------------------------------|
| `name`           | `str`    | persisted (part of `hostnames_csv` `ConfigText`) | RFC 1123 regex (R-007); lowercased; ASCII only |
| `last_result`    | `enum`   | runtime     | one of `UpdateOutcome` (see below)     |
| `last_timestamp` | `int`    | runtime     | epoch seconds; 0 = never updated       |
| `last_message`   | `str`    | runtime     | human-readable summary                  |

**Relationships**: belongs to exactly one `AccountCredentials`. A configuration
holds an ordered, deduplicated list of `Hostname` (1–50). Order is preserved
from user input.

**Persisted shape**: a single CSV string under `config.plugins.noip.hostnames`
(simpler than a `ConfigList` of `ConfigText`s and adequate for the size).

---

## Entity: UpdateSchedule

| Field               | Type   | Persistence                         | Validation              |
|---------------------|--------|-------------------------------------|-------------------------|
| `interval_minutes`  | `int`  | persisted (`ConfigInteger(1..1440)` mapped from minutes) | 1 ≤ x ≤ 1440 |
| `autostart_enabled` | `bool` | persisted (`ConfigYesNo`)           | —                       |
| `debug_enabled`     | `bool` | persisted (`ConfigYesNo`)           | —                       |

**Notes**:
- `interval_minutes` is stored as integer minutes (range 1–1440). UI offers a
  `ConfigSelection` with the common presets (1, 5, 15, 30, 60, 360, 720, 1440)
  plus a custom-entry fallback.

---

## Entity: UpdateRecord

| Field          | Type    | Persistence | Notes                                                                 |
|----------------|---------|-------------|-----------------------------------------------------------------------|
| `timestamp`    | `int`   | runtime     | epoch seconds when the attempt started                                |
| `hostnames`    | `list[str]` | runtime | hostnames targeted                                                    |
| `detected_ip`  | `str \| None` | runtime | WAN IP returned by the provider, or `None` on transport failure   |
| `outcomes`     | `dict[str, UpdateOutcome]` | runtime | per-hostname outcome map                                |
| `provider_raw` | `str`   | runtime     | raw response body (truncated to 512 B); written to log under debug    |
| `summary`      | `str`   | runtime     | human-readable summary for the UI                                     |

Stored in an in-memory `RingBuffer(maxlen=50)`; oldest record evicted on push
(Constitution §III: bounded memory).

---

## Enum: UpdateOutcome

Mapped 1:1 from provider response tokens to a stable internal enum so the UI
never sees raw codes (FR-022):

| Internal value  | Provider token(s) | Retry behaviour                 | UI string (en)                                  |
|-----------------|-------------------|---------------------------------|-------------------------------------------------|
| `OK_UPDATED`    | `good`            | reset to configured interval    | "Update successful"                             |
| `OK_NOCHANGE`   | `nochg`           | reset to configured interval    | "Already up to date"                            |
| `ERR_AUTH`      | `badauth`         | stop all updates for this account | "Authentication failed — check your No-IP credentials" |
| `ERR_BAD_AGENT` | `badagent`        | stop all updates; user must fix User-Agent in Setup | "User-Agent rejected by No-IP — edit User-Agent in Setup" |
| `ERR_NOHOST`    | `nohost`, `notfqdn` | stop updates for this hostname | "Hostname not found on your No-IP account"     |
| `ERR_PROVIDER`  | `911`             | wait ≥ 30 min before retry      | "No-IP service is temporarily unavailable"     |
| `ERR_ABUSE`     | `abuse`           | suspend; require user re-enable | "Account flagged by No-IP — contact support"   |
| `ERR_NETWORK`   | *(transport)*     | exponential back-off            | "No internet connection — retrying"            |
| `ERR_UNKNOWN`   | anything else     | exponential back-off            | "Update failed — see log"                       |

---

## Service: UpdaterService (singleton)

| Field              | Type             | Notes                                              |
|--------------------|------------------|----------------------------------------------------|
| `_state`           | `ServiceState`   | see state machine below                            |
| `_timer`           | `eTimer`         | single instance; one-shot mode                     |
| `_in_flight`       | `Deferred \| None` | non-None ⇒ an update is currently running       |
| `_history`         | `RingBuffer[UpdateRecord]` | bounded to 50                            |
| `_back_off_until`  | `int`            | epoch seconds; 0 = no back-off                     |
| `_current_provider`| `Provider`       | resolved from registry on start                    |

### State machine: `ServiceState`

```
              ┌────────────┐
              │  STOPPED   │  (autostart disabled, plugin idle)
              └─────┬──────┘
                    │ start()
                    ▼
              ┌────────────┐  schedule fires      ┌────────────┐
              │  RUNNING   │ ──────────────────▶  │  UPDATING  │
              └─────┬──────┘                      └─────┬──────┘
        ▲          │                                    │
        │  recovery│                              ┌─────┴─────────────────┐
        │  detected│                              │ good/nochg → RUNNING  │
        │          ▼                              │ 911/network → BACKED_OFF │
   ┌─────────────────────┐                        │ badauth/nohost → RUNNING (per-host) │
   │ WAITING_FOR_NETWORK │ ◀───── transport err   │ abuse → SUSPENDED     │
   └─────────────────────┘                        └────────────────────────┘
              ▲                                          │
              │                                          ▼
              │                                   ┌────────────┐
              └────── probe success ─────────────│ BACKED_OFF │
                                                  └────────────┘
                                                         │
                                                         │  user re-enables
                                                         ▼
                                                  ┌────────────┐
                                                  │ SUSPENDED  │ ─── user action ─▶ RUNNING
                                                  └────────────┘
```

**Transitions**:

| From → To                                | Trigger                                                  |
|------------------------------------------|----------------------------------------------------------|
| `STOPPED → RUNNING`                      | `start()` called (autostart on, or user enables)         |
| `RUNNING → UPDATING`                     | `_timer` fires OR user pressed "Update Now"              |
| `UPDATING → RUNNING`                     | All per-hostname outcomes ∈ {OK_UPDATED, OK_NOCHANGE, ERR_NOHOST, ERR_AUTH per-host}; re-arm timer at configured interval |
| `UPDATING → BACKED_OFF`                  | `ERR_PROVIDER` (911) or `ERR_NETWORK`; set `_back_off_until`; re-arm at back-off delay |
| `UPDATING → SUSPENDED`                   | `ERR_ABUSE`; cancel timer; require user UI action        |
| `BACKED_OFF → UPDATING`                  | `_timer` fires after back-off OR connectivity probe succeeded |
| `RUNNING → WAITING_FOR_NETWORK`          | Pre-update connectivity check fails                       |
| `WAITING_FOR_NETWORK → UPDATING`         | Probe success                                             |
| any → `STOPPED`                          | `shutdown()` called (plugin uninstall or autostart off)  |

**Concurrency rule (FR-014)**: while `_in_flight is not None`, any incoming
trigger (timer fire or user action) returns the existing `Deferred` rather
than starting a second update.

---

## Persisted configuration tree

```
config.plugins.noip.provider          = ConfigSelection(["noip"], default="noip")
config.plugins.noip.username          = ConfigText("", fixed_size=False)
config.plugins.noip.password          = ConfigPassword("", fixed_size=False)
config.plugins.noip.hostnames         = ConfigText("", fixed_size=False)
config.plugins.noip.interval_minutes  = ConfigSelection(["1","5","15","30","60","360","720","1440"], default="30")
config.plugins.noip.autostart         = ConfigYesNo(default=False)
config.plugins.noip.debug             = ConfigYesNo(default=False)
config.plugins.noip.user_agent        = ConfigText("Enigma2-NoIP-Plugin/1.0 (contact@example.com)", fixed_size=False)
config.plugins.noip.last_known_ip     = ConfigText("", fixed_size=False)   # cache for nochg short-circuit
```

All keys live under `config.plugins.noip.*` (Constitution §VI). The
`last_known_ip` is the only runtime-ish value we persist — it lets the plugin
short-circuit a redundant API call after a reboot when the WAN IP has not
changed.

---

## Validation summary (cross-referenced to FRs)

| Validator              | Lives in            | Enforces FR          |
|------------------------|---------------------|----------------------|
| `validate_username`    | `noip.validators`   | FR-005               |
| `validate_password`    | `noip.validators`   | FR-005               |
| `validate_hostname`    | `noip.validators`   | FR-005, FR-006       |
| `validate_hostname_list` | `noip.validators` | FR-005, FR-006, edge case "dedup" |
| `clamp_interval`       | `noip.validators`   | FR-005, edge case "extreme values" |
| `redact_password`      | `noip.logger`       | FR-021               |

These validators are the primary unit-test surface (see plan.md tests/).



