"""cyranometerd v0.2 — main loop.

Two tasks:
  1. fetch_loop: polls usage_report every poll_interval_sec, updates store
  2. push_loop:  every push_interval_sec, sends snapshot to device

Plus --once mode for smoke testing.
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import signal
from dataclasses import asdict
from pathlib import Path
from typing import Optional

from .ble_client import CyranoBleClient
from .config import Config, load as load_config
from .sources.per_key_cost import CostSnapshot, PerKeyCostSource

log = logging.getLogger("cyranometer")


class SnapshotStore:
    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self.snap: Optional[CostSnapshot] = None

    async def set(self, s: Optional[CostSnapshot]) -> None:
        async with self._lock:
            self.snap = s

    async def get(self) -> Optional[CostSnapshot]:
        async with self._lock:
            return self.snap


async def fetch_loop(cfg: Config, store: SnapshotStore) -> None:
    admin_key = cfg.admin_api_key
    if not admin_key:
        log.error("no admin key; fetch loop exiting")
        return
    src = PerKeyCostSource(admin_key, cfg.api.monthly_budget_usd,
                            cfg.api.key_names)
    while True:
        try:
            snap = await src.fetch()
            await store.set(snap)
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
                    ble: CyranoBleClient) -> None:
    await ble.push_config({
        "ring_brightness": cfg.ring.default_brightness,
    })
    while True:
        snap = await store.get()
        if snap is None:
            await asyncio.sleep(2)
            continue
        ok = await ble.push_usage(snap)
        if not ok:
            await asyncio.sleep(2)
            continue
        await asyncio.sleep(cfg.device.push_interval_sec)


async def run_once(cfg: Config) -> None:
    admin_key = cfg.admin_api_key
    if not admin_key:
        print("no admin key in Keychain")
        return
    src = PerKeyCostSource(admin_key, cfg.api.monthly_budget_usd,
                            cfg.api.key_names)
    snap = await src.fetch()
    if not snap:
        print("no data returned")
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
        print(f"  {label:<16}  MTD ${k.mtd_cost_usd:>7.4f}  "
              f"today ${k.today_cost_usd:>7.4f}  id={k.key_id}")


async def main_async(cfg: Config) -> None:
    store = SnapshotStore()
    ble = CyranoBleClient(cfg.device.ble_name_prefix)
    tasks = [
        asyncio.create_task(fetch_loop(cfg, store), name="fetch"),
        asyncio.create_task(push_loop(cfg, store, ble), name="push"),
    ]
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
    p = argparse.ArgumentParser(prog="cyranometerd")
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
