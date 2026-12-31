"""The whole path in Home Assistant: options form, sensors, rotor commands."""
from datetime import timedelta
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.ham_rotator.const import DOMAIN
from custom_components.ham_rotator.wind_station import find_wind_sensors

NUMBER = "number.rotor_azimuth"


@pytest.fixture
def clock():
    """A clock shared by the plugin's monotonic time."""
    now = [100000.0]
    with patch("custom_components.ham_rotator.number.time.monotonic", lambda: now[0]):
        yield now


@pytest.fixture
def rotor():
    with (
        patch("custom_components.ham_rotator._async_register_frontend", AsyncMock()),
        patch("custom_components.ham_rotator.PositionTracker.start"),
        patch(
            "custom_components.ham_rotator.RotatorClient.async_set_azimuth", AsyncMock()
        ) as command,
    ):
        yield command


def station(hass, *sensors):
    """Add a weather station; sensors are (name, device class, value, unit)."""
    entry = MockConfigEntry(domain="weatherstation")
    entry.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={("weatherstation", "x")}
    )
    for name, device_class, value, unit in sensors:
        object_id = name.lower().replace(" ", "_")
        reg = er.async_get(hass).async_get_or_create(
            "sensor", "weatherstation", object_id, suggested_object_id=object_id,
            config_entry=entry, device_id=device.id, original_name=name,
            original_device_class=device_class,
        )
        hass.states.async_set(reg.entity_id, value, {"unit_of_measurement": unit})
    return device.id


ECOWITT = (
    ("GW Max Daily Gust", "wind_speed", 60, "km/h"),
    ("GW Wind Speed", "wind_speed", 5, "km/h"),
    ("GW Wind Gust", "wind_speed", 10, "km/h"),
    ("GW Wind Direction 10m Avg", "wind_direction", 200, "°"),
    ("GW Wind Direction", "wind_direction", 220, "°"),
)


async def rotor_entry(hass, **options):
    entry = MockConfigEntry(
        domain=DOMAIN, title="Rotor", options=options,
        data={"host": "127.0.0.1", "port": 12000, "protocol": "pstrotator_udp"},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def configure(hass, entry, device_id, **changes):
    flow = hass.config_entries.options
    result = await flow.async_init(entry.entry_id)
    result = await flow.async_configure(
        result["flow_id"], {"next_step_id": "weather_station"}
    )
    result = await flow.async_configure(
        result["flow_id"], {"weather_station": device_id}
    )
    if result["errors"]:
        return result
    step = result["step_id"]
    values = {}
    for key in result["data_schema"].schema:
        suggested = (key.description or {}).get("suggested_value")
        if suggested is not None:
            values[str(key)] = suggested
        elif callable(key.default):
            values[str(key)] = key.default()
    values.update(changes)
    result = await flow.async_configure(result["flow_id"], values)
    await hass.async_block_till_done()
    result["shown_step"] = step
    return result


async def minutes(hass, clock, count):
    for _ in range(count * 2):
        clock[0] += 30
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=31))
        await hass.async_block_till_done()


async def test_finds_live_gust_and_direction(hass):
    found = find_wind_sensors(hass, station(hass, *ECOWITT))
    assert found.wind == "sensor.gw_wind_gust"
    assert found.direction == "sensor.gw_wind_direction"


async def test_full_storm(hass, rotor, clock):
    entry = await rotor_entry(hass)
    result = await configure(
        hass, entry, station(hass, *ECOWITT), storm_turn_mode="perpendicular"
    )
    assert result["type"] == "create_entry" and result["shown_step"] == "wind_gust"
    assert entry.options["wind_sensor_kind"] == "gust"

    await minutes(hass, clock, 15)
    hass.states.async_set("sensor.gw_wind_gust", 30, {"unit_of_measurement": "km/h"})
    await hass.async_block_till_done()
    assert rotor.await_count == 0  # one gust is not enough
    await minutes(hass, clock, 10)
    assert rotor.await_count == 1
    assert rotor.await_args.args[0] == 310.0  # 220 + 90
    state = hass.states.get(NUMBER)
    assert state.attributes["wind_alert"] is True

    await minutes(hass, clock, 20)
    assert rotor.await_count == 1  # and no more turning in steady wind

    # Turning by hand is respected.
    await hass.services.async_call(
        "number", "set_value", {"entity_id": NUMBER, "value": 100}, blocking=True
    )
    await minutes(hass, clock, 5)
    assert rotor.await_count == 2

    hass.states.async_set("sensor.gw_wind_gust", 5, {"unit_of_measurement": "km/h"})
    await minutes(hass, clock, 45)
    assert hass.states.get(NUMBER).attributes["wind_alert"] is False


