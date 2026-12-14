"""Max subscription utilization tracker.

Reads the Claude Code OAuth token from macOS Keychain (the same token the
`claude` CLI writes when you `claude auth login`), pokes Anthropic with a
1-Haiku-token request, and reads back the rate-limit headers that
Anthropic returns:

    anthropic-ratelimit-unified-5h-utilization
    anthropic-ratelimit-unified-7d-utilization (when applicable)
    anthropic-ratelimit-unified-reset

The headers reflect your real Max plan utilization — the same 5-hour
rolling window that Claude.ai (web), Claude Desktop, and Claude Code all
share. That means this screen shows you whether you're about to hit the
Max cap regardless of which client did the work.

Cost: ~$0.0001 per ping = $0.40/month at 5-min polling. Trivial.

On 401 (expired access token), uses the refresh token to mint a fresh
pair and writes them back to Keychain. Same shape Claude Code itself
uses, so the CLI keeps working alongside the daemon.
"""
from __future__ import annotations

import asyncio
import getpass
import json
import logging
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

import httpx

log = logging.getLogger(__name__)

KEYCHAIN_SERVICE = "Claude Code-credentials"
ANTHROPIC_BASE = "https://api.anthropic.com"
# Tiniest possible call — one token of Haiku output. Costs fractions of a cent.
PING_BODY = {
    "model": "claude-haiku-4-5",
    "max_tokens": 1,
    "messages": [{"role": "user", "content": "."}],
}
# Headers Anthropic returns; we parse anything matching these prefixes.
HDR_5H_UTIL = "anthropic-ratelimit-unified-5h-utilization"
HDR_7D_UTIL = "anthropic-ratelimit-unified-7d-utilization"
HDR_5H_RESET = "anthropic-ratelimit-unified-5h-reset"
HDR_7D_RESET = "anthropic-ratelimit-unified-7d-reset"


@dataclass
class MaxSnapshot:
    """One reading of Max-plan utilization."""
    ts: int                       # unix seconds
    util_5h_pct: float            # 0.0..1.0
    util_7d_pct: float            # 0.0..1.0 (0 if not exposed)
    reset_5h_epoch: int           # unix seconds, 0 if unknown
    reset_7d_epoch: int           # unix seconds, 0 if unknown
    subscription_type: str        # "max", "pro", etc.
    over_5h: bool
    over_7d: bool

    def seconds_to_5h_reset(self) -> int:
        if not self.reset_5h_epoch:
            return 0
        return max(0, self.reset_5h_epoch - int(datetime.now(
            timezone.utc).timestamp()))


class TokenStore:
    """Reads/writes the Claude Code OAuth token JSON in Keychain."""

    def __init__(self, service: str = KEYCHAIN_SERVICE) -> None:
        self.service = service

    def read(self) -> Optional[dict]:
        if sys.platform != "darwin":
            log.error("Keychain only on macOS")
            return None
        try:
            r = subprocess.run(
                ["security", "find-generic-password",
                 "-s", self.service, "-w"],
                capture_output=True, text=True, timeout=5,
            )
        except (FileNotFoundError, subprocess.TimeoutExpired) as e:
            log.error("Keychain lookup failed: %s", e)
            return None
        if r.returncode != 0:
            log.error("Keychain has no entry '%s'", self.service)
            return None
        try:
            return json.loads(r.stdout.strip())
        except json.JSONDecodeError as e:
            log.error("Keychain blob is not JSON: %s", e)
            return None

    def write(self, blob: dict) -> bool:
        if sys.platform != "darwin":
            return False
        # security requires us to delete & re-add for an update
        subprocess.run(
            ["security", "delete-generic-password",
             "-s", self.service],
            capture_output=True, timeout=5,
        )
        r = subprocess.run(
            ["security", "add-generic-password",
             "-s", self.service,
             "-a", getpass.getuser(),   # keychain account = current macOS user
             "-w", json.dumps(blob, separators=(",", ":")),
             "-U"],
            capture_output=True, text=True, timeout=5,
        )
        if r.returncode != 0:
            log.error("Keychain write failed: %s", r.stderr.strip())
            return False
        return True


