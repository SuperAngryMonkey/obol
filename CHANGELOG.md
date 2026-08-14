# CHANGELOG

All notable changes. Format follows Keep a Changelog.

## [1.2.3] — 2026-06-05

### Fixed
- **Payload size exceeded MTU when 5+ API keys present.** The per-key
  array pushed the CBOR payload from 482 bytes (4 keys) to 522 bytes
  (5 keys), one byte over the practical ATT MTU. Writes succeeded at
  the bleak level but were silently truncated on the device, causing
  the screens to show "DAEMON STALE" indefinitely.

### Changed
- **Removed Per Key screen.** Device now has 4 screens (TOTAL / TODAY
  / PLAN / STATUS) instead of 5. The per-key breakdown is still
  visible in the daemon logs and at console.anthropic.com — it just
  no longer renders on the device. This gives the payload plenty of
  headroom (~250 bytes vs. previous 522) and prevents future MTU
  issues as your key count grows.
- **NimBLE security set to no-auth.** `setSecurityAuth(false,false,false)`
  + `setSecurityIOCap(NO_INPUT_OUTPUT)` prevents macOS from trying to
  encrypt the link based on stale HID-era bonds. Applied during the
  May 18 patching session; this is the first public release that
  includes it.

## [1.2.2] — 2026-05-16

### Fixed
- **BLE write throttling.** Removing the HID composite peripheral
  (`HidKeyboard::begin`) from firmware setup resolves a months-long
  intermittent issue where the device received exactly ONE write
  per connection, then went silent until the daemon timed out and
  reconnected ~75 seconds later. Root cause: macOS prioritized the
  HID keyboard side of the composite peripheral over our custom GATT
  service, starving writes after the initial handshake. Symptoms:
  daemon log showed connect/disconnect every ~75s, firmware monitor
  showed `mtu update event` then nothing, device displayed stale
  data. After fix: writes flow every 2 seconds with zero drops.

### Changed
- The three cap-touch buttons on the device no longer send keystrokes
  to the host. The buttons remain physically functional but their
  HID handlers are commented out. A future release may re-introduce
  HID behind a config flag for users who want it AND don't mind the
  BLE pairing complexity.

## [1.2.0] — 2026-05-14


### Added
- **`obold setup`** — interactive onboarding wizard. New users (or new
  Macs) run a single command and get walked through every step: config
  bootstrap, admin key generation + Keychain storage, key verification
  against the real Admin API, Claude Code login check, optional launchd
  plist install. End to end in ~2 minutes.
- **Better 403 error message** — when `usage_report` returns 403, the
  daemon now explains: either you lack admin role, OR your account is
  still set up as "Individual Org", with a link to the conversion page.
  This was the most common new-user wall-bang.

### Changed
- README and INSTALL.md updated to recommend `obold setup` as the
  primary onboarding path. Manual steps remain documented as fallback.

## [1.1.1] — 2026-05-14

### Fixed
- **BLE write hangs on v3 payloads.** v1.1.0 grew the payload from ~200
  to 588 bytes by adding the Max-plan block. Default BLE ATT MTU is 23,
  so writes hung silently and the daemon kept reconnecting. Fixed two
  ways:
  - Firmware now calls `NimBLEDevice::setMTU(517)` in BLE init.
  - Daemon payload trimmed: dropped `billing_period_*` (saved 22 bytes)
    and per-key `id_suffix` (saved ~60 bytes). Payload now 482 bytes.
- Status screen no longer renders empty billing period strings.

## [1.1.0] — 2026-05-14

