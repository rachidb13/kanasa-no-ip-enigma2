# Feature Specification: No-IP Dynamic DNS Updater Plugin for Enigma2

**Feature Branch**: `001-noip-ddns-plugin`

**Created**: 2026-05-29

**Status**: Draft

**Input**: User description: "Create a production-ready Enigma2 Dynamic DNS updater plugin for Python 3.12 that integrates with the official No-IP Dynamic DNS API using the user's own No-IP account credentials."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Initial Setup and First Successful Update (Priority: P1)

A satellite-receiver owner with a residential dynamic IP address wants their No-IP
hostname (e.g., `myhome.ddns.net`) to always point at their current WAN IP, so they
can reach their box remotely. They open the plugin from the Enigma2 plugin menu,
enter their No-IP credentials and hostname, save, and trigger a manual update.
Within seconds the screen confirms the update succeeded and displays the current
WAN IP they are now reachable on.

**Why this priority**: This is the core value proposition. Without a working
end-to-end setup and successful first update, the plugin delivers nothing. Every
other capability builds on this foundation.

**Independent Test**: Install the plugin on a clean Enigma2 image, enter valid
No-IP credentials and one hostname, press "Update Now", and verify the screen
displays a success status with current WAN IP and a recent timestamp. Then
confirm via an external DNS lookup that the hostname resolves to the WAN IP.

**Acceptance Scenarios**:

1. **Given** the plugin is freshly installed and unconfigured, **When** the user
   opens the plugin menu entry, **Then** the Setup screen is presented with empty
   username, masked password, hostname list, and a default update interval.
2. **Given** the user enters a valid No-IP username, password, and hostname,
   **When** they save the configuration, **Then** the settings are persisted and
   survive an Enigma2 restart.
3. **Given** valid credentials are saved, **When** the user presses "Update Now",
   **Then** within 30 seconds the screen displays "Update successful", the
   current WAN IP, and the timestamp of the update.
4. **Given** the password field is focused, **When** the user types into it,
   **Then** characters are rendered as masking symbols (e.g., `•`) and the
   plaintext value is never displayed on screen.

---

### User Story 2 - Automatic Background Updates Survive Reboots and Network Drops (Priority: P1)

The same user wants the hostname to stay accurate without manual intervention,
even after a receiver reboot or a brief internet outage. Once configured, the
plugin must update on a schedule, start automatically when the box boots, and
recover gracefully when the connection comes back after a drop.

**Why this priority**: A DDNS service that requires manual updates after every
reboot or outage is unfit for purpose. Autostart + auto-recovery is what
differentiates this from a one-shot script.

**Independent Test**: Configure the plugin, reboot the receiver, wait for the
configured update interval (default 30 minutes — shorten to 1 minute for the
test), and verify from the log that at least one scheduled update occurred
post-boot without user interaction. Then unplug the network cable for 2 minutes,
reconnect, and verify the plugin detects the recovery and performs an update.

**Acceptance Scenarios**:

1. **Given** the plugin is configured and autostart is enabled, **When** the
   receiver reboots, **Then** the updater service starts automatically without
   the user opening the plugin menu.
2. **Given** the updater is running with a 30-minute interval, **When** 30
   minutes elapse, **Then** an update is performed automatically and the result
   is recorded in the status screen and log.
3. **Given** the updater is scheduled to run but the network is unreachable,
   **When** the scheduled time arrives, **Then** the failed attempt is logged
   and a retry is scheduled with exponential back-off (not a tight loop).
4. **Given** the network was down and is now restored, **When** connectivity is
   re-detected, **Then** the plugin performs an update within 60 seconds of
   recovery without requiring an Enigma2 restart.
5. **Given** the updater is running, **When** the user restarts the Enigma2 GUI
   (not the whole box), **Then** no duplicate scheduled updates occur (no timer
   leak).

---

### User Story 3 - Multiple Hostnames Under One Account (Priority: P2)

A power user has registered several No-IP hostnames (e.g.,
`livingroom.ddns.net`, `office.hopto.org`) under the same account and wants all
of them updated to the same WAN IP in a single scheduled run.

**Why this priority**: Common scenario for users running multiple services or
devices behind the same router. Builds directly on US1 without changing the
authentication model.

**Independent Test**: Configure 3 hostnames on the Setup screen, trigger
"Update Now", and verify all 3 hostnames resolve to the current WAN IP
externally, and the status screen shows per-hostname result codes.

**Acceptance Scenarios**:

1. **Given** the user enters multiple comma-separated hostnames in the hostname
   field, **When** they save, **Then** all hostnames are persisted and visible
   on re-opening the Setup screen.
