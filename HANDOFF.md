# HANDOFF

State as of repo scaffold. Read this first if you're picking up cyranometer
after time away, or handing it to another assistant.

## What's done

- Repo skeleton, doc suite, project layout established.
- Hardware target locked: M5Stack Core2 for AWS (ESP32, not S3).
- BLE protocol drafted in `docs/PROTOCOL.md`.
- Daemon source-layer interface defined in `daemon/cyranometer/sources/__init__.py`.
- `ccusage` subscription source implemented (subprocess + JSON parse).
- Admin API cost + usage sources implemented (direct, no proxy).
- Admin key resolved from macOS Keychain at daemon startup.
- Firmware scaffold: PlatformIO config, main.cpp with task layout, LVGL
  bootstrap, NimBLE service skeleton, FastLED ring driver, candle sprite
  state machine.

## What's NOT done (in order of bite size)

1. **Candle sprite frames.** Five frame sets (steady / lean / embers /
   gutter / smoke), 64×96 px, indexed 4-bit palette. Need to actually draw
   them. Stub in `firmware/src/sprite/candle_frames.h` is placeholder
   procedural data — looks OK but isn't shippable.
2. **LVGL screen art.** Backgrounds, fonts, layout tuning. Currently
   functional but ugly. Bebas Neue + IBM Plex Mono need to be added as LVGL
   binary fonts (`lv_font_conv`).
3. **Daemon → BLE wiring on the bleak side.** Skeleton is there, but the
   GATT char write loop needs UUID verification against the firmware and
   real-device error-handling for disconnects.
4. **Admin key provisioning.** Generate via Console → Settings → Admin Keys,
   deposit into Keychain with the one-liner in OPERATIONS.md.
5. **Pairing UX.** Screen 4 currently shows state but pairing is automatic
   on first connect — no confirmation step. Decide if that's fine.
6. **Battery-saver mode.** Device is mains-powered on the desk so low
   priority, but the AXP192 + 390 mAh cell means it should at least dim the
   ring and screen on AC loss.
7. **ATECC608B secure element use.** Day-two work. Not blocking.

## Key decisions and why

- **Cyrano-themed, not Clawd.** Matches the existing assistant persona naming.
  Candle metaphor over dog mascot because depletion + relight + gutter reads
  cleanly from across a desk.
- **Core2 for AWS, not original Core2.** What I have. AWS edition adds the
  SK6812 ring (used heavily) and ATECC608B (parked for v2).
- **BLE HID only.** ESP32 (not S3) has no native USB peripheral; the USB-C
  port is electrically a CP2104 UART bridge.
- **Two data sources, two screens.** Subscription burn (`ccusage`, 5h window)
  and API spend (Admin API, monthly $) measure different constraints. Showing
  one number obscures the other.
- **Standalone, no Heimdall.** Cyranometer is read-only — reads two
  endpoints, formats numbers, pushes to a candle. It doesn't act, doesn't
  send messages, doesn't carry the blast radius the Cerberus pattern was
  designed for. Self-contained is the right shape for v1.
- **Admin key in macOS Keychain.** Not env vars (visible in `ps`,
  inherited by child processes), not config files (slurped by Time Machine
  to iCloud). Keychain is the right tool for this on Mac.
- **Daily granularity for cost endpoint** because that's all the Admin API
  cost_report supports. Hourly for usage_report covers the sparkline.

## Files to read before changing things

- `docs/PROTOCOL.md` — change with extreme care, breaks both sides.
- `docs/DESIGN.md` — sprite frames, ring modes, palette. Source of truth
  for the artists.
- `daemon/cyranometer/sources/__init__.py` — the `UsageSnapshot` shape is
  the contract everything else flows through.

## Open questions

- Should BtnC default to Cmd+Esc (interrupt) or something else? Currently
  Cmd+Esc. Easy to change in `firmware/src/ble/hid_keymap.h`.
- Should the ring show subscription or API burn by default? Currently
  subscription. Long-press BtnC to toggle.
- Anthropic Priority Tier — if Ghost moves to it, cost_report goes blind
  and we have to compute from tokens × rate-card. Not today's problem.

## When to add Heimdall (v2)

The Cerberus pattern earns its place when ANY of these become true:

- Running cyranometer on machines that aren't fully under your control
  (a borrowed laptop, a colleague's machine).
- Multiple devices/users sharing one admin key, where centralized audit
  matters.
- You want a single point to enforce rate-limit caps on Anthropic admin
  calls as a guardrail against a runaway daemon.
- You want a single kill-switch for all Anthropic API traffic across the
  household.

None of those are v1 concerns. If they ever become concerns, the swap is:
add a Heimdall route that proxies `/v1/organizations/*` (the old patch is
in git history), point the daemon at it, and stop reading from Keychain
on the daemon host. The change is ~50 lines in the daemon plus a Heimdall
route file.

## Where it runs

- Daemon: Ghost's Mac Studio, launchd plist (see `daemon/launchd/`).
- Device: on the desk. USB-C for power (UART comes out of CP2104 if you
  want serial logs).
- That's it. No LXC, no tailnet.
