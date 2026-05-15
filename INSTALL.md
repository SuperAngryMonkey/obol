# Install

End-to-end setup for **obol** on macOS. About 15 minutes if you've never done
this before, less if you already have Homebrew + PlatformIO installed.

> If you want the gory operational details — log paths, troubleshooting, key
> rotation, multi-Mac migration — see [`docs/OPERATIONS.md`](docs/OPERATIONS.md).
> This file is the happy path.

## What you'll need

- **macOS Sonoma or later** (Bluetooth + Keychain APIs)
- **An M5Stack Core2 for AWS** (yellow case, ATECC608B secure element,
  SK6812 LED ring) and a USB-C cable
- **An Anthropic Console account, configured as an organization** (not
  "Individual Org"). You must have **admin role** on the org.
- A few minutes of patience for the first PlatformIO build (~200 MB
  of toolchain downloads).

## Quick install (two commands)

If you have Homebrew already and just want it running:

```bash
git clone https://github.com/SuperAngryMonkey/obol.git
cd obol
./install.sh                # installs deps, venv, plist scaffold
source daemon/.venv/bin/activate
obold setup                 # interactive wizard for keys + auth
```

`obold setup` walks you through:

- Creating `~/.obol/config.toml`
- Generating your Anthropic admin key (opens Console in your browser)
- Storing it in macOS Keychain
- Verifying it works with a real API call
- Checking Claude Code is logged in (for the Max-plan screen)
- Optionally installing the launchd plist for auto-start

