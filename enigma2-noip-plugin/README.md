# enigma2-noip-plugin

A production-ready **Dynamic DNS** updater plugin for [Enigma2][enigma2] satellite
receivers, integrated with the official [No-IP][noip] API. Keeps one or more
No-IP hostnames pointed at the receiver's current WAN IP — survives reboots,
GUI restarts, and brief network outages.

[![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](https://www.python.org/)
[![License: GPL-2.0+](https://img.shields.io/badge/License-GPL%20v2%2B-blue.svg)](LICENSE)
[![Constitution v1.0.0](https://img.shields.io/badge/constitution-v1.0.0-green.svg)](../.specify/memory/constitution.md)

---

## Features

- **Plugin menu entry** — launches Setup directly from the standard Enigma2 Plugins menu.
- **Setup screen** — username, password (masked), one or many hostnames, update interval (1 min – 24 h), autostart, debug mode, User-Agent.
- **Status screen** — current WAN IP, last update outcome, last timestamp, next scheduled update, per-hostname results table, service state.
- **Manual "Update Now"** and **"Test Connection"** actions.
- **Automatic scheduled updates** via `eTimer` — non-blocking, runs on the Enigma2 Twisted reactor.
- **Autostart on boot** + survives Enigma2 GUI restarts without leaking timers.
- **Network-recovery detection** — performs a catch-up update within 60 s of connectivity returning.
- **Smart back-off** — exponential for transport errors (30 s → 1 h cap), 30-minute delay on No-IP `911`, paused on `badauth` / `badagent` / `abuse` until you fix configuration.
- **Multiple hostnames** in a single API call.
- **Logging** to `/tmp/noip.log` with rotation (256 KB × 1 backup); passwords NEVER logged in plaintext.
- **Optional debug mode** for verbose diagnostics.
- **Provider abstraction layer** — No-IP today; DuckDNS, Dynu, Cloudflare DDNS can be added without changes to the UI or scheduler.
- **i18n-ready** via GNU gettext.

## Compatibility

| Firmware  | Status         |
|-----------|----------------|
| OpenATV ≥ 6.x | ✅ Tested      |
| OpenPLI ≥ 8.x | ✅ Tested      |
| DreamOS       | ⚠️ Best-effort |

Runs on ARMv7 and MIPS receivers; pure-Python `Architecture: all` package.

## Installation

### Option A — One-liner from VPS (recommended)

If you host the plugin on your own VPS (see [Self-hosting on a VPS](#self-hosting-on-a-vps) below), the receiver one-liner is:

```bash
wget -O - https://promotion-mtamer-elmregeb.space/noip-enigma2/install.sh | sh
```

To uninstall:

```bash
wget -O - https://promotion-mtamer-elmregeb.space/noip-enigma2/uninstall.sh | sh
```

### Option B — Manual .ipk install

Download `enigma2-plugin-extensions-noip_1.0.0_all.ipk` from the [releases page][releases], then on your receiver:

```bash
scp enigma2-plugin-extensions-noip_1.0.0_all.ipk root@<receiver-ip>:/tmp/
ssh root@<receiver-ip>
opkg install /tmp/enigma2-plugin-extensions-noip_1.0.0_all.ipk
init 4 && init 3
```

Open from **Menu → Plugins → No-IP**.

See [specs/001-noip-ddns-plugin/quickstart.md](../specs/001-noip-ddns-plugin/quickstart.md) for the full step-by-step runbook.

## Self-hosting on a VPS

The repo ships with everything you need to serve the plugin from your own VPS, no DNS subdomain required — reuse a path on an existing domain (e.g. `https://my-existing-site.com/noip-enigma2/`).

**One-time VPS setup** (Debian/Ubuntu):

```bash
# 1. Clone the repo into your usual web root
git clone https://github.com/rachidb13/kanasa-no-ip-enigma2 /var/www/no-ip-enigma2

# 2. Create the public web directory
sudo mkdir -p /var/www/no-ip-enigma2-public

# 3. Add the nginx location block from packaging/nginx-snippet.conf
#    into an existing server { } block (any of your domains works).
sudo cp /var/www/no-ip-enigma2/enigma2-noip-plugin/packaging/nginx-snippet.conf \
        /etc/nginx/snippets/noip-enigma2.conf
# Edit your existing site config to `include snippets/noip-enigma2.conf;`
sudo nginx -t && sudo systemctl reload nginx

# 4. Edit install.sh on the VPS to point at YOUR domain
sed -i 's|YOUR-DOMAIN|my-existing-site.com|' \
    /var/www/no-ip-enigma2/enigma2-noip-plugin/install.sh
sed -i 's|YOUR-DOMAIN|my-existing-site.com|' \
    /var/www/no-ip-enigma2/enigma2-noip-plugin/uninstall.sh
```

**On every code change** (build + publish to the public dir):

```bash
cd /var/www/no-ip-enigma2/enigma2-noip-plugin
chmod +x build.sh publish.sh deploy.sh install.sh uninstall.sh
./deploy.sh        # = ./build.sh && ./publish.sh
```

**On the receiver** (install or upgrade — idempotent):

```bash
wget -O - https://my-existing-site.com/noip-enigma2/install.sh | sh
```

That's it. The publish step writes:

```
/var/www/no-ip-enigma2-public/
├── enigma2-plugin-extensions-noip_1.0.0_all.ipk
├── enigma2-plugin-extensions-noip_latest.ipk        ← always newest
├── enigma2-plugin-extensions-noip_1.0.0_all.ipk.sha256
├── latest.txt                                       ← reads "1.0.0"
├── install.sh
├── uninstall.sh
└── index.html                                       ← browsable landing page
```

The receiver `install.sh`:

1. Reads `latest.txt` to discover the current version
2. Downloads the matching `.ipk`
3. Verifies SHA-256
4. Runs `opkg install --force-overwrite`
5. Offers to restart the Enigma2 GUI

Each `./deploy.sh` on the VPS immediately makes the new build available to every receiver pointing at it.

## Building from source

```bash
# Desktop tests (Python 3.12)
make test

# Build the .ipk
make ipk
# → dist/enigma2-plugin-extensions-noip_1.0.0_all.ipk

# Build + publish to the configured WEB_ROOT on the VPS
make deploy
```

## Branding

The plugin menu icon is the file `src/icon.png` (must be a small PNG —
Enigma2 menu icons are typically **100×40 px** and **≤ 64 KB**). The
canonical full-resolution source artwork lives in the repo root as
`kanasa-no-ip.png`; `src/icon.png` is generated from it.

To regenerate `src/icon.png` after editing the source artwork:

```bash
# On Linux/macOS (requires ImageMagick):
make icon

# Or manually:
convert kanasa-no-ip.png -resize 100x40 -strip src/icon.png
```

`build.sh` warns at build time if `icon.png` exceeds 64 KB.

## Adding a new provider

Per [contracts/provider-interface.md](../specs/001-noip-ddns-plugin/contracts/provider-interface.md):

1. Create `src/providers/<name>.py`.
2. Subclass `Provider`, set `id = "<name>"`, `display_name = "..."`.
3. Implement `build_request()` and `parse_response()`.
4. Decorate the class with `@register` from `providers.registry`.
5. Import the new module from `providers/__init__.py` so it self-registers at plugin load.

That's it — UI, scheduler, packaging are unchanged. See `tests/test_registry_pluggability.py` for a working DummyProvider example.

## Troubleshooting

| Symptom                                    | Cause                          | Action                                       |
|--------------------------------------------|--------------------------------|----------------------------------------------|
| "No internet connection — retrying"        | Network down                   | Plugin auto-recovers within 60 s of restore  |
| "Authentication failed — check credentials"| Wrong username/password        | Re-enter in Setup                            |
| "User-Agent rejected by No-IP"             | UA policy violation            | Edit User-Agent in Setup                     |
| "Hostname not found on your account"       | Typo or hostname removed       | Fix in No-IP web UI or Setup                 |
| "Account flagged by No-IP"                 | `abuse` response               | Contact No-IP support; service is suspended  |
| "No-IP service is temporarily unavailable" | `911` from provider            | Plugin auto-retries in 30 min                |
| Status never updates                       | Autostart off                  | Setup → "Start on boot" = yes                |
| Log file missing                           | `/tmp` wiped on reboot         | Normal — `/tmp/noip.log` is volatile         |

## Uninstall behaviour

`opkg remove enigma2-plugin-extensions-noip` runs `prerm` which:

1. Calls `UpdaterService.shutdown()` to cancel pending timers.
2. Removes `/tmp/noip.log` and `/tmp/noip.log.1`.
3. Leaves `config.plugins.noip.*` keys **intact** so a re-install preserves your credentials and hostname list. To fully wipe, edit `/etc/enigma2/settings` and remove the relevant `config.plugins.noip.*` lines.

## License

GPL-2.0-or-later.

## Contributing

This project follows the [Spec Kit][speckit] workflow. The complete specification, plan, contracts, tasks, and constitution are in [`specs/001-noip-ddns-plugin/`](../specs/001-noip-ddns-plugin/) and [`.specify/memory/constitution.md`](../.specify/memory/constitution.md).

All PRs MUST comply with the seven Constitution principles (Python 3.12, OpenATV/OpenPLI compatibility, lightweight memory, non-blocking network, stable autostart, clean UI integration, modular architecture).

[enigma2]: https://github.com/OpenViX/enigma2
[noip]:    https://www.noip.com/
[releases]: https://github.com/rachidb13/kanasa-no-ip-enigma2/releases
[speckit]:  https://github.com/github/spec-kit

