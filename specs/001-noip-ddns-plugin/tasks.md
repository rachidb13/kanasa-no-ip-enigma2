---

description: "Task list for No-IP DDNS Plugin implementation"
---

# Tasks: No-IP Dynamic DNS Updater Plugin for Enigma2

**Input**: Design documents from `/specs/001-noip-ddns-plugin/`

**Prerequisites**: plan.md (âœ…), spec.md (âœ…), research.md (âœ…), data-model.md (âœ…), contracts/ (âœ…), quickstart.md (âœ…)

**Tests**: INCLUDED â€” the original feature brief lists explicit testing requirements (successful update, invalid credentials, network outage, repeated updates, boot autostart, hostname validation, multiple hostnames), so test tasks are generated per user story and in the foundational/polish phases.

**Organization**: Tasks are grouped by user story (US1â€“US6, in spec priority order P1 â†’ P3) so each story can be implemented, tested, and delivered as an independent MVP increment.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no incomplete dependencies)
- **[Story]**: Maps the task to its user story (US1â€¦US6) â€” present only in Phase 3+
- File paths are absolute relative to repo root: `enigma2-noip-plugin/...`

## Path conventions

Single Enigma2 plugin project; source rooted at `enigma2-noip-plugin/src/`, tests at `enigma2-noip-plugin/tests/`, packaging at `enigma2-noip-plugin/packaging/` (per plan.md "Source Code").

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Project skeleton, tooling, and build harness â€” no business logic yet.

- [X] T001 Verify the directory tree from plan.md "Source Code" exists under `enigma2-noip-plugin/`; create any missing folders: `src/noip/`, `src/providers/`, `src/ui/`, `src/locale/en/LC_MESSAGES/`, `tests/`, `packaging/CONTROL/`, `packaging/ipk-layout/`, `docs/screenshots/`
- [X] T002 [P] Create empty `__init__.py` files in `enigma2-noip-plugin/src/noip/__init__.py`, `enigma2-noip-plugin/src/providers/__init__.py`, `enigma2-noip-plugin/src/ui/__init__.py` with `__all__ = []` placeholders
- [X] T003 [P] Create `enigma2-noip-plugin/pyproject.toml` with `[tool.pytest.ini_options]` pointing `testpaths = ["tests"]` and `pythonpath = ["src"]`; add minimal `[project]` metadata (`name = "enigma2-noip-plugin"`, `requires-python = ">=3.12"`)
- [X] T004 [P] Create `enigma2-noip-plugin/tests/conftest.py` that registers a `pytest` fixture stubbing the `enigma2` and `Components.config` imports so `noip/` and `providers/` modules import cleanly on desktop Python 3.12
- [X] T005 [P] Create `enigma2-noip-plugin/.gitignore` covering `__pycache__/`, `.venv/`, `dist/`, `build/`, `*.mo`, `.pytest_cache/`
- [X] T006 [P] Write `enigma2-noip-plugin/build.sh` (bash) and `enigma2-noip-plugin/Makefile` with targets `ipk`, `clean`, `test`, `locale` (Makefile delegates to `build.sh` where appropriate); both produce `dist/enigma2-plugin-extensions-noip_1.0.0_all.ipk`
- [X] T007 [P] Create `enigma2-noip-plugin/src/locale/enigma2-noip-plugin.pot` translation template skeleton with `msgid ""`/`msgstr ""` header
- [X] T008 [P] Copy POT to `enigma2-noip-plugin/src/locale/en/LC_MESSAGES/enigma2-noip-plugin.po` (English passthrough)

**Checkpoint**: `pytest tests/` runs (zero tests yet, exits 0). `make ipk` may stub-fail until Phase 9 â€” that's OK.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core infrastructure that MUST be complete before ANY user story can be implemented. Covers logging, configuration schema, validation, the provider contract, and the ring buffer â€” all of which are consumed by every user story.

**âš ï¸ CRITICAL**: No user story work can begin until this phase is complete.

### Foundational tests (write FIRST, ensure they FAIL before implementation) âš ï¸

- [X] T009 [P] Write `enigma2-noip-plugin/tests/test_validators.py` covering `validate_username` (empty rejection, trim), `validate_password` (empty rejection, inner-whitespace preservation), `validate_hostname` (RFC 1123 regex per research.md R-007: accept `a.example.com`, reject `bad host.com`, `UPPER.COM`, single-label `localhost`), `validate_hostname_list` (CSV parsing, dedup, â‰¤ 50 entries), `clamp_interval` (1 â‰¤ x â‰¤ 1440)
- [X] T010 [P] Write `enigma2-noip-plugin/tests/test_ring_buffer.py` covering `RingBuffer(maxlen=50)`: push 60 records â†’ exactly 50 retained (oldest evicted), `latest()` returns most recent, iteration order is newestâ†’oldest, memory release after `clear()`
- [X] T011 [P] Write `enigma2-noip-plugin/tests/test_logger_redaction.py` covering `RedactionFilter`: log record containing the configured password is rewritten to `***`; Authorization header value never appears in any rendered record; non-password log lines pass through unchanged
- [X] T012 [P] Write `enigma2-noip-plugin/tests/test_provider_contract.py` implementing conformance tests C-001â€¦C-007 from `contracts/provider-interface.md`; parameterize over every class registered in `providers.registry`

