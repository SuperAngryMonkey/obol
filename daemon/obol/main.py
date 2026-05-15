"""obold v1.0 — main loop.

Three tasks:
  1. fetch_loop:     polls usage_report every poll_interval_sec, updates store
  2. directory_loop: refreshes Anthropic api_keys directory every hour
  3. push_loop:      every push_interval_sec, sends snapshot to device

Plus --once mode for smoke testing.
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import sys
import signal
from dataclasses import asdict
from pathlib import Path
from typing import Optional

from .ble_client import ObolBleClient
from .config import Config, load as load_config
from .sources.key_directory import KeyDirectory
from .sources.max_utilization import MaxSnapshot, MaxUtilizationSource
from .sources.per_key_cost import CostSnapshot, PerKeyCostSource

log = logging.getLogger("obol")


class SnapshotStore:
    """Holds the latest cost snapshot AND the latest Max-plan snapshot.

    Two independent metrics on independent refresh cadences. Either may
    be None if its source hasn't reported yet. The push_loop reads both
    and bundles them into one BLE payload.
    """
    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self.cost: Optional[CostSnapshot] = None
        self.max: Optional[MaxSnapshot] = None

    async def set_cost(self, s: Optional[CostSnapshot]) -> None:
        async with self._lock:
            self.cost = s

    async def set_max(self, s: Optional[MaxSnapshot]) -> None:
        async with self._lock:
            self.max = s

    async def get(self) -> tuple[Optional[CostSnapshot], Optional[MaxSnapshot]]:
        async with self._lock:
            return self.cost, self.max


async def max_loop(cfg: Config, store: SnapshotStore,
                   src: MaxUtilizationSource) -> None:
    """Poll Anthropic for Max-plan utilization every 5 minutes."""
    while True:
        try:
            snap = await src.fetch()
            await store.set_max(snap)
            if snap:
                log.info("max: 5h %.0f%%  7d %.0f%%  reset in %ds",
                         snap.util_5h_pct * 100,
                         snap.util_7d_pct * 100,
                         snap.seconds_to_5h_reset())
        except Exception as e:
            log.exception("max_loop error: %s", e)
        await asyncio.sleep(cfg.max_subscription.poll_interval_sec)


async def directory_loop(cfg: Config, directory: KeyDirectory) -> None:
    """Refresh Anthropic Console key names every hour."""
    while True:
        try:
            names = await directory.refresh()
            if names is not None:
                log.info("key directory: %d keys known", len(names))
        except Exception as e:
            log.exception("directory_loop error: %s", e)
        await asyncio.sleep(3600)


async def fetch_loop(cfg: Config, store: SnapshotStore,
                     directory: KeyDirectory) -> None:
    admin_key = cfg.admin_api_key
    if not admin_key:
        log.error("no admin key; fetch loop exiting")
        return
    src = PerKeyCostSource(admin_key, cfg.api.monthly_budget_usd,
                            cfg.api.key_names, directory=directory)
    while True:
        try:
            snap = await src.fetch()
            await store.set_cost(snap)
            if snap:
                log.info("MTD $%.4f, today $%.4f, %d keys, %.0f%% budget",
                         snap.mtd_total_usd, snap.today_total_usd,
                         len(snap.keys), snap.budget_pct * 100)
                for k in snap.keys[:6]:
                    log.debug("  %-12s %s  mtd=$%.4f  today=$%.4f",
                              k.name or k.id_suffix, k.key_id[-10:],
                              k.mtd_cost_usd, k.today_cost_usd)
        except Exception as e:
            log.exception("fetch_loop error: %s", e)
        await asyncio.sleep(cfg.api.poll_interval_sec)


async def push_loop(cfg: Config, store: SnapshotStore,
                    ble: ObolBleClient) -> None:
    await ble.push_config({
        "ring_brightness": cfg.ring.default_brightness,
    })
    while True:
        cost, max_snap = await store.get()
        if cost is None and max_snap is None:
            await asyncio.sleep(2)
            continue
        ok = await ble.push_usage(cost, max_snap)
        if not ok:
            await asyncio.sleep(2)
            continue
        await asyncio.sleep(cfg.device.push_interval_sec)


async def run_once(cfg: Config) -> None:
    admin_key = cfg.admin_api_key
    if not admin_key:
        print("no admin key in Keychain")
        return

    # Pull the Console-name directory first, so the printed table uses
    # human names where available
    directory = KeyDirectory(admin_key)
    names = await directory.refresh()
    if names is not None:
        print(f"Console directory: {len(names)} key(s) named")

    src = PerKeyCostSource(admin_key, cfg.api.monthly_budget_usd,
                            cfg.api.key_names, directory=directory)
    snap = await src.fetch()
    if not snap:
        print("no usage data returned")
        return
    print(f"\nMonth-to-date: ${snap.mtd_total_usd:.4f}")
    print(f"Today:         ${snap.today_total_usd:.4f}")
    print(f"Burn/hour:     ${snap.burn_per_hour_usd:.4f}")
    print(f"Budget:        ${snap.budget_monthly_usd:.2f}  "
          f"({snap.budget_pct * 100:.1f}%)")
    print(f"Projection:    ${snap.projection_usd:.2f}"
          f"{'  OVER' if snap.over_budget else ''}")
    print(f"\nPer key:")
    for k in snap.keys:
        label = k.name or f"...{k.id_suffix}"
        # Show whether name came from override or Console
        source = ""
        if k.key_id in cfg.api.key_names:
            source = " [override]"
        elif k.key_id in (names or {}):
            source = " [console]"
        print(f"  {label:<16}  MTD ${k.mtd_cost_usd:>7.4f}  "
              f"today ${k.today_cost_usd:>7.4f}  id={k.key_id}{source}")

    if cfg.max_subscription.enabled:
        print()
        print("Max subscription (via Claude Code OAuth):")
        max_src = MaxUtilizationSource()
        max_snap = await max_src.fetch()
        if max_snap is None:
            print("  no data (Claude Code may not be authenticated)")
        else:
            print(f"  5-hour window:  {max_snap.util_5h_pct * 100:>5.1f}%")
            print(f"  7-day  window:  {max_snap.util_7d_pct * 100:>5.1f}%")
            secs = max_snap.seconds_to_5h_reset()
            if secs:
                hrs, rem = divmod(secs, 3600)
                mins = rem // 60
                print(f"  5h resets in:   {hrs}h {mins}m")


async def main_async(cfg: Config) -> None:
    store = SnapshotStore()
    ble = ObolBleClient(cfg.device.ble_name_prefix)
    directory = KeyDirectory(cfg.admin_api_key)
    # Prime the directory cache before fetch_loop runs so the first
    # cost snapshot already has names attached
    await directory.refresh()
    tasks = [
        asyncio.create_task(directory_loop(cfg, directory), name="directory"),
        asyncio.create_task(fetch_loop(cfg, store, directory), name="fetch"),
        asyncio.create_task(push_loop(cfg, store, ble), name="push"),
    ]
    if cfg.max_subscription.enabled:
        max_src = MaxUtilizationSource()
        tasks.append(
            asyncio.create_task(max_loop(cfg, store, max_src), name="max"))
        log.info("max subscription tracking enabled (%ds poll)",
                 cfg.max_subscription.poll_interval_sec)
    stop = asyncio.Event()

    def _signal(*_):
        log.info("shutdown requested")
        stop.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, _signal)

    await stop.wait()
    for t in tasks:
        t.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)


def run() -> None:
    # Special: 'obold setup' runs the interactive setup wizard and exits
    # before any config parsing — the wizard creates the config if missing.
    if len(sys.argv) >= 2 and sys.argv[1] == "setup":
        from .setup import run_setup
        sys.exit(run_setup())

    p = argparse.ArgumentParser(prog="obold")
    p.add_argument("--config", type=str, default=None)
    p.add_argument("--once", action="store_true",
                   help="Fetch and print, no BLE push")
    args = p.parse_args()

    cfg = load_config(Path(args.config)) if args.config else load_config()
    logging.basicConfig(
        level=getattr(logging, cfg.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s | %(message)s",
    )

    if args.once:
        asyncio.run(run_once(cfg))
        return

    try:
        asyncio.run(main_async(cfg))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    run()