class MaxUtilizationSource:
    """Polls Anthropic for Max subscription rate-limit utilization."""

    def __init__(self) -> None:
        self.tokens = TokenStore()
        self._cached: Optional[MaxSnapshot] = None
        # We never store the access token in self.*; we always pull
        # from Keychain at fetch time so rotation by the CLI Just Works.

    @property
    def cached(self) -> Optional[MaxSnapshot]:
        return self._cached

    async def fetch(self) -> Optional[MaxSnapshot]:
        blob = self.tokens.read()
        if not blob:
            log.warning("max: no Claude Code credentials in Keychain")
            return self._cached
        oauth = blob.get("claudeAiOauth") or {}
        access = oauth.get("accessToken")
        if not access:
            log.warning("max: Keychain blob missing accessToken")
            return self._cached

        snap = await self._ping(access)
        if snap is None:
            # 401? Try refresh.
            new_access = await self._refresh_if_possible(blob)
            if new_access:
                snap = await self._ping(new_access)
        if snap is not None:
            self._cached = snap
        return snap

    async def _ping(self, access_token: str) -> Optional[MaxSnapshot]:
        url = f"{ANTHROPIC_BASE}/v1/messages"
        headers = {
            "Authorization": f"Bearer {access_token}",
            "anthropic-version": "2023-06-01",
            "anthropic-beta": "oauth-2025-04-20",
            "content-type": "application/json",
            "user-agent": "obol/1.1",
        }
        try:
            async with httpx.AsyncClient(timeout=15) as c:
                r = await c.post(url, headers=headers, json=PING_BODY)
        except httpx.HTTPError as e:
            log.warning("max ping: %s", e)
            return None

        if r.status_code == 401:
            log.info("max: access token expired (401), will refresh")
            return None
        if r.status_code in (403, 429):
            # 429 here is interesting — means we're rate-limited even
            # for the ping. The headers are still useful.
            log.warning("max ping: status %d", r.status_code)
            # fall through; still try to read headers
        if r.status_code >= 500:
            log.warning("max ping: anthropic %d", r.status_code)
            return None

        return self._parse_headers(r.headers)

    def _parse_headers(self, headers) -> Optional[MaxSnapshot]:
        def get_float(key: str) -> float:
            v = headers.get(key)
            if v is None:
                return 0.0
            try:
                return float(v) / 100.0 if float(v) > 1.001 else float(v)
            except ValueError:
                return 0.0

        def get_epoch(key: str) -> int:
            v = headers.get(key)
            if v is None:
                return 0
            # Anthropic returns reset as either ISO8601 or unix epoch
            try:
                return int(v)
            except ValueError:
                try:
                    return int(datetime.fromisoformat(
                        v.replace("Z", "+00:00")).timestamp())
                except ValueError:
                    return 0

        u5 = get_float(HDR_5H_UTIL)
        u7 = get_float(HDR_7D_UTIL)
        r5 = get_epoch(HDR_5H_RESET)
        r7 = get_epoch(HDR_7D_RESET)

        # If we got nothing useful, the call wasn't actually a Max-plan
        # call (perhaps the token is an API key rather than OAuth).
        if u5 == 0.0 and u7 == 0.0 and r5 == 0 and r7 == 0:
            log.warning("max: no rate-limit headers in response; "
                        "token may not be subscription OAuth")
            return None

        # Subscription type isn't in headers; we just label it max for now.
        # claude auth status confirmed it.
        return MaxSnapshot(
            ts=int(datetime.now(timezone.utc).timestamp()),
            util_5h_pct=min(1.0, u5),
            util_7d_pct=min(1.0, u7),
            reset_5h_epoch=r5,
            reset_7d_epoch=r7,
            subscription_type="max",
            over_5h=u5 >= 1.0,
            over_7d=u7 >= 1.0,
        )

    async def _refresh_if_possible(self, blob: dict) -> Optional[str]:
        """Exchange refreshToken for a fresh accessToken; persist."""
        oauth = blob.get("claudeAiOauth") or {}
        refresh = oauth.get("refreshToken")
        if not refresh:
            log.warning("max: no refreshToken; can't auto-renew")
            return None

        url = f"{ANTHROPIC_BASE}/v1/oauth/token"
        body = {
            "grant_type": "refresh_token",
            "refresh_token": refresh,
            "client_id": "9d1c250a-e61b-44d9-88ed-5944d1962f5e",
        }
        try:
            async with httpx.AsyncClient(timeout=15) as c:
                r = await c.post(url, json=body)
        except httpx.HTTPError as e:
            log.warning("max refresh: %s", e)
            return None
        if r.status_code != 200:
            log.warning("max refresh: status %d (%s)",
                        r.status_code, r.text[:200])
            return None

        try:
            data = r.json()
        except ValueError:
            return None

        new_access = data.get("access_token")
        new_refresh = data.get("refresh_token", refresh)
        if not new_access:
            return None

        # Persist back to Keychain in the same shape Claude Code uses
        new_blob = dict(blob)
        new_oauth = dict(oauth)
        new_oauth["accessToken"] = new_access
        new_oauth["refreshToken"] = new_refresh
        if "expires_in" in data:
            new_oauth["expiresAt"] = int(
                datetime.now(timezone.utc).timestamp()) + int(data["expires_in"])
        new_blob["claudeAiOauth"] = new_oauth
        self.tokens.write(new_blob)
        log.info("max: refreshed tokens, persisted to Keychain")
        return new_access