### Foundational implementation

- [X] T013 [P] Implement `enigma2-noip-plugin/src/noip/validators.py` with `validate_username`, `validate_password`, `validate_hostname` (regex from research.md R-007), `validate_hostname_list` (CSV split, lowercase, dedup, max 50), `clamp_interval(int) -> int`, `validate_user_agent(str) -> str`; declare `__all__`; all functions pure and free of Enigma2 imports
- [X] T014 [P] Implement `enigma2-noip-plugin/src/noip/ring_buffer.py` as a `collections.deque(maxlen=N)`-backed class `RingBuffer` with `push()`, `latest()`, `__iter__` (newest first), `__len__`, `clear()`; declare `__all__`
- [X] T015 [P] Implement `enigma2-noip-plugin/src/noip/logger.py`: module-level `get_logger()` returns a `logging.Logger` with `RotatingFileHandler("/tmp/noip.log", maxBytes=256*1024, backupCount=1)`, INFO level by default, DEBUG when `config.plugins.noip.debug` is set; attaches a `RedactionFilter` that scrubs the password and the `Authorization` header value; provides `set_debug(bool)` and `set_redaction_password(str)` helpers; declare `__all__`; NO `print()` anywhere (Constitution Â§Technical Constraints)
- [X] T016 [P] Implement `enigma2-noip-plugin/src/providers/base.py` per `contracts/provider-interface.md`: `ProviderResult` frozen dataclass, `Provider` ABC with `id`, `display_name`, `default_user_agent`, `build_request()`, `parse_response()`; also define `UpdateOutcome` enum here with the 9 values from data-model.md (`OK_UPDATED`, `OK_NOCHANGE`, `ERR_AUTH`, `ERR_BAD_AGENT`, `ERR_NOHOST`, `ERR_PROVIDER`, `ERR_ABUSE`, `ERR_NETWORK`, `ERR_UNKNOWN`); declare `__all__`
- [X] T017 Implement `enigma2-noip-plugin/src/providers/registry.py` per `contracts/provider-interface.md`: `register()` decorator, `get(id)`, `all_ids()`, `all_display()`; declare `__all__` (depends on T016)
- [X] T018 Implement `enigma2-noip-plugin/src/noip/config.py` defining the full `config.plugins.noip.*` tree per `contracts/config-schema.md` (provider, username, password, hostnames, interval_minutes, autostart, debug, user_agent, last_known_ip); guard import-time effects so it works under the test-time stubs; expose `attach_save_notifier(callback)` for the updater to be notified on save; declare `__all__` (depends on T017 so it can read the registry for the `provider` ConfigSelection choices)

**Checkpoint**: T009â€“T012 pass; `pytest tests/test_validators.py tests/test_ring_buffer.py tests/test_logger_redaction.py` is green. Foundation ready â€” user stories can now begin in parallel.

---

## Phase 3: User Story 1 â€” Initial Setup and First Successful Update (Priority: P1) ðŸŽ¯ MVP

**Goal**: User installs the plugin, opens it from the Enigma2 menu, enters No-IP credentials + one hostname, saves, presses "Update Now", and sees a success status with the current WAN IP within 30 s.

**Independent Test**: Quickstart Â§5 â€” Install on a clean image, configure with valid credentials + one hostname, press Update Now, verify success status and timestamp; then `nslookup` confirms hostname resolves to the WAN IP.

### Tests for User Story 1 âš ï¸

- [X] T019 [P] [US1] Write `enigma2-noip-plugin/tests/test_noip_provider_parser.py` implementing fixtures T-NIP-01 â€¦ T-NIP-10 from `contracts/noip-api-contract.md` PLUS a new fixture `T-NIP-11` (`200` + body `badagent` â†’ `ERR_BAD_AGENT`); assert `parse_response` returns the expected `UpdateOutcome` per fixture; assert `build_request` produces an `https://dynupdate.no-ip.com/nic/update?hostname=...` URL with `Authorization: Basic <b64>` and the configured `User-Agent` header; assert password never appears in `raw_truncated`
- [X] T020 [P] [US1] Write `enigma2-noip-plugin/tests/test_network_request_builder.py` covering the pure URL/header builder in `noip.network` (separate from Twisted I/O): correct query encoding of single hostname, correct Basic-auth header for username/password with special characters (`:`, `@`, spaces)

### Implementation for User Story 1

