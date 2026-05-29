# KANASA NO-IP — Dynamic DNS for Enigma2

A polished, production-ready **Dynamic DNS** plugin for [Enigma2][enigma2]
satellite/IPTV receivers, built on the official [No-IP][noip] API. It keeps one
or more No-IP hostnames pointed at your receiver's current WAN IP — and, just
like the official No-IP Windows client, it only contacts No-IP when your IP
**actually changes**.

[![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](https://www.python.org/)
[![License: GPL-2.0+](https://img.shields.io/badge/License-GPL%20v2%2B-blue.svg)](enigma2-noip-plugin/LICENSE)
[![Tests](https://img.shields.io/badge/tests-124%20passing-brightgreen.svg)](enigma2-noip-plugin/tests)

---

## 📦 Installation (one line, on the receiver)

SSH/Telnet into your box and run:

```sh
wget -O - https://promotion-mtamer-elmregeb.space/noip-enigma2/install.sh | sh
```

The installer downloads the latest `.ipk`, verifies its SHA-256, installs it,
and offers to restart the Enigma2 GUI. Then open it from
**Menu → Plugins → KANASA NO-IP**.

**Uninstall:**

```sh
wget -O - https://promotion-mtamer-elmregeb.space/noip-enigma2/uninstall.sh | sh
```

---

## 📺 Screenshots

### Status (main screen)
The plugin opens here. A big colour-coded **CONNECTED / DISCONNECTED** word, the
current WAN IP, last result, next check, and an on-screen reason so you never
need to read a log file.

![Status screen — connected](_images/img_3.png)

### Settings
Provider, username/email, masked password, one or many hostnames, how often to
check the WAN IP, start-on-boot, debug mode and User-Agent.

![Settings screen](_images/img_2.png)

### Service control (BLUE button)
Start / Stop / Restart the background service, or run a one-off connection test.

![Service control menu](_images/img_4.png)

---

## ✨ Features

- **Friendly main screen first** — opens on a clear status hub; settings are one button away.
- **Big CONNECTED / DISCONNECTED indicator** with colour coding and a plain-language reason line (shows the raw No-IP reply on failure).
- **No-IP-DUC-style change detection** — detects your WAN IP (with multiple fallback endpoints) and **only updates No-IP when it changes**, plus a periodic keep-alive so the hostname never expires. No more rate-limit/`badauth` from over-updating.
- **Start / Stop / Restart** the background service from the UI; manual **Update Now** and **Test Connection**.
- **Stable autostart on boot** and survives Enigma2 GUI restarts without leaking timers.
- **Self-healing** — tolerates intermittent failures, auto-retries network drops, and only suspends after repeated genuine auth failures.
- **Multiple hostnames** in a single API call, with a per-hostname results breakdown.
- **Detailed logging** to `/tmp/noip.log` (rotated) — passwords are never written in plaintext.
- **Version/date banner** shown in the header.
- **Provider abstraction** — No-IP today; other DDNS providers can be added without touching the UI or scheduler.

## ✅ Compatibility

| Firmware       | Status         |
|----------------|----------------|
| OpenATV ≥ 6.x  | ✅ Tested      |
| OpenPLI ≥ 8.x  | ✅ Tested      |
| DreamOS        | ⚠️ Best-effort |

Pure-Python, `Architecture: all` — runs on ARM and MIPS receivers, no third-party
Python dependencies (uses the Enigma2-bundled Twisted reactor + stdlib).

## 📖 Documentation

Full documentation — self-hosting on a VPS, building from source, adding a new
DDNS provider, and troubleshooting — lives in
**[`enigma2-noip-plugin/README.md`](enigma2-noip-plugin/README.md)**.

## 🛠️ Building from source

```sh
cd enigma2-noip-plugin
make test     # run the desktop test suite (Python 3.12)
make ipk      # build dist/enigma2-plugin-extensions-noip_<ver>_all.ipk
```

## 📄 License

GPL-2.0-or-later.

[enigma2]: https://github.com/OpenViX/enigma2
[noip]:    https://www.noip.com/
