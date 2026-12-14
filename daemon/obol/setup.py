"""obold setup — interactive guided onboarding.

Walks a new user through every step they'd otherwise do by hand:
  1. Create config.toml from the example if missing
  2. Drop the Anthropic admin API key into macOS Keychain
  3. Verify it actually works (and decode common errors)
  4. Confirm Claude Code is logged in (optional, for the Max screen)
  5. Offer to install the launchd plist for auto-start

Run with:
    obold setup

Idempotent — safe to re-run; existing settings are kept unless you ask
otherwise.
"""
from __future__ import annotations

import asyncio
import getpass
import os
import shutil
import subprocess
import sys
from pathlib import Path

import httpx

from .config import Config, load as load_config


# ANSI helpers; degrade to no-op when stdout isn't a tty
def _supports_color() -> bool:
    return sys.stdout.isatty() and os.environ.get("NO_COLOR") is None


_C = _supports_color()
BOLD = "\033[1m" if _C else ""
DIM = "\033[2m" if _C else ""
GREEN = "\033[32m" if _C else ""
YELLOW = "\033[33m" if _C else ""
RED = "\033[31m" if _C else ""
RESET = "\033[0m" if _C else ""


def step(n: int, total: int, title: str) -> None:
    print(f"\n{BOLD}[{n}/{total}] {title}{RESET}")


def ok(msg: str) -> None:
    print(f"  {GREEN}✓{RESET} {msg}")


def warn(msg: str) -> None:
    print(f"  {YELLOW}!{RESET} {msg}")


def info(msg: str) -> None:
    print(f"  {DIM}→{RESET} {msg}")


def fail(msg: str) -> None:
    print(f"  {RED}✗{RESET} {msg}")