- [X] T021 [P] [US1] Implement `enigma2-noip-plugin/src/providers/noip.py`: `NoIPProvider(Provider)` with `id="noip"`, `display_name="No-IP"`, `default_user_agent="Enigma2-NoIP-Plugin/1.0 (contact@example.com)"`; `build_request()` URL-quotes the comma-joined hostname list and builds the Basic-auth header via `base64.b64encode`; `parse_response()` implements the full token table from `contracts/noip-api-contract.md` including the dedicated `badagent â†’ ERR_BAD_AGENT` mapping (uses `match/case` per research.md R-002), handles HTTP 401/429/5xx mapping; registers itself via `@register`; ensure module is imported from `providers/__init__.py` so registration runs at plugin load; declare `__all__`
- [X] T022 [US1] Implement `enigma2-noip-plugin/src/noip/network.py` with: (a) pure helper `build_request_payload(provider, username, password, hostnames, user_agent) -> (url, headers)` delegating to the provider; (b) `perform_update(provider, credentials, hostnames, user_agent) -> Deferred[ProviderResult]` using `twisted.web.client.Agent` with 10 s connect / 15 s read timeouts per research.md R-001; (c) error handling that converts transport failures into `ProviderResult` with all-`ERR_NETWORK` outcomes; declare `__all__` (depends on T016, T021)
- [X] T023 [US1] Implement minimal `enigma2-noip-plugin/src/noip/updater.py` `UpdaterService` singleton with `request_update_now() -> Deferred[UpdateRecord]`: enforces single-flight (FR-014) using an `_in_flight` attribute; on completion pushes an `UpdateRecord` to the `RingBuffer`; updates `config.plugins.noip.last_known_ip`; surfaces the record via a notifier callback for the UI; declare `__all__` (depends on T014, T015, T018, T021, T022). Scheduling is deferred to US2.
- [X] T024 [P] [US1] Create `enigma2-noip-plugin/src/ui/NoIPPlugin.xml` skin file with two screens: `<screen name="NoIPSetup">` (ConfigList widget) and `<screen name="NoIPStatus">` (labels for WAN IP, last update result, last update timestamp, next update, action key colors); no inline strings (Constitution Â§VI)
- [X] T025 [US1] Implement `enigma2-noip-plugin/src/ui/messages.py` mapping `UpdateOutcome` â†’ human-readable string per the table in data-model.md (covering all 9 outcomes including the dedicated `ERR_BAD_AGENT` message "User-Agent rejected by No-IP â€” edit User-Agent in Setup"); all strings wrapped in `_()` for i18n; declare `__all__`
- [X] T026 [US1] Implement `enigma2-noip-plugin/src/ui/setup_screen.py` `NoIPSetup(ConfigListScreen, Screen)`: binds all keys from `noip.config` to ConfigList entries (provider selector, username `ConfigText`, password `ConfigPassword` masked per FR-003, hostnames CSV, interval `ConfigSelection`, autostart `ConfigYesNo`, debug `ConfigYesNo`, user_agent `ConfigText`); calls validators from `noip.validators` on `keySave()` and aborts save with a MessageBox on invalid input; on successful save calls `config.plugins.noip.save()` and notifies the updater; declare `__all__`; skin name `NoIPSetup` (depends on T013, T018, T024, T025)
- [X] T027 [US1] Implement `enigma2-noip-plugin/src/ui/main_screen.py` `NoIPStatus(Screen)`: subscribes to `UpdaterService` notifier; renders current WAN IP from `last_known_ip`, last `UpdateRecord` summary, last update timestamp; yellow key bound to "Update Now" â†’ invokes `UpdaterService.request_update_now()`, disables the key while in flight to honor FR-014; on completion refreshes the labels; declare `__all__`; skin name `NoIPStatus` (depends on T023, T025)
- [X] T028 [US1] Implement `enigma2-noip-plugin/src/plugin.py` minimal entry point: `PluginDescriptor(name="No-IP DDNS", description="Dynamic DNS updater for No-IP", where=PluginDescriptor.WHERE_PLUGINMENU, icon="icon.png", fnc=lambda session, **kw: session.open(NoIPSetup))`; expose `Plugins(**kwargs)` per Enigma2 plugin loader convention; ensures `providers/__init__.py` is imported at module load so `NoIPProvider` is registered (depends on T026)

**Checkpoint**: T019, T020 pass. On a real receiver: install â†’ Menu â†’ Plugins â†’ No-IP â†’ enter credentials â†’ Update Now â†’ see success in â‰¤ 30 s. SC-001, SC-004, SC-009 verifiable.

---

## Phase 4: User Story 2 â€” Autostart + Scheduled Updates + Network Recovery (Priority: P1)

**Goal**: After the receiver boots (or the GUI restarts), the plugin updates on schedule without user interaction; back-off on failures; immediate catch-up update when network is restored.

**Independent Test**: Quickstart Â§7 and Â§8 â€” Reboot the receiver, wait for boot, observe a log line within ~90 s; unplug network for 2 min, reconnect, observe a new successful update within 60 s of reconnection.