End to end in about two minutes. Skip to **[step 8: flash and run](#7-pair-and-run)**
when it finishes.

## Manual install

Prefer to do it yourself, or the script failed? Here are the steps it would
have run.

### 1. Install prerequisites

```bash
brew install python@3.12 platformio
```

### 2. Clone and venv

```bash
git clone https://github.com/SuperAngryMonkey/obol.git
cd obol/daemon
/opt/homebrew/bin/python3.12 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -e .
```

`obold` should now be on your `$PATH` (inside the venv):

```bash
which obold
```

### 3. Config file

```bash
mkdir -p ~/.obol
cp config.toml.example ~/.obol/config.toml
```

Edit `~/.obol/config.toml` and set `monthly_budget_usd` to whatever cap
you want the gauge to measure against. Leave everything else default.

### 4. Admin API key

Generate the key:

1. Go to **https://console.anthropic.com**
2. Settings → **Admin Keys** → **Create Admin Key**
3. Copy the `sk-ant-admin-...` value

Drop it into macOS Keychain — no echo, no shell history:

```bash
security add-generic-password -a "$USER" -s "obol-admin-key" -w
```

It will prompt twice (`password data for new item:` and
`retype password for new item:`). Paste your key at both prompts and hit
Enter. The key goes straight to Keychain, never appears on-screen.

> **Don't have an "Admin Keys" option in Console?** Your account is set
> up as an "Individual Org". Click the "Collaborate with friends and
> teammates" banner in Organization settings to convert it to a real
> organization (free, takes 2 minutes, you can stay a single-member
> org). Then come back here.

### 5. Smoke test the daemon

```bash
obold --once
```

This pulls a single snapshot from Anthropic and prints per-key spend.
No BLE involved. macOS may prompt for Keychain access — click **Always
Allow**.

Expected output:

```
Month-to-date: $1.2513
Today:         $0.0000
Burn/hour:     $0.0000
Budget:        $20.00  (6.3%)
Projection:    $2.77

Per key:
  CyranoPi        MTD $ 0.9393  today $ 0.0000  id=apikey_01Bweb...
  Cyrano-Task     MTD $ 0.2758  today $ 0.0000  id=apikey_01MSqy...
  Sentinel        MTD $ 0.0182  today $ 0.0000  id=apikey_01JhMj...
  photosith       MTD $ 0.0179  today $ 0.0000  id=apikey_01NFLz...
```

The numbers should match what you see at
**console.anthropic.com → Cost** (with Group by → API Key selected).

If the keys show as bare `apikey_01...` IDs without names, edit
`~/.obol/config.toml` and add mappings under `[api.key_names]`:

```toml
[api.key_names]
"apikey_01BwebkqFd6JMwFeoKjLibA5" = "CyranoPi"
"apikey_01MSqyJ1uv6JH7dnkQQ4sSVZ" = "Cyrano-Task"
# ...etc
```

### 6. Flash the firmware

Plug the Core2 in via USB-C, then:

```bash
cd ../firmware     # from daemon/, jump to firmware/
pio run -t upload
```

First build pulls the ESP32 toolchain — a few minutes, one-time. Then
the actual flash takes ~30 seconds.

When you see `[SUCCESS]`, the device boots, shows the **Total** screen
with "waiting for daemon…", and the LED ring does a slow blue chase.

### 7. Pair and run

**Important first-time step:** if the device showed up automatically in
**System Settings → Bluetooth** as a paired keyboard, **forget it there
first** (click the ⓘ icon → Forget This Device). This is the HID side
of the device pairing; the daemon needs the other (GATT) side, and
having the HID side pre-paired can block BLE discovery on some macOS
versions.

Then:

```bash
cd ../daemon
source .venv/bin/activate
obold
```

Within ~30 seconds the daemon discovers the device, connects, and starts
pushing usage. The device screen flips from "waiting for daemon…" to
your real numbers. The LED ring goes from blue chase to a color-coded
budget meter.

### 8. (Optional) launchd auto-start

So the daemon runs at login without you starting it:

```bash
cp daemon/launchd/com.obol.daemon.plist ~/Library/LaunchAgents/
launchctl load ~/Library/LaunchAgents/com.obol.daemon.plist
launchctl start com.obol.daemon
```

Logs go to `~/Library/Logs/obol-daemon.log`.

> **Heads up:** the first time the daemon runs under launchd (different
> process context than your terminal), macOS may prompt for Keychain
> access but the dialog can be invisible. Workaround: run `obold --once`
> from Terminal once *before* installing the plist, click "Always
> Allow" when the Keychain prompt appears. The ACL applies to the daemon
> binary path; launchd then runs without prompting.

## What it should look like

Once everything's up:

- **Device screen** shows your MTD spend, a gauge against your budget,
  today's burn, projected month-end
- **Swipe left** → per-key table
- **Swipe left again** → today only
- **Swipe left again** → status (BLE/daemon/FW/uptime)
- **LED ring** = color-coded budget meter (green → amber → red)
- **The three cap-touch buttons** below the screen send BLE HID keystrokes
  (Space, Shift+Tab, Cmd+Esc) to whichever Mac app has focus

## Troubleshooting

- **Daemon scans forever, never finds device.** Forget the device in
  System Settings → Bluetooth (see step 7).
- **"401" or "403" in logs.** Admin key invalid, or your org account is
  still "Individual Org". See step 4.
- **`obold: command not found`.** You're not in the venv. `source
  ~/Projects/obol/daemon/.venv/bin/activate`.
- **"Module not found".** Rare; the install script should have caught
  this. Re-run `pip install -e .` from inside `daemon/`.

For anything else, see [`docs/OPERATIONS.md`](docs/OPERATIONS.md).

## Uninstall

```bash
# Stop and remove the daemon
launchctl unload ~/Library/LaunchAgents/com.obol.daemon.plist 2>/dev/null
rm ~/Library/LaunchAgents/com.obol.daemon.plist

# Remove the venv and config
rm -rf ~/Projects/obol/daemon/.venv
rm -rf ~/.obol

# Remove the Keychain entry
security delete-generic-password -s "obol-admin-key"

# Forget the device in System Settings → Bluetooth manually
```

The firmware stays on the device until you flash something else over it.
