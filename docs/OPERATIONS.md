# OPERATIONS

How to flash the firmware, install the daemon, and survive day-to-day.

## Prerequisites

- macOS Sonoma+.
- Python 3.11+ (system or via `uv`).
- Node 18+ for `ccusage`.
- PlatformIO Core (`pip install platformio` or via VS Code extension).
- Anthropic Console **organization** account with **admin role**
  (individual accounts can't use the Admin API).

## First-time setup

### 1. Install ccusage

```bash
npm install -g ccusage
ccusage --help    # verify
```

### 2. Generate an Anthropic Admin API key

Console → Settings → Admin Keys → Create. Copy the `sk-ant-admin-...` key.

### 3. Put the key in macOS Keychain

```bash
security add-generic-password \
    -a "$USER" \
    -s "cyranometer-admin-key" \
    -w "sk-ant-admin-..."
```

Verify it's there:

```bash
security find-generic-password -s "cyranometer-admin-key"
# should print attributes; will NOT print the value without -w
```

Test the key works end-to-end against Anthropic:

```bash
ADMIN_KEY=$(security find-generic-password -s "cyranometer-admin-key" -w)
curl https://api.anthropic.com/v1/organizations/me \
  -H "anthropic-version: 2023-06-01" \
  -H "x-api-key: $ADMIN_KEY"
# → {"id": "...", "type": "organization", "name": "..."}
unset ADMIN_KEY   # don't leave it in env
```

If you get 401, the key is wrong or revoked. If 403, the key is valid but
the account is individual (not org) or the user doesn't have admin role.

### 4. Flash the firmware

Plug Core2 for AWS into USB-C.

```bash
cd firmware
pio run -t upload
pio device monitor    # to see logs
```

First boot: Screen 4 will show "BLE advertising — pair from daemon."

### 5. Install the daemon

```bash
cd daemon
uv venv && source .venv/bin/activate
uv pip install -e .

mkdir -p ~/.cyranometer
cp config.toml.example ~/.cyranometer/config.toml
# Edit: set monthly_budget_usd to your real number; everything else has
# sensible defaults.

cyranometerd --once    # smoke test: one fetch, print, exit
```

The first time `cyranometerd` reads the admin key, macOS will pop a
Keychain prompt asking whether to allow the daemon to access
`cyranometer-admin-key`. Choose **Always Allow** so the prompt doesn't
recur. (If you're running under launchd, see step 7 for the prompt
workaround.)

Then run for real:

```bash
cyranometerd
```

### 6. Pair the device

With the daemon running, it will discover the device by name
(`cyranometer-<last4-mac>`). On Screen 4 of the device, press REPAIR if
nothing happens within 30s. Once paired, NVS persists across reboots.

### 7. Install launchd plist

```bash
cp daemon/launchd/com.cyranometer.daemon.plist ~/Library/LaunchAgents/
launchctl load ~/Library/LaunchAgents/com.cyranometer.daemon.plist
launchctl start com.cyranometer.daemon
```

Logs at `~/Library/Logs/cyranometer-daemon.log`.

**Keychain prompt under launchd:** the first time the daemon runs under
launchd (different process context than your terminal), macOS will prompt
for Keychain access *but the prompt isn't visible* — it'll appear stuck.
Two ways around this:

- **Easiest:** run `cyranometerd --once` interactively from Terminal once
  before installing the plist. When prompted, click "Always Allow". The
  ACL applies to the daemon binary path; launchd then runs without
  prompting.
- **Belt and suspenders:** add the daemon binary to Keychain's access
  list explicitly via Keychain Access.app → search for
  "cyranometer-admin-key" → Access Control → add the daemon binary.

## Day-to-day

The device should Just Work after setup. It powers from USB-C (any 5V
source, but a charger on your desk is the obvious choice). The 390 mAh
battery covers brief unplugs.

To check daemon health:
```bash
tail -f ~/Library/Logs/cyranometer-daemon.log
```

To force-refresh:
```bash
launchctl kickstart -k gui/$UID/com.cyranometer.daemon
```

To rotate the admin key:
```bash
security delete-generic-password -a "$USER" -s "cyranometer-admin-key"
security add-generic-password -a "$USER" -s "cyranometer-admin-key" \
    -w "sk-ant-admin-NEW..."
launchctl kickstart -k gui/$UID/com.cyranometer.daemon
```

## Troubleshooting

**Device shows "no daemon" for >30s.**
Daemon crashed or BLE link dropped. Check log. Common: macOS denied
Bluetooth permission to the daemon binary. System Settings → Privacy &
Security → Bluetooth → allow Python (or the daemon binary).

**Subscription panel says "ccusage not found".**
`which ccusage` from the daemon's environment. launchd has a minimal PATH;
the plist sets one but if your `ccusage` is elsewhere, put the full path
in `config.toml` under `[subscription] ccusage_bin = "/full/path/ccusage"`.

**API panel says "401" in logs.**
Admin key is invalid or revoked. Generate a new one in Console and
re-deposit in Keychain (see "rotate the admin key" above).

**API panel says "403" in logs.**
Key is valid but your account isn't an org (individual accounts can't use
the Admin API) or you don't have admin role on the org.

**API panel says "no admin key in Keychain".**
Keychain entry missing — re-run step 3. Or the daemon doesn't have ACL
access — re-run step 7's "belt and suspenders".

**Candle stuck on Smoke.**
Window hit 100% in the last reading. Should clear when ccusage reports the
new window. If it doesn't, the daemon may be caching stale data — restart it.

**Ring stops updating but screen is fine.**
GPIO 25 SK6812 driver may have desynced from a brownout. Restart the
device (power button hold 6s).

## Backup and recovery

There's nothing to back up except this git repo and your config.toml. The
admin key in Keychain stays on the Mac and does NOT sync to iCloud.

If you switch Macs:
1. `git clone` the repo
2. Run step 3 (Keychain) and step 5 (daemon install) on the new Mac
3. Repair the device on Screen 4 to clear the old bond

Lose the device? Flash a new one, repair on Screen 4.
