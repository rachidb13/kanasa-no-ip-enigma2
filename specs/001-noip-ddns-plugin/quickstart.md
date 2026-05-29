# Quickstart — No-IP DDNS Plugin

**Audience**: developers and integrators bringing the plugin up on a real
Enigma2 receiver, plus desktop devs running the unit-test subset.

---

## 1. Prerequisites

| Item                              | Version / notes                          |
|-----------------------------------|------------------------------------------|
| Enigma2 receiver (target)         | OpenATV ≥ 6.x, OpenPLI ≥ 8.x, or DreamOS |
| Python (target)                   | 3.12 (provided by image)                 |
| Python (desktop, for tests)       | 3.12                                     |
| `opkg` available on the receiver  | yes (standard)                           |
| A No-IP account                   | username, password, ≥ 1 hostname         |

---

## 2. Desktop: run the unit-test subset

```powershell
# from repo root
cd enigma2-noip-plugin
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install pytest
pytest tests/ -v
```

Expected output:

```
tests/test_validators.py ........              PASS
tests/test_ring_buffer.py ....                 PASS
tests/test_noip_provider_parser.py ..........  PASS
tests/test_retry_policy.py .....               PASS
tests/test_logger_redaction.py ...             PASS
```

These tests do NOT require an Enigma2 runtime — the `noip/` and `providers/`
modules are designed to be importable with Enigma2 modules stubbed.

---

## 3. Build the `.ipk`

```bash
cd enigma2-noip-plugin
./build.sh               # or: make ipk
```

This produces `dist/enigma2-plugin-extensions-noip_1.0.0_all.ipk`.

---

## 4. Install on the receiver

Copy the package to the receiver and install:

```bash
# on a workstation
scp dist/enigma2-plugin-extensions-noip_1.0.0_all.ipk root@<receiver-ip>:/tmp/

# on the receiver
ssh root@<receiver-ip>
opkg install /tmp/enigma2-plugin-extensions-noip_1.0.0_all.ipk
init 4 && init 3        # restart Enigma2 GUI (preferred over reboot)
```

---

## 5. First-time configuration (US1)

1. From Enigma2: **Menu → Plugins → No-IP**.
2. The Setup screen opens with empty fields.
3. Enter:
   - **Provider**: `No-IP`
   - **Username**: your No-IP login (email or username)
   - **Password**: (masked while typing)
   - **Hostnames**: e.g., `myhome.ddns.net` (or comma-separated for multiple)
   - **Update interval**: `30` (minutes)
   - **Autostart on boot**: `yes`
   - **Debug mode**: `no` (turn on only when troubleshooting)
4. Press the **green** key (Save).
5. The Status screen opens.
6. Press the **yellow** key (Update Now).
7. Within 30 seconds you should see:
   - **Status**: `Update successful` (or `Already up to date`)
   - **Current WAN IP**: `<your public IP>`
   - **Last update**: `<timestamp>`
   - **Next update**: `<timestamp + interval>`

---

## 6. Verify externally

From any other machine:

```bash
nslookup myhome.ddns.net
# Expected: returns the same IP shown on the Status screen
```

This satisfies the User Story 1 Independent Test.

---

## 7. Verify autostart (US2)

```bash
# on the receiver
reboot
```

Wait for the receiver to come back up. Without opening the plugin menu:

```bash
ssh root@<receiver-ip>
tail -n 20 /tmp/noip.log
```

You should see at least one log line within ~90 s of boot completion with a
successful update outcome (SC-002).

---

## 8. Verify network-recovery (US2 acceptance #4)

1. Unplug the receiver's Ethernet cable for 2 minutes.
2. Re-plug.
3. Within 60 s of reconnection (SC-006), `/tmp/noip.log` should show a new
   successful update entry, even if the scheduled interval was not due.

---

## 9. Verify diagnostics (US4)

1. Open Setup, change the password to an obviously wrong value, save.
2. Open Status, press **blue** (Test Connection).
3. Within 30 s the screen displays:
   `Authentication failed — check your No-IP credentials`
4. Restore the correct password; press Test Connection again; expect
   `Connection OK`.

---

## 10. Inspect logs

| Path             | Contents                                                |
|------------------|---------------------------------------------------------|
| `/tmp/noip.log`  | One line per update; debug detail when debug mode is on |

The log is rotated at 256 KB with 1 backup (R-008). Passwords NEVER appear,
regardless of debug mode (FR-021, defence: `RedactionFilter`).

---

## 11. Uninstall

```bash
opkg remove enigma2-plugin-extensions-noip
```

After uninstall:
- `config.plugins.noip.*` entries are removed (FR-017).
- The autostart hook is gone — no background activity remains.
- `/tmp/noip.log` is removed by `prerm`.
- Restart the GUI (`init 4 && init 3`) to confirm no timer warnings appear.

---

## 12. Troubleshooting cheat-sheet

| Symptom                                  | Cause                              | Action                                      |
|------------------------------------------|------------------------------------|---------------------------------------------|
| Status shows "No internet connection"    | Network down at receiver           | Check cable / wifi; plugin auto-recovers    |
| Status shows "Authentication failed"     | Wrong username/password            | Re-enter in Setup                           |
| Status shows "Hostname not found"        | Hostname not in your No-IP account | Add hostname in No-IP web UI, then retry    |
| Status shows "Account flagged by No-IP"  | `abuse` response                   | Contact No-IP support; updates are suspended until user re-saves Setup |
| Status shows "No-IP service unavailable" | `911` from provider                | Plugin auto-retries in 30 min               |
| Status never updates                     | Autostart disabled                 | Open Setup → Autostart on boot = yes        |
| Log file missing                         | `/tmp` was wiped (reboot)          | Normal — log is volatile by design          |

---

## 13. Mapping to acceptance criteria

| Quickstart step | Verifies                                       |
|-----------------|------------------------------------------------|
| §5              | US1 acceptance 1–4; FR-001..006; SC-001        |
| §7              | US2 acceptance 1–2; FR-015; SC-002             |
| §8              | US2 acceptance 4; FR-013; SC-006               |
| §9              | US4 acceptance 1; FR-019, FR-022; SC-009       |
| §10             | US6 acceptance 1; FR-020, FR-021               |
| §11             | FR-017; SC-010                                 |

