"""Finds the right wind sensors on a weather station the user picked."""
from __future__ import annotations

import re
from dataclasses import dataclass

from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT, UnitOfSpeed
from homeassistant.core import HomeAssistant, State
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.util.unit_conversion import SpeedConverter

from .wind_guard import KIND_GUST, KIND_SPEED

_GUST = re.compile(r"gust|windstoot|windstoten|vlaag|rukwind|rafale|racha|raffic|böe|\bboen?\b|boeen")
# Running records ("max daily gust") stay high long after the wind dropped.
_RECORD = re.compile(
    r"daily|month|year|week|lifetime|record|yesterday|event"
    r"|\b(day|today|dag|vandaag|gisteren|maand|jaar|hour|hourly|uur)\b"
)
_AVERAGED = re.compile(r"\b(avg|average|mean|gemiddelde?|max|maximum|trend|\d+ ?m(in)?)\b")


@dataclass
class WindSensors:
    """What was found on the station; None where it has no such sensor."""

    wind: str | None = None
    direction: str | None = None


def _description(entry: er.RegistryEntry) -> str:
    # The unique ID is left out: it often holds a model name or address.
    parts = (entry.entity_id.split(".", 1)[1], entry.name, entry.original_name,
             entry.translation_key)
    return re.sub(r"[_\W]+", " ", " ".join(p for p in parts if p)).lower()


def wind_kind(hass: HomeAssistant, entity_id: str) -> str:
    """Whether a sensor reports gusts; in doubt it counts as plain speed.

    Doubt is resolved that way because speed gets the more cautious
    calculation.
    """
    entry = er.async_get(hass).async_get(entity_id)
    if entry is not None:
        text = _description(entry)
    else:
        state = hass.states.get(entity_id)
        text = re.sub(
            r"[_\W]+", " ", f"{entity_id} {state.name if state else ''}"
        ).lower()
    return KIND_GUST if _GUST.search(text) else KIND_SPEED


def find_wind_sensors(hass: HomeAssistant, device_id: str) -> WindSensors:
    """Pick the live gust sensor (else wind speed) and the wind direction."""
    speeds: list[tuple[tuple, str]] = []
    directions: list[tuple[tuple, str]] = []
    for entry in er.async_entries_for_device(er.async_get(hass), device_id):
        if entry.domain != "sensor":
            continue
        text = _description(entry)
        if _RECORD.search(text):
            continue
        averaged = bool(_AVERAGED.search(text))
        is_gust = bool(_GUST.search(text))
        device_class = entry.device_class or entry.original_device_class
        if device_class == "wind_speed":
            speeds.append(((not is_gust, averaged, len(text)), entry.entity_id))
        elif device_class == "wind_direction":
            directions.append(((is_gust, averaged, len(text)), entry.entity_id))
    return WindSensors(
        wind=min(speeds)[1] if speeds else None,
        direction=min(directions)[1] if directions else None,
    )


def read_speed(state: State | None, unit: str) -> float | None:
    """A wind sensor's value in `unit`, or None if it has no valid value."""
    if state is None:
        return None
    try:
        value = float(state.state)
        source_unit = state.attributes.get(ATTR_UNIT_OF_MEASUREMENT) or unit
        value = SpeedConverter.convert(value, source_unit, unit)
    except (TypeError, ValueError, HomeAssistantError):
        return None
    return value if 0 <= value < float("inf") else None


def sensor_unit(hass: HomeAssistant, entity_id: str) -> str:
    """The unit the user already sees for this sensor (km/h if unknown)."""
    state = hass.states.get(entity_id)
    unit = state.attributes.get(ATTR_UNIT_OF_MEASUREMENT) if state else None
    if unit in SpeedConverter.VALID_UNITS:
        return unit
    return UnitOfSpeed.KILOMETERS_PER_HOUR


def from_kmh(value: float, unit: str) -> float:
    """Convert a default limit to the user's unit, rounded for display."""
    return round(
        SpeedConverter.convert(value, UnitOfSpeed.KILOMETERS_PER_HOUR, unit), 1
    )