### Tests for User Story 2 âš ï¸

- [X] T029 [P] [US2] Write `enigma2-noip-plugin/tests/test_retry_policy.py` covering the back-off table from research.md R-004: transport error sequence yields delays 30, 60, 120, 240, â€¦ capped at 3600 s; `911` yields a flat 1800 s; `abuse` returns `None` (paused); `good`/`nochg` resets to configured interval; deterministic given a fixed `time.time()`
- [X] T030 [P] [US2] Write `enigma2-noip-plugin/tests/test_updater_state_machine.py` covering the `ServiceState` transitions from data-model.md (STOPPEDâ†’RUNNING, RUNNINGâ†’UPDATING, UPDATINGâ†’BACKED_OFF on ERR_NETWORK, BACKED_OFFâ†’UPDATING on probe success, anyâ†’STOPPED on shutdown); use an injected fake clock and a fake `Deferred`-returning network function so the test runs without Twisted reactor
- [X] T031 [P] [US2] Write `enigma2-noip-plugin/tests/test_singleflight.py` proving that calling `request_update_now()` twice concurrently returns the same in-flight `Deferred` (no second HTTP call); proves the post-completion timer is armed exactly once

### Implementation for User Story 2

- [X] T032 [P] [US2] Add `compute_next_delay(outcome, attempt, configured_interval_s, now) -> int|None` to `enigma2-noip-plugin/src/noip/network.py` (or a new `enigma2-noip-plugin/src/noip/retry.py` if cleaner) implementing the policy from research.md R-004; pure function, used by both the updater and unit tests; declare `__all__`
- [X] T033 [P] [US2] Add `probe_connectivity(host="dynupdate.no-ip.com", port=443, timeout=5) -> Deferred[bool]` to `enigma2-noip-plugin/src/noip/network.py` using `reactor.connectTCP`; never raises, always resolves with bool
- [X] T034 [US2] Extend `enigma2-noip-plugin/src/noip/updater.py` with full state machine + `eTimer` integration: add `_state: ServiceState`, `_timer: eTimer`, `_back_off_until: int`; implement transitions per data-model.md; on every transition into `RUNNING` or `BACKED_OFF` re-arm `_timer` in one-shot mode using `compute_next_delay`; on transition into `WAITING_FOR_NETWORK` start a 60-s repeating `probe_connectivity` cycle that, on success, fires an immediate update (satisfies FR-013, SC-006); add `start()`, `shutdown()`, and `notify_config_changed()` methods; ensure `start()` cancels any pre-existing timer referenced via module-level weakref per research.md R-009 (depends on T023, T032, T033)
- [X] T035 [US2] Extend `enigma2-noip-plugin/src/plugin.py` to register a second `PluginDescriptor` with `where=[PluginDescriptor.WHERE_AUTOSTART, PluginDescriptor.WHERE_SESSIONSTART]`; the autostart fn reads `config.plugins.noip.autostart` and, if True, calls `UpdaterService.instance().start()`; if False, does nothing; on `WHERE_SESSIONSTART` first call `UpdaterService.instance().shutdown()` then re-`start()` to self-heal stale timers (Constitution Â§V, SC-007) (depends on T028, T034)
- [X] T036 [US2] Wire the Setup screen to call `UpdaterService.instance().notify_config_changed()` after successful save in `enigma2-noip-plugin/src/ui/setup_screen.py` so interval changes take effect immediately without reboot; if `autostart` toggled OFF call `shutdown()`, if toggled ON call `start()` (depends on T026, T034)
- [X] T037 [US2] Update `enigma2-noip-plugin/src/ui/main_screen.py` to display the **next scheduled update time** computed from `UpdaterService._timer` / `_back_off_until`, and the **service state** label (Running / Backed off / Waiting for network / Suspended / Stopped) (depends on T027, T034)

**Checkpoint**: T029â€“T031 pass. On a real receiver: reboot, then no-user-interaction update visible in `/tmp/noip.log` within 90 s; pull-and-replug network â†’ new update within 60 s; restart Enigma2 GUI 10Ã— â†’ no duplicate timer fires (SC-007).

---

## Phase 5: User Story 3 â€” Multiple Hostnames Under One Account (Priority: P2)

**Goal**: User enters 2â€“50 comma-separated hostnames; one scheduled run updates all of them in a single API call; per-hostname result is shown distinctly; one failing hostname does not mark the entire run as failed.

**Independent Test**: Quickstart-equivalent â€” configure 3 hostnames, press Update Now, verify all 3 resolve externally to the WAN IP and the status screen shows per-hostname outcomes.

### Tests for User Story 3 âš ï¸

