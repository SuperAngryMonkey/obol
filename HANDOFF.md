# HANDOFF

State as of v1.0 — renamed from cyranometer, scope locked, working end-to-end.

## What's done

- **Hardware:** M5Stack Core2 for AWS, firmware v1.0.0 flashed and verified.
- **Daemon:** obold polls Anthropic Admin API, computes per-key cost, pushes
  to device over BLE every 2s.
- **Auth:** Admin key in macOS Keychain, never on disk.
- **Build chain:** PlatformIO firmware build works, Python venv works,
  pyproject editable install works.
- **Verified numbers:** Daemon output matches Console exactly:
  - CyranoPi $0.94
  - Cyrano-Task $0.28
  - Sentinel $0.02
  - photosith $0.02
  - Total $1.25 MTD at flash time
- **Doc suite:** README, HANDOFF, CHANGELOG, SECURITY, DESIGN, OPERATIONS,
  PROTOCOL all written.

## What's NOT done

1. **Real labels for older keys.** If you create new API keys after the
   initial discovery, add them to `[api.key_names]` in `~/.obol/config.toml`
   and restart. Until then they show as their last-6-character ID suffix.
2. **launchd auto-start.** Plist is written but not installed. Run from
   terminal for now; install plist when you're sure the daemon is stable.
3. **Bonding survives reboot, but pairing UX on first run** is automatic —
   no explicit confirmation step. Decide if you want one.
4. **Daemon prints "warning: key doesn't start with sk-ant-admin-".** Your
   key is sk-ant-api03-... but works because you're org admin. Anthropic
   may eventually break this; consider generating a proper admin key from
   Settings → Admin Keys.
5. **Battery-saver.** Device is mains-powered, low priority. Could dim
   ring/screen on AC loss.

## Key decisions and why

- **Greek name `obol`.** Originally cyranometer (Cyrano de Bergerac
  themed, candle metaphor). Pivoted to a pure numeric per-key dashboard
  when it became clear the user doesn't run Claude Code, doesn't use the
  API heavily, and the candle metaphor no longer fit. "Obol" pairs with
  the planned Ferryman project (Charon's ferry fee).
- **Per-key cost via tokens × rate-card, not cost_report.**
  `/usage_report/messages` exposes (api_key_id, model, tokens) at hourly
  or daily granularity. `cost_report` does NOT allow grouping by api_key.
  So we compute cost on the daemon side. Console UI does the same.
- **Standalone, no Heimdall.** Read-only API access; doesn't merit the
  Cerberus pattern. If multi-device scaling ever happens, revisit.
- **M5GFX native, no LVGL.** M5GFX bundles its own LVGL internally, which
  collides with external LVGL. Direct M5GFX drawing is simpler anyway.
- **CBOR over BLE GATT.** ~1/3 the size of equivalent JSON, fits in one
  MTU exchange. Hand-rolled decoder on device, cbor2 on daemon side.

## Files to read before changing things

- `docs/PROTOCOL.md` — BLE GATT spec. Change with extreme care, breaks
  both sides.
- `daemon/obol/pricing.py` — rate card. Update when Anthropic changes prices.
- `daemon/obol/sources/per_key_cost.py` — the core math.

## Open questions / future

- **Anthropic Priority Tier.** If you move to it, cost_report goes blind
  for that traffic — usage_report still works.
- **Extra Usage on Max subscription.** Currently NOT tracked (not exposed
  via Admin API). Only the per-key API spend is. The $13.54/month Extra
  Usage shown in Console settings is invisible to obol.
- **Hourly granularity for live burn rate.** Currently computed as
  today_total / hours_elapsed. Could query 1h buckets for true rolling
  rate.
- **Per-model breakdown screen.** Data is there (usage_report returns
  model), but not displayed. Easy v1.1 addition.

## Where it runs

- Daemon: Ghost's Mac Studio. `~/Projects/obol/daemon/.venv`.
- Device: on the desk. USB-C for power.
- No LXC, no tailnet.

## Lineage note

This project was previously named `cyranometer`. Renamed at v1.0.
The old `cyranometer-*` git tags preserve pre-rename history.
