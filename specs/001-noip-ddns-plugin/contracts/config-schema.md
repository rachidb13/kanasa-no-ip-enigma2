# Contract: Persisted Configuration Schema

**Scope**: The exact `ConfigElement` keys under `config.plugins.noip.*` that the
plugin reads and writes. This contract is the boundary between the UI layer
(which binds widgets to these keys) and the updater/provider layers (which
consume them).

**Spec reference**: FR-002 … FR-005, FR-008, FR-015, FR-016, FR-020,
Constitution §VI (namespace isolation).

---

## Namespace

All keys live exclusively under:

```
config.plugins.noip.*
```

The plugin MUST NOT read or write any other `config.*` subtree (Constitution §VI).

---

## Keys

| Key                                       | Type                | Default                                                | Notes                                                |
|-------------------------------------------|---------------------|--------------------------------------------------------|------------------------------------------------------|
| `config.plugins.noip.provider`            | `ConfigSelection`   | `"noip"`                                               | Choices populated from `providers.registry.all_display()`. |
| `config.plugins.noip.username`            | `ConfigText`        | `""`                                                   | Trimmed at read time.                                |
| `config.plugins.noip.password`            | `ConfigPassword`    | `""`                                                   | UI-masked (FR-003).                                  |
| `config.plugins.noip.hostnames`           | `ConfigText`        | `""`                                                   | Comma-separated; parsed by `validators.parse_hostname_list`. |
| `config.plugins.noip.interval_minutes`    | `ConfigSelection`   | `"30"`                                                 | String values; converted to int at read time. Range 1–1440. |
| `config.plugins.noip.autostart`           | `ConfigYesNo`       | `False`                                                | Controls whether `WHERE_AUTOSTART` hook starts service. |
| `config.plugins.noip.debug`               | `ConfigYesNo`       | `False`                                                | Controls log verbosity (FR-021).                     |
| `config.plugins.noip.user_agent`          | `ConfigText`        | `"Enigma2-NoIP-Plugin/1.0 (contact@example.com)"`      | User MAY edit per No-IP policy.                      |
| `config.plugins.noip.last_known_ip`       | `ConfigText`        | `""`                                                   | Runtime cache; persisted only to optimize boot.      |

---

## Read/write rules

1. **Read path** (any consumer):
   - `from Components.config import config`
   - Access via `config.plugins.noip.<key>.value`
   - Apply trim/parse rules per the table.

2. **Write path** (UI only):
   - Setup screen mutates values via the standard `ConfigListScreen`
     mechanism (`keySave()`).
   - On successful save, `config.plugins.noip.save()` is called and the
     `Updater` is notified via a single callback so it can re-arm timers
     with the new interval.

3. **`last_known_ip` write path** (updater only):
   - Updated immediately after every `OK_UPDATED` or `OK_NOCHANGE` outcome
     with a `detected_ip`.
   - Used at boot time to short-circuit a redundant first call to the
     provider when WAN IP is unchanged (saves 1 API hit and avoids
     unnecessary `nochg` counter increments).

---

## Migration / uninstall

- **Migration**: On plugin upgrade, missing keys take their defaults; no
  destructive migrations are anticipated in v1.
- **Uninstall** (FR-017, SC-010): the `prerm` script:
  1. Calls `UpdaterService.shutdown()` to cancel the `eTimer`.
  2. Removes all `config.plugins.noip.*` entries via the plugin manager's
     `removeNotifier` + `del` pattern.
  3. Calls `config.save()`.
  4. Removes the `/tmp/noip.log` file if present.

---

## Validation summary

Every key has an associated validator in `noip.validators` that the Setup
screen MUST call before `keySave()`:

| Key                     | Validator               |
|-------------------------|-------------------------|
| `username`              | `validate_username`     |
| `password`              | `validate_password`     |
| `hostnames`             | `validate_hostname_list`|
| `interval_minutes`      | `clamp_interval`        |
| `user_agent`            | `validate_user_agent`   |
| `provider`              | (membership in `providers.registry.all_ids()`) |

`autostart`, `debug`, and `last_known_ip` need no further validation
beyond their `ConfigElement` type constraints.

---

## Stability promise

Key names and their types form a **public contract** between plugin versions.
Renames or type changes require a MAJOR version bump (per Constitution
versioning policy) and a documented migration path in `prerm`/`postinst`.

