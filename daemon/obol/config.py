"""Config loading. Reads ~/.obol/config.toml.

Resolves the admin API key from macOS Keychain via
`security find-generic-password`. Loads key-name overrides from config.
"""
from __future__ import annotations

import logging
import subprocess
import sys
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

try:
    import tomllib
except ImportError:
    import tomli as tomllib  # type: ignore

log = logging.getLogger(__name__)


@dataclass
class DeviceCfg:
    ble_name_prefix: str
    push_interval_sec: float


@dataclass
class ApiCfg:
    monthly_budget_usd: float
    poll_interval_sec: int
    admin_key_keychain_service: str
    key_names: dict[str, str] = field(default_factory=dict)


@dataclass
class RingCfg:
    default_brightness: int


@dataclass
class MaxSubCfg:
    enabled: bool
    poll_interval_sec: int


@dataclass
class Config:
    device: DeviceCfg
    api: ApiCfg
    ring: RingCfg
    max_subscription: MaxSubCfg
    log_level: str

    @cached_property
    def admin_api_key(self) -> str | None:
        if sys.platform != "darwin":
            log.error("Keychain lookup is macOS-only")
            return None
        try:
            r = subprocess.run(
                ["security", "find-generic-password",
                 "-s", self.api.admin_key_keychain_service, "-w"],
                capture_output=True, text=True, timeout=5,
            )
        except (FileNotFoundError, subprocess.TimeoutExpired) as e:
            log.error("Keychain lookup failed: %s", e)
            return None
        if r.returncode != 0:
            log.error("Keychain has no entry '%s'",
                      self.api.admin_key_keychain_service)
            return None
        key = r.stdout.strip()
        if not key:
            return None
        if not key.startswith("sk-ant-admin-"):
            log.warning("Keychain key doesn't look like an admin key "
                        "(should start with sk-ant-admin-)")
        return key


def load(path: Path | None = None) -> Config:
    if path is None:
        path = Path.home() / ".obol" / "config.toml"
    if not path.exists():
        print(f"config not found: {path}", file=sys.stderr)
        sys.exit(2)

    with open(path, "rb") as f:
        raw = tomllib.load(f)

    return Config(
        device=DeviceCfg(
            ble_name_prefix=raw["device"]["ble_name_prefix"],
            push_interval_sec=float(raw["device"]["push_interval_sec"]),
        ),
        api=ApiCfg(
            monthly_budget_usd=float(raw["api"]["monthly_budget_usd"]),
            poll_interval_sec=int(raw["api"]["poll_interval_sec"]),
            admin_key_keychain_service=raw["api"][
                "admin_key_keychain_service"],
            key_names=dict(raw.get("api", {}).get("key_names", {})),
        ),
        ring=RingCfg(
            default_brightness=int(raw["ring"]["default_brightness"]),
        ),
        max_subscription=MaxSubCfg(
            enabled=bool(raw.get("max_subscription", {}).get("enabled", True)),
            poll_interval_sec=int(raw.get("max_subscription", {}).get(
                "poll_interval_sec", 300)),
        ),
        log_level=raw.get("logging", {}).get("level", "INFO"),
    )
