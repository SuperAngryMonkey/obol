"""Per-API-key cost computation.

Pulls usage_report/messages grouped by (api_key_id, model), multiplies
tokens by rate-card pricing, aggregates into per-key MTD and per-key today.

Returns a CostSnapshot ready to push to the device.
"""
from __future__ import annotations

import calendar
import logging
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Optional

import httpx

from ..pricing import cost_for

if TYPE_CHECKING:
    from .key_directory import KeyDirectory

log = logging.getLogger(__name__)

ANTHROPIC_BASE = "https://api.anthropic.com"


@dataclass
class KeySpend:
    key_id: str                       # full apikey_01...
    id_suffix: str                    # last 6 chars for the device label
    name: str = ""                    # human-readable name from config, if any
    mtd_cost_usd: float = 0.0
    today_cost_usd: float = 0.0
    last_seen_day: str = ""           # ISO date

    def to_device_dict(self) -> dict:
        """Compact shape for the BLE payload (kept short for MTU)."""
        return {
            "name": self.name[:15],
            "id":   self.id_suffix[:11],
            "mtd":  round(self.mtd_cost_usd, 4),
            "today": round(self.today_cost_usd, 4),
        }


@dataclass
class CostSnapshot:
    ts: int
    keys: list[KeySpend]
    mtd_total_usd: float
    today_total_usd: float
    burn_per_hour_usd: float
    budget_monthly_usd: float
    budget_pct: float
    projection_usd: float
    over_budget: bool
    billing_period_start: str
    billing_period_end: str


class PerKeyCostSource:
    def __init__(
        self,
        admin_api_key: str | None,
        monthly_budget_usd: float,
        key_names_override: dict[str, str] | None = None,
        directory: "KeyDirectory | None" = None,
    ) -> None:
        self.key = admin_api_key
        self.budget = monthly_budget_usd
        # Name resolution order:
        #   1. config.toml override (key_names_override)
        #   2. Anthropic Console name (from KeyDirectory.refresh())
        #   3. empty string (UI will fall back to the id suffix)
        # config wins so you can shorten "long-console-name" to "X" on the
        # tiny screen if needed.
        self.key_names_override = key_names_override or {}
        self.directory = directory
        self._cache: Optional[CostSnapshot] = None

    def _name_for(self, kid: str) -> str:
        if kid in self.key_names_override:
            return self.key_names_override[kid]
        if self.directory:
            return self.directory.names.get(kid, "")
        return ""

    async def fetch(self) -> Optional[CostSnapshot]:
        if not self.key:
            log.error("no admin key; cannot fetch usage")
            return None

        now = datetime.now(timezone.utc)
        month_start = now.replace(day=1, hour=0, minute=0, second=0,
                                  microsecond=0)
        today_start = now.replace(hour=0, minute=0, second=0,
                                  microsecond=0)

        url = f"{ANTHROPIC_BASE}/v1/organizations/usage_report/messages"
        params = {
            "starting_at": month_start.isoformat().replace("+00:00", "Z"),
            "ending_at":   now.isoformat().replace("+00:00", "Z"),
            "bucket_width": "1d",
            "group_by[]":  ["api_key_id", "model"],
            "limit": 31,
        }
        headers = {
            "x-api-key": self.key,
            "anthropic-version": "2023-06-01",
            "user-agent": "obol/0.2",
        }

        try:
            async with httpx.AsyncClient(timeout=15) as c:
                r = await c.get(url, params=params, headers=headers)
        except httpx.HTTPError as e:
            log.warning("usage_report: %s", e)
            return self._cache

        if r.status_code == 401:
            log.error("usage_report 401: admin key rejected. "
                      "Re-run `obold setup` to replace the key.")
            return None
        if r.status_code == 403:
            log.error("usage_report 403: this account lacks admin role on the "
                      "org, OR your account is still 'Individual Org'. Fix: "
                      "go to console.anthropic.com → Organization settings → "
                      "click 'Collaborate with friends and teammates' to "
                      "convert. Free, takes 30 seconds.")
            return None
        if r.status_code != 200:
            log.warning("usage_report status %d: %s",
                        r.status_code, r.text[:200])
            return self._cache

        try:
            data = r.json()
        except ValueError:
            log.warning("usage_report: invalid JSON")
            return self._cache

        # Aggregate
        keys: dict[str, KeySpend] = {}
        mtd_total = 0.0
        today_total = 0.0
        today_iso = today_start.date().isoformat()

        for bucket in data.get("data", []):
            bucket_start = bucket.get("starting_at", "")
            bucket_is_today = bucket_start.startswith(today_iso)
            for entry in bucket.get("results", []):
                kid = entry.get("api_key_id") or "__null__"
                model = entry.get("model")
                in_tok = int(entry.get("uncached_input_tokens", 0) or 0)
                out_tok = int(entry.get("output_tokens", 0) or 0)
                cost = cost_for(model, in_tok, out_tok)
                mtd_total += cost
                if bucket_is_today:
                    today_total += cost
                if kid not in keys:
                    suffix = kid[-6:] if kid != "__null__" else "consol"
                    keys[kid] = KeySpend(
                        key_id=kid,
                        id_suffix=suffix,
                        name=self._name_for(kid),
                    )
                keys[kid].mtd_cost_usd += cost
                if bucket_is_today:
                    keys[kid].today_cost_usd += cost
                if bucket_start:
                    keys[kid].last_seen_day = bucket_start[:10]

        # Sort by MTD descending
        key_list = sorted(keys.values(), key=lambda k: -k.mtd_cost_usd)

        # Burn rate: today's spend / hours elapsed today
        hours_elapsed = max(0.25, now.hour + now.minute / 60.0)
        burn_per_hour = today_total / hours_elapsed

        # Projection: MTD / days elapsed * days in month
        days_in_month = calendar.monthrange(now.year, now.month)[1]
        days_elapsed = max(1, now.day)
        projection = (mtd_total / days_elapsed) * days_in_month

        snap = CostSnapshot(
            ts=int(now.timestamp()),
            keys=key_list,
            mtd_total_usd=round(mtd_total, 4),
            today_total_usd=round(today_total, 4),
            burn_per_hour_usd=round(burn_per_hour, 4),
            budget_monthly_usd=self.budget,
            budget_pct=min(1.0, mtd_total / max(self.budget, 0.01)),
            projection_usd=round(projection, 2),
            over_budget=projection > self.budget,
            billing_period_start=month_start.date().isoformat(),
            billing_period_end=month_start.replace(
                day=days_in_month).date().isoformat(),
        )
        self._cache = snap
        return snap
