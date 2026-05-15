"""Key directory — fetches API key id → name mapping from Anthropic.

Anthropic's Admin API exposes /v1/organizations/api_keys which returns
every key in the org with its `id`, `name`, and `status`. We pull this
into a {id: name} dict that the cost source uses to label keys
automatically — no manual config required for new keys.

Names you set in Console show up on the device. Rename in Console,
they propagate within an hour. Config overrides still win for cases
where you want shorter names on the small screen.
"""
from __future__ import annotations

import logging
from typing import Optional

import httpx

log = logging.getLogger(__name__)

ANTHROPIC_BASE = "https://api.anthropic.com"


class KeyDirectory:
    """Fetches and caches the api_key_id → human-name mapping from Console."""

    def __init__(self, admin_api_key: str | None) -> None:
        self.key = admin_api_key
        self._cache: dict[str, str] = {}

    @property
    def names(self) -> dict[str, str]:
        """Return the latest cached id → name map. Empty if never fetched."""
        return dict(self._cache)

    async def refresh(self) -> Optional[dict[str, str]]:
        """Fetch the current list, update the cache, return the new map.

        Returns None on failure; the cached map remains intact.
        """
        if not self.key:
            log.error("no admin key; cannot fetch key directory")
            return None

        url = f"{ANTHROPIC_BASE}/v1/organizations/api_keys"
        headers = {
            "x-api-key": self.key,
            "anthropic-version": "2023-06-01",
            "user-agent": "obol/1.0",
        }
        params = {"limit": 100, "status": "active"}

        try:
            async with httpx.AsyncClient(timeout=15) as c:
                r = await c.get(url, headers=headers, params=params)
        except httpx.HTTPError as e:
            log.warning("key_directory: %s", e)
            return None

        if r.status_code == 401:
            log.error("key_directory 401: admin key rejected")
            return None
        if r.status_code == 403:
            log.error("key_directory 403: lacks admin role on org")
            return None
        if r.status_code != 200:
            log.warning("key_directory status %d: %s",
                        r.status_code, r.text[:200])
            return None

        try:
            data = r.json()
        except ValueError:
            log.warning("key_directory: invalid JSON")
            return None

        new_map: dict[str, str] = {}
        for entry in data.get("data", []):
            kid = entry.get("id")
            name = entry.get("name")
            if kid and name:
                new_map[kid] = name

        added = set(new_map) - set(self._cache)
        renamed = {
            k for k in set(new_map) & set(self._cache)
            if new_map[k] != self._cache[k]
        }
        removed = set(self._cache) - set(new_map)

        if added:
            log.info("key_directory: %d new keys: %s",
                     len(added), ", ".join(sorted(added)))
        if renamed:
            log.info("key_directory: %d renamed keys", len(renamed))
        if removed:
            log.info("key_directory: %d keys removed/inactive", len(removed))

        self._cache = new_map
        return new_map
