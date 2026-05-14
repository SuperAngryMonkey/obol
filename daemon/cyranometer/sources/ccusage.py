"""ccusage source — shells out to the `ccusage` CLI for subscription usage.

ccusage outputs structured JSON with per-block (5h window) token counts and
notional cost. We parse the latest block.

If ccusage's output schema changes upstream, this is the file to update.
"""
from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Optional

from . import SubSnapshot

log = logging.getLogger(__name__)


class CcusageSource:
    def __init__(self, bin_path: str, window_hours: int) -> None:
        self.bin = bin_path
        self.window_hours = window_hours
        self._last: Optional[SubSnapshot] = None

    async def fetch(self) -> Optional[SubSnapshot]:
        try:
            proc = await asyncio.create_subprocess_exec(
                self.bin, "blocks", "--json", "--active",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=10)
        except FileNotFoundError:
            log.error("ccusage binary not found: %s", self.bin)
            return None
        except asyncio.TimeoutError:
            log.warning("ccusage timed out")
            return None

        if proc.returncode != 0:
            log.warning("ccusage exited %d: %s", proc.returncode,
                        stderr.decode(errors="replace")[:200])
            return None

        try:
            data = json.loads(stdout.decode())
        except json.JSONDecodeError as e:
            log.warning("ccusage JSON decode: %s", e)
            return None

        snap = self._snapshot_from_ccusage(data)
        if snap:
            self._last = snap
        return snap or self._last

    def _snapshot_from_ccusage(self, data: dict) -> Optional[SubSnapshot]:
        """Map ccusage JSON to our SubSnapshot.

        ccusage's "blocks" output gives an array of 5h windows. The active
        block is what we want; ccusage --active filters to it.
        """
        blocks = data.get("blocks") or []
        if not blocks:
            return None
        b = blocks[0]

        tokens_used = int(b.get("totalTokens", 0))
        tokens_budget = int(b.get("tokenLimit", tokens_used)) or 1
        window_pct = min(1.0, tokens_used / tokens_budget)

        # ccusage gives ISO timestamps for block start/end
        resets_at_str = b.get("endTime") or b.get("resetsAt")
        try:
            resets_at = int(datetime.fromisoformat(
                resets_at_str.replace("Z", "+00:00")).timestamp())
        except (TypeError, ValueError):
            resets_at = int(datetime.now(timezone.utc).timestamp()) + self.window_hours * 3600

        # Burn rate from ccusage's per-minute data, if available
        per_min = b.get("burnRate", {}).get("tokensPerMinute", 0)

        # Top model
        models = b.get("models", {}) if isinstance(b.get("models"), dict) else {}
        if models:
            top = max(models.items(), key=lambda kv: kv[1].get("totalTokens", 0))
            top_model = top[0]
            top_pct = top[1].get("totalTokens", 0) / max(tokens_used, 1)
        else:
            top_model = "—"
            top_pct = 0.0

        # Sparkline — ccusage doesn't expose per-minute history in --active.
        # We could re-invoke without --active and bucket, but that's heavier;
        # leave empty for v1 and fill on the device with a rolling buffer.
        sparkline: list[int] = []

        # Notional value: ccusage computes cost
        value_usd = float(b.get("costUSD", 0.0))

        return SubSnapshot(
            tokens_used=tokens_used,
            tokens_budget=tokens_budget,
            window_pct=window_pct,
            window_resets_at=resets_at,
            burn_tok_per_min=int(per_min),
            value_usd=value_usd,
            top_model=top_model,
            top_model_pct=top_pct,
            sparkline=sparkline,
        )