2. **Given** 3 hostnames are configured, **When** an update is triggered,
   **Then** all 3 are updated in a single API call (or sequentially if the
   provider requires) and a per-hostname result is shown.
3. **Given** one hostname returns `nohost` while the others succeed,
   **When** the run completes, **Then** the status screen flags the failing
   hostname distinctly and does not mark the entire run as failed.

---

### User Story 4 - Diagnose Misconfiguration (Priority: P2)

A user has entered the wrong password or a hostname that does not exist on
their account. They want clear, immediate feedback telling them what went
wrong, not a silent failure or a cryptic error code.

**Why this priority**: Reduces support burden and user frustration. Without it,
US1's setup flow is fragile for non-expert users.

**Independent Test**: Enter an obviously wrong password, press "Test
Connection", and verify the screen displays a human-readable message such as
"Authentication failed: please check your username and password" rather than
the raw `badauth` token.

**Acceptance Scenarios**:

1. **Given** the user has entered credentials, **When** they press "Test
   Connection", **Then** within 30 seconds the screen displays one of:
   "Connection OK", "Authentication failed", "Hostname not found", "Account
   blocked — contact No-IP support", or "No internet connection".
2. **Given** an update returns the `abuse` response from the provider,
   **When** the result is processed, **Then** automatic scheduled updates are
   suspended, the user is shown a clear warning, and the next update is only
   re-enabled after manual user action.
3. **Given** an update returns `911` (provider-side outage), **When** the
   result is processed, **Then** the next retry is delayed at least 30 minutes
   per provider guidance.

---

### User Story 5 - Multi-Provider Future-Readiness (Priority: P3)

The user (or a future contributor) wants to use the same plugin with a
different DDNS service (DuckDNS, Dynu, Cloudflare DDNS) without rewriting the
UI or scheduling logic.

**Why this priority**: Not required for v1 release, but the architecture must
not preclude it. Adding a provider should be a contained change.

**Independent Test**: Verify from the Setup screen that a "Provider" selector
field exists and currently lists only "No-IP", with the design documented to
allow drop-in addition of further providers without changes to the UI shell or
scheduler.

**Acceptance Scenarios**:

1. **Given** the Setup screen is open, **When** the user inspects the form,
   **Then** a Provider field is visible showing "No-IP" as the only option in v1.
2. **Given** a hypothetical second provider is added in a future release,
   **When** the user opens Setup, **Then** the Provider selector lists both
   options and selecting a different provider does not break or migrate the
   No-IP configuration silently.

---

### User Story 6 - Operator Observability and Debug Mode (Priority: P3)

A technically inclined user wants to verify what the plugin is doing, inspect
recent update attempts, and enable verbose logging while troubleshooting.

**Why this priority**: Improves trust and supportability; not required for the
primary user flow but valuable for the user community.

**Independent Test**: Enable Debug Mode in Setup, trigger an update, and verify
that the log file contains the request URL (with password redacted), HTTP
status, raw provider response, and a timing summary.

**Acceptance Scenarios**:

1. **Given** Debug Mode is OFF, **When** an update runs, **Then** the log
   contains a one-line summary per update (timestamp, hostname(s), result).
2. **Given** Debug Mode is ON, **When** an update runs, **Then** the log
   contains additional diagnostic lines, but the user's password MUST NEVER
   appear in plaintext in any log file.
3. **Given** the user opens the main plugin screen, **When** the screen
   renders, **Then** the last update result, the last update timestamp, the
   current WAN IP, and the next scheduled update time are visible.

---

### Edge Cases

- **Empty credentials**: User saves with empty username, password, or hostname
  list — the Setup screen must reject save and indicate which field is missing.
- **Whitespace in credentials**: Leading/trailing whitespace in username and
  password must be trimmed before being sent to the provider; whitespace
  inside the password must be preserved.
- **Hostname format**: Invalid hostname syntax (spaces, missing TLD,
  uppercase-only) must be rejected at save time with a clear error.
- **WAN IP unchanged**: When the provider responds `nochg`, this MUST be
  treated as a successful (informational) outcome, not an error.
- **DNS resolution failure for the provider endpoint**: Must be treated as a
  transient network error and trigger back-off, not authentication failure.
- **Clock skew / timezone changes**: Scheduled update times must remain
  consistent across timezone changes and after manual clock adjustments.
- **Plugin uninstall**: All persisted configuration MUST be removed cleanly;
  no orphaned timers or autostart entries left behind.
- **Update interval set to extreme values**: User attempts to set interval to
  zero or to several years — the UI must clamp to a sane range (minimum 1
  minute, maximum 24 hours).
