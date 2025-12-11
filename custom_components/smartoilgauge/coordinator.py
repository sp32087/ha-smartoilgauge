"""Data coordinator for Smart Oil Gauge."""

from __future__ import annotations

from typing import Any

import logging
from aiohttp import ClientSession
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import SmartOilGaugeAuthError, SmartOilGaugeClient, SmartOilGaugeError
from .const import DEFAULT_SCAN_INTERVAL, DOMAIN


class SmartOilGaugeCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Coordinator handling polling and session management."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.entry = entry
        session: ClientSession = async_get_clientsession(hass)
        self.api = SmartOilGaugeClient(
            session, entry.data["username"], entry.data["password"]
        )

        super().__init__(
            hass, logging.getLogger(__name__), name=DOMAIN, update_interval=DEFAULT_SCAN_INTERVAL
        )

    async def _async_update_data(self) -> dict[str, Any]:
        """Refresh tank information."""
        try:
            tank_response = await self.api.async_get_tanks()
        except SmartOilGaugeAuthError as err:
            raise ConfigEntryAuthFailed from err
        except SmartOilGaugeError as err:
            raise UpdateFailed(err) from err

        tanks = {tank["tank_id"]: tank for tank in tank_response.get("tanks", [])}

        return {
            "tanks": tanks,
            "refreshed": tank_response.get("refreshed"),
            "status": tank_response.get("Status"),
        }