- [X] T038 [P] [US3] Extend `enigma2-noip-plugin/tests/test_noip_provider_parser.py` with a test for fixture `T-NIP-10` (multi-line mixed response): 3 hostnames, body `good 1.2.3.4\nnochg 1.2.3.4\nnohost` â†’ exactly the expected per-hostname mapping; positional alignment matches input order
- [X] T039 [P] [US3] Extend `enigma2-noip-plugin/tests/test_validators.py` with `validate_hostname_list` cases: 50 hostnames accepted; 51 rejected; duplicates collapsed; mixed whitespace tolerated; an invalid hostname in position 2 of 3 produces an aggregate error naming that hostname

### Implementation for User Story 3

- [X] T040 [US3] Verify `NoIPProvider.parse_response` in `enigma2-noip-plugin/src/providers/noip.py` already handles multi-line bodies via positional alignment with `targeted_hostnames`; add explicit guard: if the number of response lines â‰  number of targeted hostnames, fall back to mapping all to `ERR_UNKNOWN` and log a warning (Constitution Â§III â€” fail safely, not silently)
- [X] T041 [US3] Update `enigma2-noip-plugin/src/ui/main_screen.py` to render a per-hostname result table when more than one hostname is configured (one row per hostname with name, outcome string from `ui/messages.py`, last-update timestamp); a single-failing hostname displays in a warning color but the overall service state remains RUNNING (depends on T037)
- [X] T042 [US3] Update `enigma2-noip-plugin/src/noip/updater.py` to maintain per-hostname `last_result`/`last_timestamp`/`last_message` fields on each `Hostname` (data-model.md Â§Hostname) so the UI can display them; `UpdateRecord.outcomes` retains the per-hostname dict (depends on T034)
- [X] T043 [US3] Update `enigma2-noip-plugin/src/ui/NoIPPlugin.xml` skin to define a `<widget>` for the per-hostname result list (use Enigma2 `MenuList` or `eListbox` style); ensure layout degrades gracefully when only one hostname is configured (depends on T024)

**Checkpoint**: T038â€“T039 pass. On a real receiver with 3 hostnames: all 3 resolve externally; status screen shows per-hostname result; killing one hostname in the No-IP web UI causes only that row to show `nohost` while others remain green.

---

## Phase 6: User Story 4 â€” Diagnose Misconfiguration (Priority: P2)

**Goal**: User gets clear, human-readable feedback for wrong credentials, missing hostnames, provider outages, and account abuse â€” no raw provider tokens leak to the UI.

**Independent Test**: Quickstart Â§9 â€” enter wrong password, press Test Connection, see "Authentication failed â€” check your No-IP credentials" within 30 s; force `abuse` response, observe automatic updates are suspended.

### Tests for User Story 4 âš ï¸

- [X] T044 [P] [US4] Write `enigma2-noip-plugin/tests/test_message_mapping.py` asserting every `UpdateOutcome` value (all 9 including `ERR_BAD_AGENT`) maps to a non-empty human-readable string in `ui/messages.py`, and that NO raw provider token (`badauth`, `badagent`, `nohost`, `911`, `abuse`, `notfqdn`) appears in any returned string (FR-022, SC-009)
- [X] T045 [P] [US4] Extend `enigma2-noip-plugin/tests/test_updater_state_machine.py` with: `ERR_ABUSE` transitions to `SUSPENDED` and cancels the timer; `ERR_PROVIDER` (911) schedules next attempt â‰¥ 1800 s away; SUSPENDED state ignores `_timer` fires until `start()` is re-invoked after user action

### Implementation for User Story 4

- [X] T046 [US4] Add `UpdaterService.instance().test_connection() -> Deferred[UpdateOutcome]` method to `enigma2-noip-plugin/src/noip/updater.py` that performs a one-shot update request but DOES NOT push to the ring buffer, DOES NOT update `last_known_ip`, and DOES NOT modify the back-off state â€” it only returns the outcome for UI display; this is the FR-019 Test Connection action (depends on T023)
- [X] T047 [US4] Add a "Test Connection" action to `enigma2-noip-plugin/src/ui/main_screen.py` (blue key); on press, disable the key, call `test_connection()`, on completion show a MessageBox with the human-readable string from `ui/messages.py`; result includes a distinct "No internet connection" message when the network probe failed before any HTTP call (depends on T027, T046)
- [X] T048 [US4] Implement the SUSPENDED state recovery UX in `enigma2-noip-plugin/src/ui/main_screen.py`: when service state is SUSPENDED, the Update Now key shows "Re-enable updates"; pressing it calls `UpdaterService.instance().start()` after the user confirms via MessageBox (depends on T037, T034)
- [X] T049 [US4] Audit all error paths in `enigma2-noip-plugin/src/noip/network.py`, `providers/noip.py`, and `noip/updater.py` to guarantee no `raise` of provider tokens reaches the UI thread â€” every failure produces an `UpdateRecord` with the `summary` field already mapped through `ui/messages.py` (or its server-side equivalent) (FR-022 audit)

**Checkpoint**: T044â€“T045 pass. On a real receiver: wrong password â†’ human message; force `abuse` (e.g., via mocked response in a dev build) â†’ suspension state shown, manual re-enable works.