- **Concurrent manual + scheduled update**: If a scheduled update fires while
  a manual update is in flight, the second one must be skipped, not queued
  duplicately.
- **Receiver booted offline**: Autostart must not block boot or busy-loop when
  no network is available; it must wait quietly for connectivity.

## Requirements *(mandatory)*

### Functional Requirements

**Configuration & Setup**

- **FR-001**: The plugin MUST be discoverable and launchable from the standard
  Enigma2 plugin menu.
- **FR-002**: The plugin MUST provide a Setup screen for entering and editing:
  account username/email, account password, one or more hostnames, update
  interval, autostart on/off, and debug mode on/off.
- **FR-003**: The password input MUST be visually masked at all times in the
  UI and MUST NEVER be displayed in plaintext on any screen.
- **FR-004**: All configuration values MUST persist across Enigma2 GUI
  restarts and receiver reboots.
- **FR-005**: The Setup screen MUST validate input before save: username,
  password, and at least one hostname are required; hostnames must match
  standard DNS hostname syntax; update interval must fall within an allowed
  range (1 minute to 24 hours).
- **FR-006**: The user MUST be able to configure multiple hostnames under one
  account, all updated with the same WAN IP.

**Update Operations**

- **FR-007**: The user MUST be able to trigger an "Update Now" action from the
  UI that performs an immediate update and reports the result within 30
  seconds under normal network conditions.
- **FR-008**: The plugin MUST perform automatic updates on the configured
  interval whenever autostart/scheduling is enabled.
- **FR-009**: All network operations MUST be non-blocking with respect to the
  Enigma2 UI: the user MUST be able to navigate, zap, and use other plugins
  while an update is in progress.
- **FR-010**: The plugin MUST integrate with the official No-IP Dynamic DNS
  update endpoint using HTTP Basic Authentication and a configurable
  User-Agent header that identifies the plugin and its version per No-IP's
  published policy.
- **FR-011**: The plugin MUST correctly interpret and act on the following
  provider responses: `good` (success), `nochg` (success, IP unchanged),
  `badauth` (authentication failure — stop retrying, alert user),
  `nohost` (hostname not found — stop retrying that hostname, alert user),
  `911` (provider outage — back off ≥ 30 minutes per provider guidance),
  `abuse` (account flagged — suspend automatic updates, require user action).
- **FR-012**: The plugin MUST implement retry-with-exponential-back-off on
  transient network failures (initial delay 30 s, multiplier 2, cap 1 hour).
- **FR-013**: The plugin MUST detect when the internet connection has been
  restored after a drop and perform a catch-up update within 60 seconds of
  recovery.
- **FR-014**: Concurrent update attempts MUST be prevented: if an update is
  already in progress when another is triggered, the second MUST be skipped
  (not queued).

**Lifecycle**

- **FR-015**: When autostart is enabled, the updater service MUST start
  automatically on receiver boot and MUST survive Enigma2 GUI restarts
  without leaking timers or creating duplicate instances.
- **FR-016**: When autostart is disabled, no background activity MUST occur
  until the user manually triggers an action from the UI.
- **FR-017**: On plugin uninstall, all persisted configuration, scheduled
  timers, and autostart hooks MUST be cleanly removed.

**Status & Observability**

- **FR-018**: A status screen MUST display: current detected WAN IP, last
  update result (per hostname if multiple), last update timestamp, next
  scheduled update time, and current service state (running / stopped /
  suspended).
- **FR-019**: A "Test Connection" action MUST be available that validates
  credentials and network reachability without persisting an update, and
  reports a human-readable result within 30 seconds.
- **FR-020**: The plugin MUST write a log to `/tmp/noip.log` containing one
  line per update with timestamp, hostnames, and outcome.
- **FR-021**: When Debug Mode is enabled, the log MUST include additional
  diagnostic detail (request URL with redacted password, HTTP status code,
  raw provider response, timing). Passwords MUST NEVER appear in plaintext in
  any log file regardless of debug mode.
- **FR-022**: Error messages displayed to the user MUST be in plain language,
  not raw provider response codes (e.g., "Authentication failed" instead of
  `badauth`).

**Extensibility**

- **FR-023**: The configuration UI MUST include a Provider selector field. In
  v1, "No-IP" is the only option; the design MUST allow additional providers
  (DuckDNS, Dynu, Cloudflare DDNS) to be added in future releases without
  changes to the UI shell, the scheduler, or the storage format.

**Localization**

- **FR-024**: All user-facing strings MUST be routed through a localization
  layer so the plugin can be translated; v1 ships with English and provides
  a translation template for additional languages.

