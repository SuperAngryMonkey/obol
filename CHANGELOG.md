# CHANGELOG

All notable changes to cyranometer. Format follows Keep a Changelog.

## [Unreleased]

### Added
- Initial repo scaffold.
- Doc suite: README, HANDOFF, CHANGELOG, SECURITY, DESIGN, OPERATIONS, PROTOCOL.
- Firmware skeleton: PlatformIO project for M5Stack Core2 for AWS.
- Daemon skeleton: Python 3.11+ with bleak + httpx, ccusage and Admin API
  source modules.
- macOS Keychain integration for admin API key custody.

### Changed
- **Standalone architecture.** Originally drafted with a Heimdall
  passthrough for the admin key (following the Cerberus pattern used by
  Ferryman, deathwobble, etc.). Reversed before first commit because
  cyranometer is read-only — it doesn't carry the blast radius the
  Cerberus pattern was designed for. Admin key now lives in macOS
  Keychain, called directly. See HANDOFF.md "When to add Heimdall (v2)"
  for the trigger conditions to revisit this decision.

## [0.1.0] — TBD

First flashable build target. To ship this version:

- All five candle sprite frame sets drawn.
- BLE GATT round trip verified between daemon and firmware.
- Admin key in Keychain, end-to-end test against `/v1/organizations/me`.
- LED ring driver working with subscription-burn mode.
- launchd plist installed and surviving a reboot.
