"""Admin API cost source.

Calls Anthropic's /v1/organizations/cost_report endpoint directly with the
admin key sourced from macOS Keychain. Daily granularity only.

We compute:
  - spend_mtd_usd: sum of all daily buckets in the current calendar month
  - spend_today_usd: latest daily bucket
  - projection_usd: naive linear extrapolation (mtd / days_elapsed * days_in_month)
"""
from __future__ import annotations

import calendar
import logging
from datetime import datetime, timezone
from typing import Optional

import httpx

log = logging.getLogger(__name__)

ANTHROPIC_BASE = "https://api.anthropic.com"


class AdminCostSource:
    def __init__(
        self,
        admin_api_key: str | None,
        monthly_budget_usd: float,
    ) -> None:
        self.key = admin_api_key
        self.budget = monthly_budget_usd
        self._cache: dict = {}

    async def fetch(self) -> Optional[dict]:
        """Returns a dict ready to merge into ApiSnapshot, or None on failure."""
        if not self.key:
            log.error("no admin API key; cannot reach Anthropic Admin API")
            return None

        now = datetime.now(timezone.utc)
        month_start = now.replace(day=1, hour=0, minute=0, second=0,
                                  microsecond=0)

        url = f"{ANTHROPIC_BASE}/v1/organizations/cost_report"
        params = {
            "starting_at": month_start.isoformat().replace("+00:00", "Z"),
            "ending_at": now.isoformat().replace("+00:00", "Z"),
            "limit": 31,
        }
        headers = {
            "x-api-key": self.key,
            "anthropic-version": "2023-06-01",
            "user-agent": "cyranometer/0.1",
        }

        try:
            async with httpx.AsyncClient(timeout=15) as c:
                r = await c.get(url, params=params, headers=headers)
        except httpx.HTTPError as e:
            log.warning("cost_report: %s", e)
            return self._cache or None

        if r.status_code == 401:
            log.error("cost_report 401: admin key rejected. Verify it starts "
                      "with sk-ant-admin- and is for an organization account.")
            return None
        if r.status_code == 403:
            log.error("cost_report 403: key valid but lacks admin role on "
                      "this org, or account is individual (not org).")
            return None
        if r.status_code != 200:
            log.warning("cost_report status %d: %s",
                        r.status_code, r.text[:200])
            return self._cache or None

        try:
            data = r.json()
        except ValueError:
            log.warning("cost_report: invalid JSON")
            return self._cache or None

        total_mtd = 0.0
        today_total = 0.0
        today_date = now.date().isoformat()
        by_model: dict[str, float] = {}

        for bucket in data.get("data", []):
            bucket_start = bucket.get("starting_at", "")
            for entry in bucket.get("results", []):
                amount = float(entry.get("amount", 0.0))
                total_mtd += amount
                if bucket_start.startswith(today_date):
                    today_total += amount
                desc = entry.get("description") or entry.get("model") or "—"
                by_model[desc] = by_model.get(desc, 0.0) + amount

        if by_model:
            top = max(by_model.items(), key=lambda kv: kv[1])
            top_model, top_value = top
        else:
            top_model, top_value = "—", 0.0

        days_in_month = calendar.monthrange(now.year, now.month)[1]
        days_elapsed = max(1, now.day)
        projection = (total_mtd / days_elapsed) * days_in_month

        out = {
            "spend_mtd_usd": round(total_mtd, 2),
            "spend_today_usd": round(today_total, 2),
            "budget_monthly_usd": self.budget,
            "budget_pct": min(1.0, total_mtd / max(self.budget, 0.01)),
            "top_model": top_model,
            "top_model_usd": round(top_value, 2),
            "projection_usd": round(projection, 2),
            "over_budget": projection > self.budget,
            "billing_period_start": month_start.date().isoformat(),
            "billing_period_end": (
                month_start.replace(day=days_in_month)).date().isoformat(),
        }
        self._cache = out
        return out