### Key Entities *(include if feature involves data)*

- **Account Credentials**: Username/email and password used to authenticate
  with the DDNS provider. Stored encrypted-at-rest where the platform
  supports it; never logged in plaintext; never displayed in the UI.
- **Hostname**: A DNS name registered with the provider that the user wants
  pointed at their WAN IP. Belongs to exactly one Account. Has per-hostname
  last-update result and timestamp.
- **Update Schedule**: Defines the interval between automatic updates and
  whether scheduling is enabled (autostart). One per installation.
- **Update Record**: A point-in-time result of an update attempt; includes
  timestamp, target hostnames, detected WAN IP, provider response code, and
  human-readable status. Kept in a bounded ring buffer (most recent N entries
  visible in the log).
- **Provider**: The DDNS service being used. In v1 a single provider (No-IP);
  the entity exists as an extension point for additional providers.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A first-time user can complete initial setup (open plugin →
  enter credentials → save → first successful update) in under 3 minutes
  on a typical Enigma2 receiver.
- **SC-002**: After autostart is enabled, a configured hostname MUST be
  updated within 90 seconds of receiver boot completing on at least 95% of
  boots over a 30-day observation window (when the network is reachable
  at boot time).
- **SC-003**: With a 30-minute update interval, the configured hostname
  resolves to the correct current WAN IP at least 99% of the time as
  measured by external DNS lookup, excluding intervals where the receiver
  is powered off.
- **SC-004**: Triggering "Update Now" produces a visible status change in
  the UI within 30 seconds under normal network conditions on 99% of
  attempts.
- **SC-005**: Enigma2 UI responsiveness (zap time, menu navigation) is
  indistinguishable from a baseline receiver without the plugin installed,
  measured both during idle and during an active background update.
- **SC-006**: After a simulated 10-minute network outage, the plugin
  recovers and performs a successful update within 60 seconds of
  connectivity restoration in 100% of test runs.
- **SC-007**: No duplicate scheduled updates occur after 10 consecutive
  Enigma2 GUI restarts (zero timer leaks).
- **SC-008**: The plugin's resident memory footprint stays within the
  project's lightweight-memory budget (≤ 8 MB above baseline at steady
  state) on ARMv7/MIPS receivers.
- **SC-009**: 100% of error conditions surfaced to the user are
  human-readable; zero raw provider tokens (e.g., `badauth`, `911`) appear
  in user-facing screens.
- **SC-010**: The installable package installs cleanly on OpenATV ≥ 6.x,
  OpenPLI ≥ 8.x, and DreamOS-based images via the standard package
  manager, and uninstalls cleanly with no residual configuration or
  timers.

## Assumptions

- Target runtime is Python 3.12 on OpenATV ≥ 6.x or OpenPLI ≥ 8.x (Constitution §I, §II).
- DreamOS compatibility is included as a goal but treated as best-effort
  since DreamOS diverges from OpenATV/OpenPLI APIs in places; where a
  DreamOS-specific shim is needed, it MUST live in an isolated adapter
  module and MUST NOT contaminate the OpenATV/OpenPLI code path.
- All network operations use the Enigma2 Twisted reactor or `eTimer`-driven
  state machines; no `asyncio`, no third-party HTTP libraries (Constitution §IV).
- Memory budget is shared with the Enigma2 GUI; plugin overhead MUST stay
  ≤ 8 MB (Constitution §III).
- Configuration is persisted via Enigma2 ConfigElement API exclusively;
  no raw file I/O for settings (Constitution §Technical Constraints).
- Autostart lifecycle is managed via the `config.plugins.noip.autostart`
  ConfigElement, not init.d scripts (Constitution §V).
- The log file location `/tmp/noip.log` is acceptable to users despite
  being volatile across reboots — this is standard practice on Enigma2
  receivers where `/tmp` is the only reliably-writable scratch space and
  flash wear is a concern.
- Users hold their own valid No-IP account; the plugin does not provision
  accounts.
- The plugin does not attempt to detect WAN IP locally beyond what the
  No-IP API returns; the provider's view of the WAN IP is treated as
  authoritative.
- Provider rate limits and User-Agent policy are taken from No-IP's
  published API documentation in effect at v1 release; deviations
  discovered after release will be patched.
- Defaults: update interval = 30 minutes; autostart = ON after first
  successful save; debug mode = OFF.
- v1 ships with English only and a `.pot` translation template; additional
  languages are explicitly out of scope for v1 and may be contributed by the
  community in later releases.
- Distribution is a single `.ipk` package installable via the Enigma2
  package manager; CONTROL files, post-install, and pre-removal scripts
  are bundled.
