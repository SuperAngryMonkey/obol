"""BLE client — finds obol device, pushes per-key cost + Max-plan payloads."""
from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING, Optional

import cbor2
from bleak import BleakClient, BleakScanner
from bleak.backends.device import BLEDevice

from .sources.per_key_cost import CostSnapshot

if TYPE_CHECKING:
    from .sources.max_utilization import MaxSnapshot

log = logging.getLogger(__name__)

SVC_UUID    = "6f626f6c-0001-4001-8001-636861726f6e"
CHAR_USAGE  = "6f626f6c-0002-4001-8001-7573616765bb"
CHAR_CONFIG = "6f626f6c-0003-4001-8001-636f6e666967"
CHAR_INFO   = "6f626f6c-0004-4001-8001-696e666f0bbb"

MAX_KEYS_ON_DEVICE = 8


class ObolBleClient:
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
                    # Request larger MTU. On macOS this is mostly a hint —
                    # the peripheral's setMTU(517) is what actually matters.
                    # CoreBluetooth negotiates the max both sides support.
                    try:
                        # bleak ≥0.20 exposes mtu_size on the client
                        mtu = client.mtu_size
                        log.info("connected to %s, negotiated MTU=%s",
                                 dev.name, mtu)
                    except Exception:
                        log.info("connected to %s", dev.name)
                    return True
                except Exception as e:
                    log.warning("connect failed: %s", e)
                    await asyncio.sleep(backoff)
                    backoff = min(backoff * 2, 30.0)

    async def push_usage(self, cost: "CostSnapshot | None",
                          max_snap: "MaxSnapshot | None") -> bool:
        if not await self.ensure_connected():
            return False
        try:
            payload = self._encode_usage(cost, max_snap)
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
            payload = cbor2.dumps({"v": 3, **cfg})
            await self._client.write_gatt_char(CHAR_CONFIG, payload,
                                               response=True)
            return True
        except Exception as e:
            log.warning("config write failed: %s", e)
            return False

    def _encode_usage(self, cost: "CostSnapshot | None",
                       max_snap: "MaxSnapshot | None") -> bytes:
        # Schema v3: 'api' (cost) is now optional; 'max' is new and optional.
        # Firmware ignores blocks it doesn't recognize, so old fw + new
        # daemon still works (just ignores 'max').
        #
        # Payload size budget: under 512 bytes to fit in one ATT write with
        # MTU=517. We've trimmed redundant fields the device computes itself.
        import time
        payload = {"v": 3, "ts": int(time.time())}

        if cost is not None:
            # Device only needs: name, mtd, today. id_suffix is shown as
            # fallback when name is empty — but we already merge names
            # daemon-side, so id is rarely used. Drop it.
            keys_payload = [
                {
                    "name": k.name[:15] or f"...{k.id_suffix[-4:]}",
                    "mtd": round(k.mtd_cost_usd, 4),
                    "today": round(k.today_cost_usd, 4),
                }
                for k in cost.keys[:MAX_KEYS_ON_DEVICE]
            ]
            payload["api"] = {
                "mtd_total_usd": round(cost.mtd_total_usd, 4),
                "today_total_usd": round(cost.today_total_usd, 4),
                "burn_per_hour_usd": round(cost.burn_per_hour_usd, 4),
                "budget_monthly_usd": cost.budget_monthly_usd,
                "budget_pct": round(cost.budget_pct, 4),
                "projection_usd": round(cost.projection_usd, 2),
                "over_budget": cost.over_budget,
                # billing_period_* dropped — device can compute month/year
                # from ts if it needs them; status screen showed them but
                # they ate 22 bytes for marginal value.
                "keys": keys_payload,
            }
            payload["ts"] = cost.ts

        if max_snap is not None:
            payload["max"] = {
                "util_5h_pct": round(max_snap.util_5h_pct, 4),
                "util_7d_pct": round(max_snap.util_7d_pct, 4),
                "reset_5h_epoch": max_snap.reset_5h_epoch,
                "reset_7d_epoch": max_snap.reset_7d_epoch,
                "subscription_type": max_snap.subscription_type,
                "over_5h": max_snap.over_5h,
                "over_7d": max_snap.over_7d,
            }

        return cbor2.dumps(payload)