def ask(prompt: str, default: str = "y") -> bool:
    """Yes/no prompt. Default capitalized."""
    yn = "Y/n" if default == "y" else "y/N"
    while True:
        try:
            ans = input(f"  {prompt} [{yn}]: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print()
            return False
        if not ans:
            return default == "y"
        if ans in ("y", "yes"):
            return True
        if ans in ("n", "no"):
            return False


# === Steps ===

def step_platform() -> bool:
    """Reject non-macOS up front."""
    if sys.platform != "darwin":
        fail(f"setup needs macOS (sys.platform={sys.platform}). The daemon "
             f"itself can run on Linux but Keychain is macOS-only.")
        return False
    ok("macOS detected")
    return True


def step_config(daemon_dir: Path) -> bool:
    """Create ~/.obol/config.toml from the example if missing."""
    config_dir = Path.home() / ".obol"
    config_file = config_dir / "config.toml"
    example = daemon_dir / "config.toml.example"

    if config_file.exists():
        ok(f"config exists at {config_file}")
        return True
    if not example.exists():
        fail(f"can't find config.toml.example at {example}")
        return False
    config_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy(example, config_file)
    ok(f"wrote {config_file} from example")
    info("Edit later with: nano ~/.obol/config.toml")
    return True


def step_admin_key() -> bool:
    """Make sure the Anthropic admin key is in Keychain and works."""
    service = "obol-admin-key"
    # Check existing
    existing = subprocess.run(
        ["security", "find-generic-password", "-s", service],
        capture_output=True,
    )
    if existing.returncode == 0:
        ok(f"Keychain entry '{service}' already exists")
        if not ask("Replace with a new key?", default="n"):
            return _verify_admin_key()
        # Delete and re-add below
        subprocess.run(
            ["security", "delete-generic-password", "-s", service],
            capture_output=True,
        )
        warn("removed existing Keychain entry")

    print()
    info("You'll need an Anthropic Admin Key.")
    info("Generate one at:")
    print(f"    {BOLD}https://console.anthropic.com/settings/admin-keys{RESET}")
    print()
    info("It starts with 'sk-ant-admin-' and is shown ONCE — copy it now.")
    print()
    if ask("Open that URL in your browser?", default="y"):
        subprocess.run(
            ["open", "https://console.anthropic.com/settings/admin-keys"],
            capture_output=True,
        )
    print()
    info("If you don't see 'Admin Keys' in the menu, your account is set up")
    info("as an 'Individual Org'. Click the 'Collaborate with friends and")
    info("teammates' banner in Organization settings to convert. Free, takes")
    info("about 30 seconds, you can stay a single-member org afterward.")
    print()

    try:
        key = getpass.getpass("  Paste your admin key (no echo): ").strip()
    except (EOFError, KeyboardInterrupt):
        print()
        fail("cancelled")
        return False

    if not key:
        fail("empty key — aborting")
        return False
    if not key.startswith("sk-ant-"):
        warn("key doesn't start with 'sk-ant-' — saving anyway, but verify.")

    # Store in Keychain
    r = subprocess.run(
        ["security", "add-generic-password",
         "-a", os.environ.get("USER", "user"),
         "-s", service, "-w", key, "-U"],
        capture_output=True, text=True,
    )
    if r.returncode != 0:
        fail(f"Keychain write failed: {r.stderr.strip()}")
        return False
    ok(f"stored admin key in Keychain (service '{service}')")
    return _verify_admin_key()


def _verify_admin_key() -> bool:
    """Make a real Admin API call to confirm the key actually works."""
    info("verifying the key against Anthropic Admin API...")
    r = subprocess.run(
        ["security", "find-generic-password", "-s", "obol-admin-key", "-w"],
        capture_output=True, text=True,
    )
    if r.returncode != 0:
        fail("can't read key back from Keychain")
        return False
    key = r.stdout.strip()

    try:
        resp = httpx.get(
            "https://api.anthropic.com/v1/organizations/api_keys",
            headers={
                "x-api-key": key,
                "anthropic-version": "2023-06-01",
                "user-agent": "obold-setup",
            },
            params={"limit": 1},
            timeout=10,
        )
    except httpx.HTTPError as e:
        fail(f"network error verifying key: {e}")
        return False

    if resp.status_code == 200:
        try:
            count = len(resp.json().get("data", []))
            ok(f"key works — {count}+ keys visible in your org")
        except Exception:
            ok("key works (got 200 from Admin API)")
        return True

    if resp.status_code == 401:
        fail("Anthropic rejected the key (401 Unauthorized)")
        info("Likely the key is wrong or revoked. Re-run setup to retry.")
        return False
    if resp.status_code == 403:
        fail("403 Forbidden — your account lacks admin role OR is still")
        fail("an 'Individual Org'.")
        info("Fix: go to https://console.anthropic.com/settings/organization")
        info("and click 'Collaborate with friends and teammates' to convert.")
        info("Free, single-member orgs are fine, takes ~30 seconds.")
        return False
    fail(f"unexpected status {resp.status_code}: {resp.text[:200]}")
    return False


def step_claude_code() -> bool:
    """Check Claude Code is installed and logged in (for the Max screen)."""
    claude_bin = shutil.which("claude")
    if not claude_bin:
        warn("Claude Code CLI not found in $PATH")
        info("Without it, obol's Max-plan screen stays empty.")
        info("Install: see https://docs.claude.com/en/docs/claude-code")
        info("Skipping — you can install Claude Code later and re-run setup.")
        return True

    r = subprocess.run(
        [claude_bin, "auth", "status"],
        capture_output=True, text=True, timeout=10,
    )
    if r.returncode != 0 or "loggedIn" not in r.stdout:
        warn(f"Claude Code at {claude_bin} isn't logged in")
        info("To enable the Max screen:")
        info(f"  {claude_bin} auth login")
        info("Skipping — the rest of obol works without it.")
        return True

    import json
    try:
        status = json.loads(r.stdout)
    except ValueError:
        warn("Claude Code returned non-JSON status")
        return True

    sub_type = status.get("subscriptionType", "unknown")
    email = status.get("email", "?")
    ok(f"Claude Code logged in as {email} ({sub_type})")

    # Verify the Keychain entry exists too
    r2 = subprocess.run(
        ["security", "find-generic-password", "-s", "Claude Code-credentials"],
        capture_output=True,
    )
    if r2.returncode != 0:
        warn("Keychain 'Claude Code-credentials' not found — odd, but ok")
        return True
    ok("Claude Code OAuth token visible to obol")
    return True


def step_launchd(daemon_dir: Path) -> bool:
    """Offer to install the launchd plist for auto-start."""
    plist_src = daemon_dir / "launchd" / "com.obol.daemon.plist"
    plist_dst = Path.home() / "Library" / "LaunchAgents" / \
        "com.obol.daemon.plist"

    if plist_dst.exists():
        ok(f"launchd plist already installed at {plist_dst}")
        return True

    if not plist_src.exists():
        warn(f"plist template not found at {plist_src}")
        return True

    print()
    info("Auto-start at login installs a launchd plist. The daemon runs in")
    info("the background; logs go to ~/Library/Logs/obol-daemon.log.")
    print()
    if not ask("Install launchd plist for auto-start?", default="n"):
        info("Skipped. You can install later with:")
        info(f"  sed \"s#/Users/YOUR_USERNAME#$HOME#g\" {plist_src} > {plist_dst}")
        info(f"  launchctl load {plist_dst}")
        return True

    plist_dst.parent.mkdir(parents=True, exist_ok=True)
    # The repo copy is a template: fill in this user's home directory.
    plist_dst.write_text(plist_src.read_text().replace("/Users/YOUR_USERNAME", str(Path.home())))
    r1 = subprocess.run(["launchctl", "load", str(plist_dst)],
                         capture_output=True, text=True)
    if r1.returncode != 0:
        warn(f"launchctl load: {r1.stderr.strip()}")
        return True
    ok(f"installed and loaded {plist_dst}")
    info("Note: the first time the daemon runs under launchd, macOS may")
    info("prompt for Keychain access. If you don't see the prompt and the")
    info("daemon fails, run 'obold --once' once from this terminal first,")
    info("click 'Always Allow', then restart launchd:")
    info("  launchctl kickstart -k gui/$UID/com.obol.daemon")
    return True


def step_summary() -> None:
    print()
    print(f"{BOLD}{GREEN}Setup complete.{RESET}")
    print()
    print(f"  Smoke test:    {BOLD}obold --once{RESET}")
    print(f"  Run forever:   {BOLD}obold{RESET}")
    print(f"  Manual:        docs/OPERATIONS.md")
    print(f"  Protocol spec: docs/PROTOCOL.md")
    print()


def run_setup() -> int:
    # Find the daemon directory (where pyproject.toml lives)
    here = Path(__file__).resolve().parent.parent
    daemon_dir = here

    print()
    print(f"{BOLD}obol setup{RESET}")
    print(f"{DIM}per-API-key Anthropic spend meter for M5 Core2 for AWS{RESET}")

    steps = [
        ("platform check",         step_platform,                  []),
        ("config file",            step_config,                    [daemon_dir]),
        ("Anthropic admin key",    step_admin_key,                 []),
        ("Claude Code (Max plan)", step_claude_code,               []),
        ("launchd auto-start",     step_launchd,                   [daemon_dir]),
    ]
    total = len(steps)
    for i, (title, fn, args) in enumerate(steps, 1):
        step(i, total, title)
        try:
            if not fn(*args):
                print()
                fail(f"step '{title}' failed; aborting.")
                return 1
        except KeyboardInterrupt:
            print()
            fail("cancelled by user")
            return 1
    step_summary()
    return 0


def main() -> int:
    return run_setup()


if __name__ == "__main__":
    sys.exit(main())