---

## Phase 7: User Story 5 â€” Multi-Provider Future-Readiness (Priority: P3)

**Goal**: The Provider selector field is present in the UI; the architecture proves it can accept a second provider without changes to UI shell or scheduler. Only "No-IP" is shipped in v1.

**Independent Test**: Inspect Setup screen â€” Provider field visible and lists "No-IP"; add a throwaway `DummyProvider` in a test fixture and confirm it appears in `ConfigSelection` without any change to `setup_screen.py` or `updater.py`.

### Tests for User Story 5 âš ï¸

- [X] T050 [P] [US5] Write `enigma2-noip-plugin/tests/test_registry_pluggability.py` that, in a single test process, defines an in-test `DummyProvider(Provider)` with `id="dummy"`, registers it via `@register`, and asserts `providers.registry.all_display()` now returns both `("noip", "No-IP")` and `("dummy", "Dummy")` in sorted order; further asserts that `providers.registry.get("dummy")` returns an instance whose `build_request` / `parse_response` are callable (proving the seam works end-to-end without touching UI code)

### Implementation for User Story 5

- [X] T051 [US5] Verify `enigma2-noip-plugin/src/noip/config.py` populates the `config.plugins.noip.provider` `ConfigSelection` choices dynamically from `providers.registry.all_display()` rather than a hardcoded list (any concrete provider added in the future appears without code changes here) â€” refactor if currently hardcoded (depends on T018)
- [X] T052 [US5] Verify `enigma2-noip-plugin/src/ui/setup_screen.py` reads provider choices from `config.plugins.noip.provider.choices` (no hardcoded "No-IP" string in the UI layer) â€” refactor if needed (depends on T026, T051)
- [X] T053 [US5] Verify `enigma2-noip-plugin/src/noip/updater.py` resolves the active provider exclusively via `providers.registry.get(config.plugins.noip.provider.value)` (no `import providers.noip` in updater) â€” refactor if needed (depends on T034)
- [X] T054 [P] [US5] Document the "Adding a new provider" procedure in `enigma2-noip-plugin/README.md` per the checklist in `contracts/provider-interface.md`

**Checkpoint**: T050 passes. The provider selector renders correctly with only "No-IP". An in-tree experimental `DummyProvider` (not shipped) demonstrates one-import-line extensibility.

---

## Phase 8: User Story 6 â€” Operator Observability and Debug Mode (Priority: P3)

**Goal**: Status screen shows current state at a glance; debug mode adds verbose log lines (with passwords NEVER in plaintext); user can inspect recent attempts via the log.

**Independent Test**: Enable Debug Mode â†’ trigger an update â†’ `/tmp/noip.log` contains URL, HTTP status, raw response, timing; grep the log for the password value â†’ returns no matches.

### Tests for User Story 6 âš ï¸

- [X] T055 [P] [US6] Extend `enigma2-noip-plugin/tests/test_logger_redaction.py`: simulate a full update log emission with debug ON containing the URL, headers (including Authorization), and body; assert the configured password value appears NOWHERE in the captured log output; assert the Authorization header VALUE is replaced with `Basic ***`
- [X] T056 [P] [US6] Write `enigma2-noip-plugin/tests/test_log_rotation.py` verifying `RotatingFileHandler` cap at 256 KB with 1 backup: writing > 512 KB of log entries leaves exactly two files (`noip.log` + `noip.log.1`) and no third

### Implementation for User Story 6

- [X] T057 [US6] Wire `config.plugins.noip.debug` change notifier to `noip.logger.set_debug()` so toggling Debug Mode in Setup takes effect without restart; in `enigma2-noip-plugin/src/noip/logger.py` (depends on T015, T018)
- [X] T058 [US6] Add debug-level log emissions in `enigma2-noip-plugin/src/noip/network.py` (`perform_update`) that log the request URL, request headers (redacted), HTTP status, response body (truncated to 512 B), and wall-clock duration; production INFO-level log line is the one-line summary per FR-020 (depends on T015, T022)
- [X] T059 [US6] Update `enigma2-noip-plugin/src/ui/main_screen.py` to ensure all four FR-018 elements are visible on a single screen: current WAN IP, last update result, last update timestamp, next scheduled update, service state (depends on T037)
- [X] T060 [US6] Wire `config.plugins.noip.password` change notifier to `noip.logger.set_redaction_password()` so password rotation does not leak the old password through the redactor (depends on T015, T018)

**Checkpoint**: T055â€“T056 pass. On a real receiver: Debug ON â†’ log shows detailed lines; `grep -F "$PASSWORD" /tmp/noip.log` returns 0 matches.

---

## Phase 9: Polish & Cross-Cutting Concerns

**Purpose**: Production-readiness, packaging, documentation, and Constitution-compliance verification.

### Packaging & build

