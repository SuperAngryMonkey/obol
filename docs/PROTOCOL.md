# PROTOCOL

BLE GATT contract between daemon and device. Change with care — both sides
must agree.

## Composite peripheral

The device exposes two services simultaneously:

1. **Standard BLE HID** — keyboard role, sends Space / Shift+Tab / Cmd+Esc
   etc. NimBLE-Arduino's `BleKeyboard` handles the descriptors.
2. **Cyranometer GATT service** — custom, defined below.

## UUIDs

```
Service:    6379616E-6F6D-6574-6572-637972616E6F   ("cyranometero-cyrano")
  Char A:   6379616E-6F6D-6574-6572-7573616765BB   "usage"  (notify, write_no_resp)
  Char B:   6379616E-6F6D-6574-6572-636F6E66BBBB   "config" (write)
  Char C:   6379616E-6F6D-6574-6572-696E666FBBBB   "info"   (read)
```

Generated from ASCII of "cyranometer"; not a registered Bluetooth SIG
service. Fine for personal use.

## Char A — usage (daemon → device)

Daemon writes (or sends notification, depending on direction inversion;
practically the daemon is the GATT client and writes to a writable char).
Cadence: every 2 seconds while the daemon is running.

Payload: **CBOR**, not JSON. CBOR is roughly 1/3 the size of equivalent
JSON, fits comfortably in a single MTU exchange (typical negotiated MTU on
ESP32 is 247 bytes; payload below is ~120 bytes).

```cbor
{
  "v": 1,                            ; protocol version
  "ts": 1731600000,                  ; unix epoch, daemon clock
  "sub": {                           ; subscription block, may be null
    "tokens_used": 872400,
    "tokens_budget": 1200000,
    "window_pct": 0.727,             ; 0.0–1.0
    "window_resets_at": 1731609840,  ; unix epoch
    "burn_tok_per_min": 2140,
    "value_usd": 4.87,               ; notional, decimal
    "top_model": "claude-sonnet-4-6",
    "top_model_pct": 0.89,
    "sparkline": [12, 18, 22, ...]   ; last 60 minutes, tok/min, max 60 ints
  },
  "api": {                           ; api block, may be null
    "spend_mtd_usd": 187.42,
    "spend_today_usd": 12.04,
    "burn_usd_per_hour": 1.50,
    "budget_monthly_usd": 300.00,
    "budget_pct": 0.624,
    "top_model": "claude-opus-4-7",
    "top_model_usd": 94.13,
    "projection_usd": 402.10,
    "over_budget": true,
    "billing_period_start": "2026-05-01",
    "billing_period_end": "2026-05-31"
  }
}
```

Either `sub` or `api` may be null if the daemon couldn't fetch from that
source. The device handles missing data by showing "—" in the corresponding
panel rather than stale numbers.

Field omissions are allowed for forward compatibility; firmware ignores
unknown keys.

## Char B — config (daemon → device)

Less-frequent writes. Daemon sends only on change.

```cbor
{
  "v": 1,
  "ring_source": "sub",              ; "sub" | "api" | "off"
  "ring_brightness": 32,             ; 0–255
  "screen_brightness": 128,          ; 0–255
  "screen_timeout_s": 30,            ; 0 = never
  "default_screen": 1                ; 1–4
}
```

## Char C — info (device → daemon, on read)

Daemon reads on connect.

```cbor
{
  "v": 1,
  "fw": "0.1.0",
  "hw": "core2-for-aws",
  "uptime_s": 15123,
  "battery_pct": 87,                 ; -1 if no battery
  "on_usb": true,
  "free_heap": 142336,
  "ble_paired_count": 1
}
```

## Connection lifecycle

1. Device boots, advertises as `cyranometer-XXXX` (last 4 of MAC).
2. Daemon scans, finds it, connects, reads Char C, subscribes to Char A
   notifications (well, opens a write handle; see note above).
3. Daemon writes config (Char B) once.
4. Daemon writes usage (Char A) every 2 seconds.
5. On disconnect, device resumes advertising. Daemon retries with
   exponential backoff up to 30s.

## Versioning

Bump `v` only on incompatible changes. Adding optional fields is not a
breaking change. The device logs and ignores payloads with a `v` it
doesn't recognize.

## Why not WiFi + HTTP?

- No credentials on the device (WiFi password is a secret).
- BLE is paired, scoped, and present anyway for HID.
- Lower power (matters in case of unplug).
- One transport, fewer failure modes.

## Why not just BLE serial (SPP-over-BLE)?

GATT with typed chars beats a byte stream for this — explicit fields,
explicit semantics, structured payloads, easier to evolve. SPP would mean
inventing a framing protocol on top.
