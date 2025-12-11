"""Sensor platform for Smart Oil Gauge."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable

from homeassistant import config_entries
from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, UnitOfVolume
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .coordinator import SmartOilGaugeCoordinator


def _as_float(value: Any) -> float | None:
    """Safely cast to float."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _tank_timestamp(tank: dict[str, Any]) -> datetime | None:
    """Build a UTC datetime from the tank data."""
    ts = tank.get("last_read")
    if ts is not None:
        try:
            return dt_util.utc_from_timestamp(float(ts))
        except (ValueError, TypeError, OverflowError):
            pass

    rt = tank.get("sensor_rt")
    if isinstance(rt, str):
        try:
            naive = datetime.strptime(rt, "%Y-%m-%d %H:%M:%S")
            return dt_util.as_utc(naive)
        except ValueError:
            return None
    return None


@dataclass
class SmartOilGaugeSensorDescription(SensorEntityDescription):
    """Describes a Smart Oil Gauge sensor."""

    value_fn: Callable[[dict[str, Any]], Any] | None = None


def _gallons_remaining(tank: dict[str, Any]) -> float | None:
    return _as_float(tank.get("sensor_gallons"))


def _percent_full(tank: dict[str, Any]) -> float | None:
    gallons = _as_float(tank.get("sensor_gallons"))
    fillable = _as_float(tank.get("fillable")) or _as_float(tank.get("nominal"))
    if gallons is None or not fillable:
        return None
    return round((gallons / fillable) * 100, 1)


def _usage_per_day(tank: dict[str, Any]) -> float | None:
    return _as_float(tank.get("sensor_usg"))


SENSOR_DESCRIPTIONS: tuple[SmartOilGaugeSensorDescription, ...] = (
    SmartOilGaugeSensorDescription(
        key="gallons",
        name="Gallons Remaining",
        device_class=SensorDeviceClass.VOLUME,
        native_unit_of_measurement=UnitOfVolume.GALLONS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=_gallons_remaining,
    ),
    SmartOilGaugeSensorDescription(
        key="percent_full",
        name="Tank Level",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=_percent_full,
    ),
    SmartOilGaugeSensorDescription(
        key="usage",
        name="Average Usage",
        native_unit_of_measurement="gal/day",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=_usage_per_day,
    ),
    SmartOilGaugeSensorDescription(
        key="battery_status",
        name="Battery",
        value_fn=lambda tank: tank.get("battery"),
    ),
    SmartOilGaugeSensorDescription(
        key="last_update",
        name="Last Update",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=_tank_timestamp,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: config_entries.ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Smart Oil Gauge sensors."""
    coordinator: SmartOilGaugeCoordinator = hass.data[DOMAIN][entry.entry_id][
        "coordinator"
    ]

    entities: list[SmartOilGaugeSensor] = []
    for tank_id in coordinator.data.get("tanks", {}):
        for description in SENSOR_DESCRIPTIONS:
            entities.append(SmartOilGaugeSensor(coordinator, tank_id, description))

    async_add_entities(entities)


class SmartOilGaugeSensor(CoordinatorEntity[SmartOilGaugeCoordinator], SensorEntity):
    """Representation of a Smart Oil Gauge sensor entity."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: SmartOilGaugeCoordinator,
        tank_id: str,
        description: SmartOilGaugeSensorDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._tank_id = tank_id
        self._attr_unique_id = f"{tank_id}-{description.key}"

    @property
    def _tank(self) -> dict[str, Any]:
        return self.coordinator.data.get("tanks", {}).get(self._tank_id, {})

    @property
    def device_info(self) -> DeviceInfo:
        tank = self._tank
        return DeviceInfo(
            identifiers={(DOMAIN, self._tank_id)},
            name=tank.get("tank_name") or f"Tank {self._tank_id}",
            manufacturer="Smart Oil Gauge",
            model=f"Nominal {tank.get('nominal', 'unknown')} gal",
        )

    @property
    def native_value(self) -> Any:
        if not self.entity_description.value_fn:
            return None
        return self.entity_description.value_fn(self._tank)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        tank = self._tank
        return {
            "tank_id": self._tank_id,
            "tank_name": tank.get("tank_name"),
            "low_level_threshold": _as_float(tank.get("low_level")),
            "nominal_capacity": _as_float(tank.get("nominal")),
            "fillable_capacity": _as_float(tank.get("fillable")),
            "battery": tank.get("battery"),
            "sensor_status": tank.get("sensor_status"),
            "data_server": tank.get("data_servers"),
            "zip_code": tank.get("zip_code"),
        }
