# OPERATIONS

## Prerequisites

- macOS Sonoma+ on the Mac that runs the daemon
- Python 3.11+ (Homebrew: `/opt/homebrew/bin/python3.12`)
- PlatformIO Core (`brew install platformio`)
- Anthropic Console **organization** account, admin role
- Core2 for AWS with USB-C cable

## First-time setup

### 1. Generate an Anthropic Admin Key

Console → Settings → Admin Keys → Create.

Copy the `sk-ant-admin-...` key. (If you only see "API Keys" without an
"Admin Keys" section, your account is still an individual org — convert
via the "Collaborate with friends and teammates" banner first.)

### 2. Put it in Keychain

```bash
security add-generic-password -a "$USER" -s "obol-admin-key" -w
```

The `-w` with no value triggers an interactive prompt (no echo, like sudo).
Paste your key at both the "password data" and "retype" prompts. The key
never lands in shell history.

Verify it round-trips:

```bash
ADMIN_KEY=$(security find-generic-password -s "obol-admin-key" -w); \
  curl -s https://api.anthropic.com/v1/organizations/me \
  -H "anthropic-version: 2023-06-01" \
  -H "x-api-key: $ADMIN_KEY"; \
  unset ADMIN_KEY; echo
```

Expected: JSON blob with your org info. Click "Always Allow" on the
Keychain prompt the first time.

### 3. Flash the firmware

```bash
cd firmware
pio run -t upload
pio device monitor    # optional, watch boot logs
```

The Core2 boots, shows the Total screen with "waiting for daemon...",
BLE advertises as `obol-XXXX` (last 4 of MAC), LED ring does a slow blue
chase.

### 4. Install the daemon

```bash
cd ../daemon
/opt/homebrew/bin/python3.12 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -e .

mkdir -p ~/.obol
cp config.toml.example ~/.obol/config.toml
# Edit ~/.obol/config.toml — at minimum set monthly_budget_usd
```

### 5. Smoke test

```bash
obold --once
```

This does a single fetch from Anthropic, prints per-key spend, exits. No
BLE involved. macOS may pop a Keychain prompt — click Always Allow.

Expected output: `Month-to-date: $X.XX`, then a per-key table. If you see
zero keys, you have no usage yet (or the admin key has no access — check
step 2).

### 6. Map your API keys to names

Edit `~/.obol/config.toml`, find the `[api.key_names]` section, and add
lines mapping the full `apikey_01...` IDs from the smoke-test output to
human-readable names:

```toml
[api.key_names]
"apikey_01BwebkqFd6JMwFeoKjLibA5" = "CyranoPi"
"apikey_01MSqyJ1uv6JH7dnkQQ4sSVZ" = "Cyrano-Task"
"apikey_01JhMjDHiEw6HS5wMd8uWpfn" = "Sentinel"
"apikey_01NFLzfCdMw9uCC12ZJY13c3" = "photosith"
```

Re-run `obold --once` — names should now appear instead of ID suffixes.

### 7. Run for real

```bash
obold
```

Daemon scans for the device, pairs over BLE, starts pushing every 2s.
Device screen jumps from "waiting for daemon..." to live numbers. LED
ring goes from blue chase to color-coded budget meter.

Leave the terminal open. To run in background later, install the launchd
plist (step 8).

### 8. launchd plist (optional, run at login)

```bash
cp daemon/launchd/com.obol.daemon.plist ~/Library/LaunchAgents/
launchctl load ~/Library/LaunchAgents/com.obol.daemon.plist
launchctl start com.obol.daemon
```

Logs at `~/Library/Logs/obol-daemon.log`.

**Keychain ACL gotcha:** launchd runs the daemon in a different process
context. The first time the daemon under launchd tries to read the key,
macOS prompts but the prompt is invisible. Workaround: run `obold --once`
interactively from Terminal once before installing the plist. When the
Keychain prompt appears, click **Always Allow**. The ACL applies to the
daemon binary path; launchd then runs without prompting.

## Day-to-day

The device should Just Work after setup. USB-C power, battery covers
brief unplugs.

## Adding a new API key

This is the easy part. **You don't need to touch obol at all.**

1. Go to **https://console.anthropic.com → API Keys → Create Key**
2. Give it a meaningful name (e.g. `palantir-agent`)
3. Use the key in your new agent / Pi / service

Within an hour, obol's key directory refresh picks up the new name from
Console. Within the next minute after that, if the key has any usage,
it appears on the device — labeled with the name you gave it in
Console. **Zero config changes.**

If you want the name to refresh sooner than an hour, restart the daemon:

```bash
launchctl kickstart -k gui/$UID/com.obol.daemon
```

Or run `obold --once` to see the directory state immediately.

### Overriding the displayed name

If Console has a long name (e.g. `production-tailnet-monitoring-agent-v3`)
and you want it shorter on the small screen, edit `~/.obol/config.toml`:

```toml
[api.key_names]
"apikey_01XXXXXXXXXXXXXX" = "palantir"
```

The full key ID is visible in `obold --once` output. Config overrides
always win over Console names.

Check daemon health:
```bash
tail -f ~/Library/Logs/obol-daemon.log
```

Force-refresh:
```bash
launchctl kickstart -k gui/$UID/com.obol.daemon
```

Rotate admin key:
```bash
security delete-generic-password -s "obol-admin-key"
security add-generic-password -a "$USER" -s "obol-admin-key" -w
launchctl kickstart -k gui/$UID/com.obol.daemon
```

## Troubleshooting

**"waiting for daemon..." persists on device.**
Daemon crashed or BLE link dropped. Check log. Common: macOS denied
Bluetooth permission. System Settings → Privacy & Security → Bluetooth →
allow the daemon's Python.

**Daemon errors with "no admin key in Keychain".**
Re-run step 2. Or daemon doesn't have ACL access — re-run step 8 gotcha.

**Daemon errors 401.**
Admin key invalid or revoked. Generate new (step 1) and re-deposit (step 2).

**Daemon errors 403.**
Key valid but lacks admin role on org, or account is still individual.

**Numbers don't match Console.**
Should match within rounding. If significantly off, check `pricing.py`
matches current Anthropic rates (rates change). Update if Anthropic
shipped new pricing.

**LED ring stops, screen still fine.**
SK6812 driver desync from brownout. Power-cycle the device (hold power 6s).

**New API key not showing up.**
Add it to `~/.obol/config.toml` under `[api.key_names]` and restart
daemon. Until then it shows as last-6 char suffix.

## Backup and recovery

Nothing to back up except this repo and `~/.obol/config.toml`. Admin key
stays on the Mac in Keychain (does NOT sync to iCloud).

If you swap Macs:
1. `git clone` the repo
2. Run step 2 (Keychain) and step 4 (daemon install) on new Mac
3. Repair device on Status screen to clear old bond
