# cyranometer

> *Je jette avec grâce mon panache.*
> — Edmond Rostand, *Cyrano de Bergerac*, Act V

A desk meter for the voice in the shadows. Pixel-art candle on the screen,
SK6812 LED ring on the bezel, BLE link to a Mac daemon that watches both
Claude Code subscription burn and Anthropic API spend. Sends Space, Shift+Tab,
and Cmd+Esc to the host over BLE HID for Claude Code's voice mode, mode
toggle, and interrupt shortcuts.

## What this is

Hardware: **M5Stack Core2 for AWS** (ESP32, 320×240 IPS, FT6336U touch, 10×
SK6812 LED ring, ATECC608B secure element, AXP192 PMIC).

Two cost models, one device:

- **Subscription side** (Claude Code Max/Pro) — what matters is the rolling
  5-hour window, because that's what throttles you. Sourced from `ccusage`.
- **API side** (Anthropic Console pay-as-you-go) — what matters is real
  dollars against a monthly budget. Sourced from the Admin API
  `/v1/organizations/cost_report` and `/usage_report/messages` endpoints.
  Admin key lives in macOS Keychain — never on disk, never in env vars,
  never in config files.

Four LVGL screens:

1. **Panache** — animated candle. Steady flame at low burn, leans and sheds
   embers as the rate climbs, gutters and smokes when you hit the wall.
2. **Subscription stats** — tokens, % of 5h window, time to reset, burn rate,
   notional $ value consumed.
3. **API stats** — month-to-date spend, today, burn $/hr, top model,
   projected month-end.
4. **Pairing / status** — BLE state, paired host, daemon connection, firmware
   version, uptime.

Plus the **LED ring as an ambient channel** — visible from across the desk
when the screen is off or you're on another screen. Position (number lit) and
velocity (color shift) at once.

## Standalone by design

cyranometer is self-contained. No proxy server, no LXC dependency, no
tailnet required. Plug a USB-C cable into the Core2, install the daemon on
your Mac, drop your admin key into Keychain, you're running.

This is intentional. Cyranometer is a read-only desk toy. It doesn't act on
your behalf, doesn't send messages, doesn't open ports. The infrastructure
overhead other 800 Pound Gorilla projects carry (Heimdall passthrough,
Cerberus credential custody) isn't warranted here. If you ever want to add
it later, see HANDOFF.md.

## Repo layout

```
cyranometer/
├── README.md            HANDOFF.md   CHANGELOG.md   SECURITY.md
├── docs/
│   ├── DESIGN.md        screens, sprite frames, palette, ring modes
│   ├── OPERATIONS.md    flash, pair, daemon install, launchd
│   └── PROTOCOL.md      BLE GATT spec, payload formats
├── firmware/            PlatformIO, ESP32 Arduino + LVGL + NimBLE + FastLED
│   ├── platformio.ini
│   └── src/
│       ├── main.cpp
│       ├── ui/          LVGL screens
│       ├── ble/         GATT service + HID composite
│       ├── sprite/      candle frame data
│       └── ring/        SK6812 driver, mode logic
└── daemon/              Python 3.11+, bleak + httpx
    ├── pyproject.toml
    ├── cyranometer/
    │   ├── main.py
    │   ├── config.py        Keychain-resolved admin key
    │   ├── ble_client.py
    │   └── sources/
    │       ├── ccusage.py
    │       ├── admin_cost.py
    │       └── admin_usage.py
    └── launchd/
        └── com.cyranometer.daemon.plist
```

## Quick start

See `docs/OPERATIONS.md`. Short version:

```bash
# 1. Put the admin key in Keychain
security add-generic-password \
    -a "$USER" -s "cyranometer-admin-key" \
    -w "sk-ant-admin-..."

# 2. Daemon
cd daemon
uv venv && source .venv/bin/activate
uv pip install -e .
cp config.toml.example ~/.cyranometer/config.toml
cyranometerd --once    # smoke test
cyranometerd

# 3. Firmware
cd ../firmware
pio run -t upload
```

Pair the device on first run; the daemon discovers it by name prefix
(`cyranometer-XXXX`).

## License

MIT. See `LICENSE`.
