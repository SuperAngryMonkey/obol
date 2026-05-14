# SECURITY

## Threat model

cyranometer is a desk meter on a single Mac, paired by BLE to a Core2 for
AWS device. Threats considered:

1. **Anthropic Admin API key exposure.** The admin key has organization-wide
   read access to usage and cost data. If leaked, an attacker sees spend
   patterns and can correlate to project activity. Cannot be used to make
   inference calls or spend money.
2. **BLE pairing hijack.** Another nearby device claiming to be the daemon.
3. **Stolen device.** Someone walking off with the Core2.
4. **Firmware tamper.** Modified firmware exfiltrating data over BLE or WiFi.

## Mitigations

### Admin API key

The key lives in **macOS Keychain** under service `cyranometer-admin-key`,
not in config files, not in environment variables, not in `.env` files.

Reasons this matters:

- **Not in env.** Environment variables are visible to anyone who can `ps
  -E` your processes, are inherited by every child process the daemon
  spawns (subprocess.run of ccusage, etc.), and survive in shell history if
  you ever `export` them by hand.
- **Not in config files.** A `~/.cyranometer/config.toml` with the key in
  it would be backed up to Time Machine, which can sync to iCloud
  depending on Mac settings. Keychain entries are not backed up the same
  way.
- **Per-app ACL.** Keychain entries have access lists. The first time the
  daemon binary touches the key, macOS prompts; thereafter, only that
  binary path (and `security` CLI) can read it without prompting again.

To set:

```bash
security add-generic-password \
    -a "$USER" -s "cyranometer-admin-key" \
    -w "sk-ant-admin-..."
```

To rotate:

```bash
# Revoke old key in Console → Settings → Admin Keys
# Generate new one, then:
security delete-generic-password -a "$USER" -s "cyranometer-admin-key"
security add-generic-password -a "$USER" -s "cyranometer-admin-key" \
    -w "sk-ant-admin-NEW..."
# Restart daemon to pick up the new key:
launchctl kickstart -k gui/$UID/com.cyranometer.daemon
```

If you swap Macs, re-add to Keychain on the new machine. The key does NOT
sync to iCloud Keychain (generic passwords are local-only by default).

### BLE pairing

NimBLE bonding with persisted keys (`NimBLEDevice::setSecurityAuth(true,
true, true)` — bond, MITM, secure connections). First-pair confirmation on
Screen 4 via touch button. Pairing keys persist in NVS across reboots.

To clear pairing: long-press BtnB on Screen 4 for 3 seconds, confirm on
screen. Wipes the bonding NVS partition.

### Stolen device

Device is read-only with respect to the laptop — it can send HID keystrokes
and receive usage data, nothing else. No credentials, no API keys, no
session tokens on the device. Worst case: someone watches your token burn
animations.

The ATECC608B secure element is present and could anchor device identity
for mTLS to a future server, making a stolen device unable to receive data.
Not implemented in v1 (scoped for v2).

### Firmware

Source code in this repo. Build with `pio run` from clean checkout, flash
over USB-C. No OTA in v1 — explicit out of scope to avoid widening the
attack surface. If you want OTA later, sign the images with a key held in
Keychain.

## What's NOT protected

- WiFi credentials, if you enable WiFi. v1 doesn't enable WiFi at all —
  everything goes over BLE. Don't add WiFi without revisiting this section.
- The display itself. Anyone in line of sight sees your token burn.
- Time Machine backup of the daemon's source tree — fine to back up, no
  secrets there. Just don't put secrets in the repo.

## Reporting

This is a personal project. Open an issue or email ghost@800poundgorilla.
