# PROTOCOL

BLE GATT contract between daemon (obold) and device (obol firmware).
Change with care — both sides must agree.

## Composite peripheral

The device exposes two services simultaneously:

1. **Standard BLE HID** — keyboard role, sends Space / Shift+Tab / Cmd+Esc
2. **Obol GATT service** — custom, defined below

## UUIDs

The service and characteristic UUIDs encode ASCII for "obol" + "charon"
(service) / "usage" / "config" / "info" in their suffixes. Generated
once, persistent forever.

```
Service:    6f626f6c-0001-4001-8001-636861726f6e
              "obol"                  "charon"

Char A:     6f626f6c-0002-4001-8001-7573616765bb   (usage)
Char B:     6f626f6c-0003-4001-8001-636f6e666967   (config)
Char C:     6f626f6c-0004-4001-8001-696e666f0bbb   (info)
```

Not registered with Bluetooth SIG — fine for personal use.

## Char A — usage (daemon → device, write)

Daemon writes every 2 seconds. Payload is **CBOR** (~1/3 size of JSON,
fits in one MTU exchange of ~247 bytes typical).

Schema v2:

```cbor
{
  "v": 2,
  "ts": 1731600000,
  "api": {
    "mtd_total_usd": 1.2513,
    "today_total_usd": 0.0,
    "burn_per_hour_usd": 0.0,
    "budget_monthly_usd": 20.0,
    "budget_pct": 0.063,
    "projection_usd": 2.77,
    "over_budget": false,
    "billing_period_start": "2026-05-01",
    "billing_period_end":   "2026-05-31",
    "keys": [
      {"name": "CyranoPi",    "id": "01ibA5", "mtd": 0.9393, "today": 0.0},
      {"name": "Cyrano-Task", "id": "01sSVZ", "mtd": 0.2758, "today": 0.0},
      {"name": "Sentinel",    "id": "01Wpfn", "mtd": 0.0182, "today": 0.0},
      {"name": "photosith",   "id": "01Y13c3","mtd": 0.0179, "today": 0.0}
    ]
  }
}
```

Field `api` may be null when the daemon hasn't fetched yet. Firmware shows
"waiting for daemon..." in that case.

Firmware ignores unknown keys (forward compat).

## Char B — config (daemon → device, write)

Less-frequent writes. Daemon sends only on change.

```cbor
{
  "v": 2,
  "ring_brightness": 32,
  "screen_brightness": 128,
  "screen_timeout_s": 30
}
```

## Char C — info (device → daemon, read)

Daemon reads on connect.

```cbor
{
  "v": 2,
  "fw": "1.0.0",
  "hw": "core2-for-aws",
  "uptime_s": 15123,
  "on_usb": true,
  "free_heap": 142336,
  "ble_paired_count": 1
}
```

## Connection lifecycle

1. Device boots, advertises as `obol-XXXX` (last 4 of MAC).
2. Daemon scans, finds it, connects, reads Char C, writes Char B (config).
3. Daemon writes Char A every 2s.
4. On disconnect, device resumes advertising. Daemon retries with
   exponential backoff up to 30s.

## Versioning

Bump `v` only on incompatible changes. Adding optional fields is NOT
breaking. Firmware logs and ignores unknown `v`.

## Why CBOR

- ~3× more compact than JSON for typed numeric data
- Fits in one MTU exchange even with 8 keys
- Minimal decoder on device (single .cpp, no library)
- cbor2 on daemon side is one line

## Why not WiFi + HTTP?

- No credentials on device (WiFi password is a secret)
- BLE is paired, scoped, and present anyway for HID
- Lower power
- One transport, fewer failure modes