### Added
- **Fifth screen: MAX PLAN.** Shows real-time utilization of your Claude
  Max subscription's 5-hour rolling window, plus weekly window when
  available. Reads the Claude Code OAuth token from macOS Keychain
  (service `Claude Code-credentials`), makes a 1-Haiku-token ping to
  Anthropic every 5 minutes, and parses the `anthropic-ratelimit-unified-5h-utilization`
  response headers. Costs about $0.40/month at default cadence. Same
  technique [Clawdmeter](https://github.com/HermannBjorgvin/Clawdmeter)
  uses, ported to obol's architecture.
- New module `daemon/obol/sources/max_utilization.py` — handles Keychain
  read, ping call, header parsing, and OAuth refresh-token rotation when
  the access token expires.
- New config block `[max_subscription]` in config.toml — `enabled` and
  `poll_interval_sec`. Enabled by default.
- BLE protocol bumped to v3 — payload now has both `api` (cost) and
  `max` (subscription) blocks, either or both may be present.

### Changed
- `SCREEN_COUNT` 4 → 5. New ordering: TOTAL, PER_KEY, TODAY, **MAX_SUB**, STATUS.
- `obold --once` now prints Max-plan utilization at the bottom.
- Firmware version 1.0.0 → 1.1.0.

### Note
- This feature requires Claude Code CLI installed and authenticated
  (`claude auth login`). The OAuth flow is what gives us the token that
  encodes the Max subscription identity. Without it, screen 5 stays
  blank (firmware shows "waiting for daemon...") and the daemon's max
  loop logs a warning every poll.

## [1.0.0] — 2026-05-14

### Renamed
- **Project renamed from `cyranometer` to `obol`.** Greek epigraph (ναῦλον τῷ
  πορθμεῖ, "Fare for the ferryman"). Pairs conceptually with the planned
  Ferryman project — Ferryman is Charon, obol is the fare. Cyrano/candle
  metaphor retired with v0.2's pivot to numeric per-key dashboard.

### Added
- **`install.sh`** — end-to-end macOS installer. Idempotent.
- **`INSTALL.md`** — quickstart guide separate from the OPERATIONS manual.
- **Self-discovering key names.** New `sources/key_directory.py` module
  queries `/v1/organizations/api_keys` every hour and merges Console
  names with the per-key cost data. Add a new API key in Console with a
  meaningful name — it shows up on the device automatically. The
  `[api.key_names]` config section is now an override layer, no longer
  the only name source.

### Changed
- BLE service UUIDs updated to encode "obol" + "charon" in ASCII bytes.
- BLE device name prefix: `cyranometer-` → `obol-`.
- Keychain service: `cyranometer-admin-key` → `obol-admin-key`.
- launchd label: `com.cyranometer.daemon` → `com.obol.daemon`.
- Python package: `cyranometer` → `obol`. Binary: `cyranometerd` → `obold`.
- Config directory: `~/.cyranometer/` → `~/.obol/`.

### Verified end-to-end
- Firmware flashed and booting on M5Stack Core2 for AWS.
- Daemon polling Anthropic Admin API every 60s.
- Numbers match Console exactly across all four API keys.
- BLE handoff working, device displaying real numbers.

## [0.2.0] — 2026-05-14 (pre-rename)

### Changed
- **Architectural pivot.** Original cyranometer concept was a Claude Code
  subscription burn meter with a pixel-art candle. After three discovery
  steps:
  1. User doesn't run Claude Code — ccusage source had nothing to read
  2. User on Max desktop only — Max usage not exposed via any API
  3. Real API spend is per-key, tracked separately from Max
- Rebuilt as a **per-API-key cost dashboard**:
  - Four screens: Total / Per-key / Today / Status
  - No candle (replaced with clean numeric Total screen)
  - Cost computed from tokens × rate-card on the daemon side
- LVGL removed entirely — M5GFX bundles its own LVGL internally and the
  two collided. UI now uses M5GFX direct drawing.

### Added
- `pricing.py` — Anthropic rate-card, single source of truth.
- `sources/per_key_cost.py` — usage_report polling + cost math.
- Custom swipe detection (M5.Touch.getDetail) replacing LVGL gestures.

### Removed
- LVGL dependency.
- ccusage source (subscription tracking).
- cost_report source (replaced with usage_report since it can't group by key).
- All Cyrano/Rostand/candle references — see v1.0 rename.

## [0.1.0] — 2026-05-14 (pre-rename, never shipped)

### Added
- Initial cyranometer scaffold: firmware skeleton, daemon skeleton,
  doc suite, Admin API integration via Heimdall passthrough.
- macOS Keychain integration for admin key custody.

### Changed
- Dropped Heimdall passthrough before first flash. Read-only meter
  doesn't warrant the Cerberus pattern.
