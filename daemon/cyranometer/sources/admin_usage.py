"""Admin API usage source.

Calls /v1/organizations/usage_report/messages directly. For v1 the device
only uses the burn rate derived from today's spend; richer hourly tokens
are fetched but not displayed (hook for v2 sparklines).
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional

import httpx

log = logging.getLogger(__name__)

ANTHROPIC_BASE = "https://api.anthropic.com"


class AdminUsageSource:
    def __init__(self, admin_api_key: str | None) -> None:
        self.key = admin_api_key

    async def fetch_burn_rate(self, spend_today_usd: float) -> float:
        """Compute today's $/hr burn from today's spend so far."""
        now = datetime.now(timezone.utc)
        hours_elapsed = max(0.25, now.hour + now.minute / 60.0)
        return round(spend_today_usd / hours_elapsed, 2)

    async def fetch_token_breakdown(self) -> Optional[dict]:
        """Hits usage_report/messages for the last 24h at 1h buckets.
        Returned for v2 use; not consumed by the device today."""
        if not self.key:
            return None

        url = f"{ANTHROPIC_BASE}/v1/organizations/usage_report/messages"
        now = datetime.now(timezone.utc)
        params = {
            "starting_at": (now.replace(hour=0, minute=0, second=0,
                                        microsecond=0)).isoformat().replace(
                "+00:00", "Z"),
            "ending_at": now.isoformat().replace("+00:00", "Z"),
            "bucket_width": "1h",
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
            log.warning("usage_report: %s", e)
            return None

        if r.status_code != 200:
            log.warning("usage_report status %d: %s",
                        r.status_code, r.text[:200])
            return None

        return r.json()