- [X] T061 Write `enigma2-noip-plugin/packaging/CONTROL/control` with `Package: enigma2-plugin-extensions-noip`, `Version: 1.0.0`, `Architecture: all`, `Maintainer:`, `Section: extensions`, `Description: Dynamic DNS updater for No-IP`, `Depends: enigma2 (>= 2.7), python3-core` (research.md R-010)
- [X] T062 Write `enigma2-noip-plugin/packaging/CONTROL/postinst` (sh) â€” compile `.po` to `.mo` if `msgfmt` is available, otherwise no-op; chown plugin dir to root:root
- [X] T063 Write `enigma2-noip-plugin/packaging/CONTROL/prerm` (sh) â€” invoke a small Python one-liner that imports `noip.updater` and calls `UpdaterService.instance().shutdown()` (best-effort, swallow errors); remove `/tmp/noip.log` and `/tmp/noip.log.1`. **Note**: `config.plugins.noip.*` ConfigElement entries are intentionally NOT removed on uninstall so that a re-install preserves user credentials and hostnames; users wanting a full wipe can manually clear via the Enigma2 settings editor. Document this behaviour in the README.
- [X] T064 Finalize `enigma2-noip-plugin/build.sh` â€” assemble `packaging/ipk-layout/usr/lib/enigma2/python/Plugins/Extensions/NoIP/` from `src/`, copy `CONTROL/`, run `ar rcs` / `tar` per `.ipk` format, output `dist/enigma2-plugin-extensions-noip_1.0.0_all.ipk`; verify install on OpenATV â‰¥ 6.x and OpenPLI â‰¥ 8.x targets per SC-010
- [X] T065 [P] Add an `icon.png` (32Ã—32 PNG) under `enigma2-noip-plugin/src/` so `PluginDescriptor(icon="icon.png", ...)` resolves

### Documentation

- [X] T066 [P] Write `enigma2-noip-plugin/README.md`: project description, supported firmwares, installation instructions (mirror `quickstart.md` Â§3â€“Â§4), screenshot placeholders, troubleshooting (mirror quickstart Â§12), provider-extension instructions (mirror T054), licensing, contribution notes
- [X] T067 [P] Capture three screenshots and save under `enigma2-noip-plugin/docs/screenshots/` (`setup.png`, `status-single.png`, `status-multi.png`); reference them from README

### Localization

- [X] T068 [P] Run `xgettext` (or equivalent) over all `src/ui/*.py` and any `_()`-wrapped strings in `src/noip/*.py` to regenerate `enigma2-noip-plugin/src/locale/enigma2-noip-plugin.pot`; update `src/locale/en/LC_MESSAGES/enigma2-noip-plugin.po` and compile to `.mo` (FR-024, Constitution Â§Technical Constraints)

### Constitution compliance audit

- [ ] T069 [P] Memory audit â€” run the plugin on a target ARMv7 receiver for 24 h with a 5-minute update interval; capture RSS via `/proc/<pid>/status`; verify steady-state delta over Enigma2 baseline â‰¤ 8 MB (Constitution Â§III, SC-008); attach result to PR
- [X] T070 [P] Non-blocking audit â€” review `src/noip/network.py` and `src/noip/updater.py` for any blocking I/O call (`urllib`, `socket.connect` without timeout, file I/O > 4 KB on the main thread); produce a written report (Constitution Â§IV)
- [ ] T071 [P] Autostart leak audit â€” restart Enigma2 GUI 10 consecutive times on a target receiver with autostart ON; capture `eTimer` count via runtime introspection or log markers; verify count = 1 after every cycle (Constitution Â§V, SC-007)
- [X] T072 [P] UI integration audit â€” verify all screens inherit from `Screen` / `ConfigListScreen`, all skins live in `NoIPPlugin.xml`, no global config namespace is touched except `config.plugins.noip.*` (Constitution Â§VI)
- [X] T073 [P] Modular audit â€” `grep -R "from ui" enigma2-noip-plugin/src/noip/ enigma2-noip-plugin/src/providers/` MUST return zero matches (Constitution Â§VII one-way rule); `grep -R "__all__" enigma2-noip-plugin/src/` MUST cover every module; `grep -R "^print(" enigma2-noip-plugin/src/` MUST return zero matches in production code (Constitution Â§Technical Constraints)
- [ ] T074 OpenATV install test â€” install `.ipk` on OpenATV â‰¥ 6.x, run quickstart Â§5â€“Â§11, attach results to PR (Constitution Â§I)
- [ ] T075 OpenPLI install test â€” install `.ipk` on OpenPLI â‰¥ 8.x, run quickstart Â§5â€“Â§11, attach results to PR (Constitution Â§I)
- [ ] T076 DreamOS install test (best-effort per research.md R-012) â€” install on a DreamOS image; if divergences surface, create the `noip/_dreamos_compat.py` adapter rather than modifying shared code; document deviations in README

**Checkpoint**: All Constitution gates re-verified; `.ipk` installs and uninstalls cleanly on OpenATV and OpenPLI; README is publishable; SC-001..SC-010 all measured.

