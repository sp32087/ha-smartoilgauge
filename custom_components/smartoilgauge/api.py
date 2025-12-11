"""API client for Smart Oil Gauge."""

from __future__ import annotations

import logging
import re
from typing import Any

import async_timeout
from aiohttp import ClientError, ClientSession

from .const import AJAX_URL, DEFAULT_HEADERS, LOGIN_URL

_LOGGER = logging.getLogger(__name__)


class SmartOilGaugeError(Exception):
    """Base exception for Smart Oil Gauge failures."""


class SmartOilGaugeAuthError(SmartOilGaugeError):
    """Raised when authentication fails."""


class SmartOilGaugeClient:
    """HTTP client handling authentication and data retrieval."""

    def __init__(self, session: ClientSession, username: str, password: str) -> None:
        self._session = session
        self._username = username
        self._password = password
        self._logged_in = False

    async def async_login(self) -> None:
        """Login to Smart Oil Gauge and establish a session cookie."""
        nonce = await self._async_fetch_nonce()
        if nonce == "":
            nonce = None

        retry_nonce = await self._async_submit_login(nonce)
        if retry_nonce is None:
            self._logged_in = True
            return

        if retry_nonce:
            second_nonce = await self._async_submit_login(retry_nonce)
            if second_nonce is None:
                self._logged_in = True
                return

        raise SmartOilGaugeAuthError("Smart Oil Gauge rejected the credentials")

    async def _async_submit_login(self, nonce: str | None) -> str | None:
        """Submit login form. Returns nonce to retry with, or None on success."""
        payload = {
            "username": self._username,
            "user_pass": self._password,
        }
        if nonce is not None:
            payload["ccf_nonce"] = nonce

        headers = {
            **DEFAULT_HEADERS,
            "Content-Type": "application/x-www-form-urlencoded",
            "Referer": LOGIN_URL,
            "Origin": "https://app.smartoilgauge.com",
        }

        try:
            async with async_timeout.timeout(30):
                async with self._session.post(
                    LOGIN_URL, data=payload, headers=headers, allow_redirects=True
                ) as resp:
                    status = resp.status
                    body = await resp.text()
                    final_url = str(resp.url)
                    location = resp.headers.get("Location")
        except ClientError as err:
            raise SmartOilGaugeError(f"Login request failed: {err}") from err

        body_lower = body.lower()
        success = (
            status in (200, 302)
            and (
                (location and "app.php" in location)
                or "app.php" in final_url
                or "app.php" in body_lower
                or "window.location" in body_lower
            )
        )
        if success:
            return None

        if "incorrect" in body_lower or "invalid username" in body_lower:
            _LOGGER.debug("Login rejected by server content")
            return ""  # Explicit rejection

        new_nonce = self._extract_nonce(body)
        if new_nonce and new_nonce != nonce:
            _LOGGER.debug("Retrying login with refreshed nonce")
            return new_nonce

        _LOGGER.debug(
            "Login not accepted (status=%s, url=%s, location=%s). Snippet=%s",
            status,
            final_url,
            location,
            body[:400].replace("\n", " "),
        )
        return ""

    async def _async_fetch_nonce(self) -> str:
        """Grab the login nonce from the login page."""
        headers = {
            **DEFAULT_HEADERS,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Referer": LOGIN_URL,
        }

        try:
            async with async_timeout.timeout(30):
                async with self._session.get(LOGIN_URL, headers=headers) as resp:
                    status = resp.status
                    body = await resp.text()
        except ClientError as err:
            raise SmartOilGaugeError(f"Unable to load login page: {err}") from err

        if status != 200:
            raise SmartOilGaugeError(f"Login page returned unexpected status {status}")

        match = self._extract_nonce(body)
        if not match:
            snippet = body[:400].replace("\\n", " ")
            _LOGGER.warning("Could not find login nonce on the login page. Snippet: %s", snippet)
            return ""

        return match

    @staticmethod
    def _extract_nonce(body: str) -> str | None:
        """Pull nonce from HTML content."""
        match = re.search(
            r"name\s*=\s*['\"]ccf_nonce['\"][^>]*value\s*=\s*['\"]([^'\"]+)",
            body,
            re.IGNORECASE,
        ) or re.search(
            r"ccf_nonce[^\n]+value\s*=\s*['\"]([^'\"]+)",
            body,
            re.IGNORECASE,
        )
        if match:
            return match.group(1)
        return None

    async def async_get_tanks(self) -> dict[str, Any]:
        """Return tank list and status."""
        if not self._logged_in:
            await self.async_login()

        payload = {"action": "get_tanks_list", "tank_id": "0"}
        headers = {
            **DEFAULT_HEADERS,
            "Content-Type": "application/x-www-form-urlencoded",
            "X-Requested-With": "XMLHttpRequest",
            "Origin": "https://app.smartoilgauge.com",
            "Referer": LOGIN_URL,
        }
        try:
            async with async_timeout.timeout(30):
                async with self._session.post(AJAX_URL, data=payload, headers=headers) as resp:
                    status = resp.status
                    body = await resp.text()
        except ClientError as err:
            raise SmartOilGaugeError(f"Tank request failed: {err}") from err

        if status == 401:
            self._logged_in = False
            raise SmartOilGaugeAuthError("Session expired")

        try:
            data = await resp.json()
        except Exception:
            try:
                import json

                data = json.loads(body)
            except Exception as err:  # pragma: no cover - defensive
                raise SmartOilGaugeError(f"Unable to parse tank response: {err}") from err

        if data.get("result") != "ok":
            raise SmartOilGaugeError(f"Tank response error: {data}")

        return data

    async def async_get_graph(self, tank_id: str, data_server: str) -> dict[str, Any]:
        """Return graph/usage data for a tank."""
        if not self._logged_in:
            await self.async_login()

        payload = {"action": "get_graph_data", "tank_id": tank_id, "data_servers": data_server}
        headers = {
            **DEFAULT_HEADERS,
            "Content-Type": "application/x-www-form-urlencoded",
            "X-Requested-With": "XMLHttpRequest",
            "Origin": "https://app.smartoilgauge.com",
            "Referer": LOGIN_URL,
        }
        try:
            async with async_timeout.timeout(30):
                async with self._session.post(AJAX_URL, data=payload, headers=headers) as resp:
                    body = await resp.text()
        except ClientError as err:
            raise SmartOilGaugeError(f"Graph request failed: {err}") from err

        try:
            import json

            data = json.loads(body)
        except Exception as err:  # pragma: no cover - defensive
            raise SmartOilGaugeError(f"Unable to parse graph data: {err}") from err

        if data.get("result") != "ok":
            raise SmartOilGaugeError(f"Graph response error: {data}")

        return data