async def test_squall_in_other_unit_turns_at_once(hass, rotor, clock):
    entry = await rotor_entry(hass)
    device = station(
        hass,
        ("Gust strength", "wind_speed", 2, "m/s"),
        ("Wind angle", "wind_direction", 90, "°"),
    )
    await configure(hass, entry, device)
    assert entry.options["wind_unit"] == "m/s"
    assert entry.options["wind_instant_limit"] == 12.5
    hass.states.async_set("sensor.gust_strength", 13, {"unit_of_measurement": "m/s"})
    await hass.async_block_till_done()
    assert rotor.await_args.args[0] == 90.0


async def test_speed_only_station(hass, rotor, clock):
    entry = await rotor_entry(hass)
    device = station(hass, ("Wind speed", "wind_speed", 3, "km/h"))
    result = await configure(hass, entry, device)
    assert result["errors"] == {"storm_azimuth": "no_storm_target"}
    result = await configure(hass, entry, device, storm_azimuth="325")
    assert result["shown_step"] == "wind_speed"
    assert entry.options["wind_sensor_kind"] == "speed"
    hass.states.async_set("sensor.wind_speed", 13, {"unit_of_measurement": "km/h"})
    await minutes(hass, clock, 6)
    assert rotor.await_args.args[0] == 325.0


async def test_station_without_wind(hass, rotor):
    entry = await rotor_entry(hass)
    device = station(hass, ("Temperature", "temperature", 3, "°C"))
    result = await configure(hass, entry, device)
    assert result["errors"] == {"weather_station": "no_wind_sensor"}


async def test_failed_command_is_retried(hass, rotor, clock):
    from custom_components.ham_rotator.rotator import RotatorConnectionError

    entry = await rotor_entry(hass)
    await configure(hass, entry, station(hass, *ECOWITT))
    rotor.side_effect = RotatorConnectionError("offline")
    hass.states.async_set("sensor.gw_wind_gust", 50, {"unit_of_measurement": "km/h"})
    await hass.async_block_till_done()
    rotor.side_effect = None
    await minutes(hass, clock, 1)
    assert rotor.await_count == 2
    assert hass.states.get(NUMBER).state == "220.0"


async def test_existing_threshold_setup_is_unchanged(hass, rotor):
    station(hass, *ECOWITT)
    await rotor_entry(
        hass, wind_speed_entity="sensor.gw_wind_gust", wind_speed_threshold="20",
        storm_azimuth="325",
    )
    for value in (21, 15, 22):
        hass.states.async_set("sensor.gw_wind_gust", value)
        await hass.async_block_till_done()
    assert rotor.await_count == 2
    assert hass.states.get(NUMBER).attributes["wind_alert"] is True


async def test_advanced_and_clearing_the_station(hass, rotor, clock):
    entry = await rotor_entry(hass)
    await configure(hass, entry, station(hass, *ECOWITT))
    flow = hass.config_entries.options
    result = await flow.async_init(entry.entry_id)
    assert "storm" not in result["menu_options"]
    result = await flow.async_configure(
        result["flow_id"], {"next_step_id": "wind_advanced"}
    )
    result = await flow.async_configure(
        result["flow_id"],
        {"wind_window_minutes": 5, "wind_hold_minutes": 20, "wind_turn_margin": 10,
         "wind_avg_minutes": 60},
    )
    await hass.async_block_till_done()
    assert entry.options["wind_avg_minutes"] == "60"

    result = await flow.async_init(entry.entry_id)
    result = await flow.async_configure(
        result["flow_id"], {"next_step_id": "weather_station"}
    )
    await flow.async_configure(result["flow_id"], {})
    await hass.async_block_till_done()
    assert "weather_station" not in entry.options
    result = await flow.async_init(entry.entry_id)
    assert "storm" in result["menu_options"]
