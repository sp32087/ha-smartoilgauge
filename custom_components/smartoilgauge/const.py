"""Constants for the Smart Oil Gauge integration."""

from __future__ import annotations

from datetime import timedelta

from homeassistant.const import Platform

DOMAIN = "smartoilgauge"
PLATFORMS: list[Platform] = [Platform.SENSOR]

DEFAULT_SCAN_INTERVAL = timedelta(minutes=15)

BASE_URL = "https://app.smartoilgauge.com"
LOGIN_URL = f"{BASE_URL}/login.php"
AJAX_URL = f"{BASE_URL}/ajax/main_ajax.php"

DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36",
    "Accept": "*/*",
    "Accept-Language": "en-US,en;q=0.9",
}
