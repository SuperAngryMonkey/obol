"""BLE client — finds cyranometer device, pushes per-key cost payloads."""
from __future__ import annotations

import asyncio
import logging
from typing import Optional

import cbor2
from bleak import BleakClient, BleakScanner
from bleak.backends.device import BLEDevice

from .sources.per_key_cost import CostSnapshot

log = logging.getLogger(__name__)

SVC_UUID    = "6379616e-6f6d-6574-6572-637972616e6f"
CHAR_USAGE  = "6379616e-6f6d-6574-6572-7573616765bb"
CHAR_CONFIG = "6379616e-6f6d-6574-6572-636f6e66bbbb"
CHAR_INFO   = "6379616e-6f6d-6574-6572-696e666fbbbb"

MAX_KEYS_ON_DEVICE = 8


class CyranoBleClient:
    def __init__(self, name_prefix: str) -> None:
        self.name_prefix = name_prefix
        self._client: Optional[BleakClient] = None
        self._device: Optional[BLEDevice] = None
        self._lock = asyncio.Lock()

    async def _discover(self, timeout: float = 10.0) -> Optional[BLEDevice]:
        log.info("scanning for %s*", self.name_prefix)
        try:
            dev = await BleakScanner.find_device_by_filter(
                lambda d, _: (d.name or "").startswith(self.name_prefix),
                timeout=timeout,
            )
        except Exception as e:
            log.warning("scan error: %s", e)
            return None
        if dev:
            log.info("found %s @ %s", dev.name, dev.address)
        return dev

    async def ensure_connected(self) -> bool:
        async with self._lock:
            if self._client and self._client.is_connected:
                return True
            backoff = 1.0
            while True:
                dev = await self._discover()
                if not dev:
                    await asyncio.sleep(backoff)
                    backoff = min(backoff * 2, 30.0)
                    continue
                try:
                    client = BleakClient(dev)
                    await client.connect()
                    self._client = client
                    self._device = dev
                    log.info("connected to %s", dev.name)
                    return True
                except Exception as e:
                    log.warning("connect failed: %s", e)
                    await asyncio.sleep(backoff)
                    backoff = min(backoff * 2, 30.0)

    async def push_usage(self, snap: CostSnapshot) -> bool:
        if not await self.ensure_connected():
            return False
        try:
            payload = self._encode_usage(snap)
            await self._client.write_gatt_char(CHAR_USAGE, payload,
                                               response=False)
            return True
        except Exception as e:
            log.warning("usage write failed: %s", e)
            try:
                await self._client.disconnect()
            except Exception:
                pass
            self._client = None
            return False

    async def push_config(self, cfg: dict) -> bool:
        if not await self.ensure_connected():
            return False
        try:
            payload = cbor2.dumps({"v": 2, **cfg})
            await self._client.write_gatt_char(CHAR_CONFIG, payload,
                                               response=True)
            return True
        except Exception as e:
            log.warning("config write failed: %s", e)
            return False

    def _encode_usage(self, snap: CostSnapshot) -> bytes:
        keys_payload = [
            k.to_device_dict() for k in snap.keys[:MAX_KEYS_ON_DEVICE]
        ]
        payload = {
            "v": 2,
            "ts": snap.ts,
            "api": {
                "mtd_total_usd": snap.mtd_total_usd,
                "today_total_usd": snap.today_total_usd,
                "burn_per_hour_usd": snap.burn_per_hour_usd,
                "budget_monthly_usd": snap.budget_monthly_usd,
                "budget_pct": snap.budget_pct,
                "projection_usd": snap.projection_usd,
                "over_budget": snap.over_budget,
                "billing_period_start": snap.billing_period_start,
                "billing_period_end": snap.billing_period_end,
                "keys": keys_payload,
            },
        }
        return cbor2.dumps(payload)