---

## Dependencies & Execution Order

### Phase dependencies

- **Phase 1 (Setup)**: no deps; start immediately
- **Phase 2 (Foundational)**: depends on Phase 1; BLOCKS all user stories
- **Phase 3 (US1, P1 â€” MVP)**: depends on Phase 2
- **Phase 4 (US2, P1)**: depends on Phase 2; can run in parallel with Phase 3 (shares the updater file â†’ see "Within each story" notes)
- **Phase 5 (US3, P2)**: depends on Phase 3 + Phase 4 (extends provider parser and UI)
- **Phase 6 (US4, P2)**: depends on Phase 3 + Phase 4 (extends updater state machine and UI)
- **Phase 7 (US5, P3)**: depends on Phase 3 (provider seam); minor work
- **Phase 8 (US6, P3)**: depends on Phase 3 + Phase 4 (status screen + logger)
- **Phase 9 (Polish)**: depends on all desired user stories being complete

### User-story independence

- **US1 (P1)**: MVP increment â€” delivers manual updates only
- **US2 (P1)**: Critical for production but independently testable (can ship US1-only as a "manual-only" alpha if needed)
- **US3 (P2)**: Pure extension of US1's update path
- **US4 (P2)**: Pure extension of US2's state machine
- **US5 (P3)**: Architectural only â€” no user-visible behaviour change in v1
- **US6 (P3)**: Pure logging/UI polish

### Within each user story

- Tests MUST be written and run RED before implementation (the brief requested tests)
- Models / pure functions before services
- Services before UI / endpoints
- Story complete before moving to next priority

### Parallel opportunities

- **Phase 1**: T002â€“T008 all `[P]` (different files)
- **Phase 2**: T009â€“T012 (tests) and T013â€“T016 (impls) all parallelizable; T017â€“T018 sequential after T016
- **Phase 3**: T019, T020, T021, T024 are `[P]`; T022 after T021; T023 after T022; T025 standalone; T026 after T024/T025/T018; T027 after T023/T025; T028 last
- **Phase 4**: T029â€“T031 tests all `[P]`; T032, T033 `[P]` impls; T034 after them; T035â€“T037 sequential touches to plugin.py and UI
- **Phase 5**: T038, T039 `[P]`; T040â€“T043 sequential
- **Phase 6**: T044, T045 `[P]`; T046â€“T049 sequential
- **Phase 7**: T050 standalone; T051â€“T053 audits/refactors; T054 `[P]` doc
- **Phase 8**: T055, T056 `[P]`; T057â€“T060 sequential
- **Phase 9**: T065â€“T073 mostly `[P]`; T064 then T074â€“T076 sequential

---

## Parallel example: User Story 1 setup burst

```text
# Round 1 (all [P], different files):
T019 Write tests/test_noip_provider_parser.py
T020 Write tests/test_network_request_builder.py
T021 Implement src/providers/noip.py
T024 Create src/ui/NoIPPlugin.xml

# Round 2 (after Round 1):
T022 Implement src/noip/network.py        (depends T021)
T025 Implement src/ui/messages.py

# Round 3:
T023 Implement src/noip/updater.py        (depends T022)
T026 Implement src/ui/setup_screen.py     (depends T024, T025)

# Round 4:
T027 Implement src/ui/main_screen.py      (depends T023, T025)

# Round 5:
T028 Implement src/plugin.py              (depends T026, T027)
```

---

## Implementation Strategy

### MVP-first path

1. Complete Phase 1 (Setup) â†’ Phase 2 (Foundational)
2. Complete Phase 3 (US1) â€” **MVP: user can manually update one hostname**
3. STOP, run quickstart Â§5; if it works on a real receiver â†’ ship as alpha
4. Complete Phase 4 (US2) â€” **release candidate: autostart + recovery**
5. Add Phases 5, 6, 8 â†’ **production release**
6. Phase 7 + Phase 9 â†’ polish & ship

### Incremental delivery

- After US1: alpha (manual-only)
- After US2: beta (production-grade single-hostname)
- After US3+US4: RC (multi-hostname + diagnostics)
- After US6+Polish: GA

### Parallel team strategy

- **Dev A**: Phase 3 (US1) â†’ Phase 5 (US3)
- **Dev B**: Phase 4 (US2) â†’ Phase 6 (US4)
- **Dev C**: Phase 7 (US5) + Phase 8 (US6) + Phase 9 polish
- Foundation (Phase 2) is done together before splitting.

---

## Notes

- `[P]` = different files, no incomplete dependencies
- `[Story]` label = traceability to spec.md user story (US1â€¦US6)
- Every story is independently completable and testable per its acceptance criteria
- Tests MUST fail before their corresponding implementation lands
- Commit after each task or logical group
- Stop at any checkpoint to validate the slice on a real receiver
- Constitution gates re-verified in Phase 9 (T069â€“T076) before ship








