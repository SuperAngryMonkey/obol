#!/usr/bin/env bash
# install.sh — set up the obol daemon on macOS.
#
# What it does, in order:
#   1. Checks prerequisites (Homebrew, Python 3.11+, platformio)
#   2. Creates a Python 3.12 venv in daemon/.venv
#   3. Installs the obol package and its dependencies
#   4. Bootstraps ~/.obol/config.toml from the example
#   5. Walks you through dropping your admin key into Keychain
#   6. Optionally installs the launchd plist for auto-start
#
# Idempotent — safe to re-run.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DAEMON_DIR="$ROOT/daemon"
CONFIG_DIR="$HOME/.obol"
CONFIG_FILE="$CONFIG_DIR/config.toml"
PLIST_SRC="$DAEMON_DIR/launchd/com.obol.daemon.plist"
PLIST_DST="$HOME/Library/LaunchAgents/com.obol.daemon.plist"

# --- Cosmetic helpers ---
BOLD=$(tput bold 2>/dev/null || echo "")
DIM=$(tput dim 2>/dev/null || echo "")
RESET=$(tput sgr0 2>/dev/null || echo "")
OK="${BOLD}✓${RESET}"
WARN="${BOLD}!${RESET}"
INFO="${BOLD}→${RESET}"

step() { echo; echo "${BOLD}$1${RESET}"; }
ok()   { echo "  ${OK} $1"; }
warn() { echo "  ${WARN} $1"; }
info() { echo "  ${INFO} $1"; }
fail() { echo "  ✗ $1" >&2; exit 1; }

# --- 1. Prerequisites ---
step "1. Checking prerequisites"

if [[ "$(uname)" != "Darwin" ]]; then
  fail "obol's installer is macOS-only (Keychain integration). Manual install steps live in docs/OPERATIONS.md."
fi
ok "macOS detected"

if ! command -v brew >/dev/null 2>&1; then
  fail "Homebrew not found. Install: https://brew.sh"
fi
ok "Homebrew present"

PYTHON_BIN=""
for v in 3.13 3.12 3.11; do
  if [[ -x "/opt/homebrew/bin/python$v" ]]; then
    PYTHON_BIN="/opt/homebrew/bin/python$v"
    break
  fi
done
if [[ -z "$PYTHON_BIN" ]]; then
  warn "Python 3.11+ not found via Homebrew. Installing Python 3.12…"
  brew install python@3.12
  PYTHON_BIN="/opt/homebrew/bin/python3.12"
fi
ok "Python: $PYTHON_BIN"

if ! command -v pio >/dev/null 2>&1; then
  warn "PlatformIO not found. Firmware flashing will need it — install with 'brew install platformio' when you're ready."
else
  ok "PlatformIO present"
fi

# --- 2. Venv ---
step "2. Setting up Python venv"

if [[ -d "$DAEMON_DIR/.venv" ]]; then
  info "Existing .venv found — reusing"
else
  info "Creating venv with $PYTHON_BIN"
  "$PYTHON_BIN" -m venv "$DAEMON_DIR/.venv"
fi

# shellcheck source=/dev/null
source "$DAEMON_DIR/.venv/bin/activate"
pip install --upgrade pip --quiet
ok "Venv ready ($(python --version 2>&1))"

# --- 3. Install daemon package ---
step "3. Installing obol daemon"

(cd "$DAEMON_DIR" && pip install -e . --quiet)
ok "obol package installed (binary: $(which obold))"

# --- 4. Config bootstrap ---
step "4. Config file"

mkdir -p "$CONFIG_DIR"
if [[ -f "$CONFIG_FILE" ]]; then
  ok "Existing config at $CONFIG_FILE — not overwriting"
else
  cp "$DAEMON_DIR/config.toml.example" "$CONFIG_FILE"
  ok "Wrote default config to $CONFIG_FILE"
  info "Edit it later with: nano $CONFIG_FILE"
fi

# --- 5. Keychain admin key ---
step "5. Anthropic admin API key in Keychain"

if security find-generic-password -s "obol-admin-key" >/dev/null 2>&1; then
  ok "Keychain entry 'obol-admin-key' already exists"
else
  info "No Keychain entry found for 'obol-admin-key'."
  cat <<EOF

  To add your admin key now, run this command. It will prompt you twice;
  paste your sk-ant-admin-... key both times. No echo (like a sudo prompt).

    ${BOLD}security add-generic-password -a "\$USER" -s "obol-admin-key" -w${RESET}

  Generate the admin key first at:
    https://console.anthropic.com → Settings → Admin Keys → Create

  Then verify it works:
    ${BOLD}obold --once${RESET}

EOF
fi

# --- 6. launchd ---
step "6. launchd auto-start (optional)"

if [[ -f "$PLIST_DST" ]]; then
  ok "launchd plist already installed at $PLIST_DST"
  info "Restart: launchctl kickstart -k gui/\$UID/com.obol.daemon"
else
  info "launchd plist NOT installed (auto-start at login disabled)"
  cat <<EOF

  To install now:
    ${BOLD}sed "s#/Users/YOUR_USERNAME#\$HOME#g" $PLIST_SRC > $PLIST_DST${RESET}
    ${BOLD}launchctl load $PLIST_DST${RESET}
    ${BOLD}launchctl start com.obol.daemon${RESET}

  Note: the first time the daemon runs under launchd, macOS will prompt
  for Keychain access but the prompt is invisible. Workaround: run
  'obold --once' from Terminal first and click "Always Allow" when prompted.

EOF
fi

# --- Done ---
step "Done"
cat <<EOF

  ${OK} Daemon ready.

  ${BOLD}Next steps:${RESET}
    1. ${BOLD}security add-generic-password -a "\$USER" -s "obol-admin-key" -w${RESET}
       Paste your sk-ant-admin-... key at the prompts.

    2. ${BOLD}source $DAEMON_DIR/.venv/bin/activate${RESET}
       ${BOLD}obold --once${RESET}
       Smoke test — should print per-key spend, no BLE involved.

    3. ${BOLD}obold${RESET}
       Run the meter. Pair the device (forget any prior pairings in
       System Settings → Bluetooth first).

  Manual lives in: ${BOLD}docs/OPERATIONS.md${RESET}
  Protocol spec:   ${BOLD}docs/PROTOCOL.md${RESET}

EOF
