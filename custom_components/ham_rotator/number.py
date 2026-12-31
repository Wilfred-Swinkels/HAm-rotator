"""Number entity for the HAm-rotator target azimuth."""
from __future__ import annotations

import logging
import time
from datetime import timedelta

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import DEGREE
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import (
    async_track_state_change_event,
    async_track_time_interval,
)
from homeassistant.helpers.restore_state import RestoreEntity

from . import HamRotatorRuntimeData
from .antenna import resolve_beamwidth
from .const import (
    CONF_ANTENNA_NAME,
    CONF_STATION_DIRECTION_ENTITY,
    CONF_STORM_TURN_MODE,
    CONF_WEATHER_STATION,
    CONF_WIND_AVERAGE_LIMIT,
    CONF_WIND_DIRECTION_AVG_ENTITY,
    CONF_WIND_DIRECTION_ENTITY,
    CONF_WIND_HOLD_MINUTES,
    CONF_WIND_INSTANT_LIMIT,
    CONF_WIND_SENSOR,
    CONF_WIND_SENSOR_KIND,
    CONF_WIND_SPEED_ENTITY,
    CONF_WIND_SPEED_THRESHOLD,
    CONF_WIND_TURN_MARGIN,
    CONF_WIND_UNIT,
    CONF_WIND_WINDOW_MINUTES,
    DEFAULT_WIND_AVERAGE_LIMIT_KMH,
    DEFAULT_WIND_HOLD_MINUTES,
    DEFAULT_WIND_INSTANT_LIMIT_KMH,
    DEFAULT_WIND_TURN_MARGIN,
    DEFAULT_WIND_WINDOW_MINUTES,
    DOMAIN,
    PRESET_BUTTONS,
    STORM_TURN_MODE_PERPENDICULAR,
    STORM_TURN_MODE_WITH_WIND,
)
from .home_location import resolve_home_location
from .position_tracker import PositionTracker
from .rotator import RotatorClient, RotatorConnectionError
from .wind_guard import KIND_SPEED, WindGuard
from .wind_station import from_kmh, read_speed

_LOGGER = logging.getLogger(__name__)

_WIND_CHECK_INTERVAL = timedelta(seconds=30)

# storm and park keep a fixed, translated button label (set client-side in
# the card); the rest show whatever free-text label the user configured.
_FIXED_LABEL_PRESETS = {"storm", "park"}


def _wrap360(value: float) -> float:
    return value % 360


def _angle_diff(a: float, b: float) -> float:
    return abs(((a - b + 180) % 360) - 180)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the HAm-rotator azimuth number entity."""
    runtime = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [HamRotatorAzimuthNumber(entry, runtime)]
    )


class HamRotatorAzimuthNumber(NumberEntity, RestoreEntity):
    """Represents the commanded antenna azimuth."""

    _attr_has_entity_name = True
    _attr_name = "Azimuth"
    _attr_icon = "mdi:compass-rose"
    _attr_native_min_value = 0
    _attr_native_max_value = 359.9
    _attr_native_step = 0.1
    _attr_native_unit_of_measurement = DEGREE
    _attr_mode = NumberMode.BOX

    def __init__(
        self, entry: ConfigEntry, runtime: HamRotatorRuntimeData
    ) -> None:
        self._entry = entry
        self._runtime = runtime
        self._client: RotatorClient = runtime.client
        self._tracker: PositionTracker = runtime.tracker
        self._attr_unique_id = f"{entry.entry_id}_azimuth"
        self._attr_native_value = 0.0
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
        )
        self._storm_active = False
        self._real_azimuth: float | None = None
        self._tracking = False
        self._wind_speed: float | None = None
        self._wind_direction: float | None = None
        self._wind_direction_avg: float | None = None
        self._has_station = bool(self._client.get_option(CONF_WEATHER_STATION))
        self._wind_unit = self._client.get_option(CONF_WIND_UNIT) or "km/h"
        self._guard: WindGuard | None = self._create_guard()
        # Where the wind alarm last sent the antenna; None when not alarmed.
        self._storm_target: float | None = None
        self._storm_turning = False

    def _number_option(self, key: str, default: float, minimum: float = 0) -> float:
        try:
            value = float(self._client.get_option(key))
        except (TypeError, ValueError):
            return default
        return value if value >= minimum else default

    def _create_guard(self) -> WindGuard | None:
        if not self._has_station or not self._client.get_option(CONF_WIND_SENSOR):
            return None
        return WindGuard(
            self._client.get_option(CONF_WIND_SENSOR_KIND, KIND_SPEED),
            self._number_option(
                CONF_WIND_AVERAGE_LIMIT,
                from_kmh(DEFAULT_WIND_AVERAGE_LIMIT_KMH, self._wind_unit),
            ),
            self._number_option(
                CONF_WIND_INSTANT_LIMIT,
                from_kmh(DEFAULT_WIND_INSTANT_LIMIT_KMH, self._wind_unit),
            ),
            60
            * self._number_option(
                CONF_WIND_WINDOW_MINUTES, DEFAULT_WIND_WINDOW_MINUTES, 1
            ),
            60 * self._number_option(CONF_WIND_HOLD_MINUTES, DEFAULT_WIND_HOLD_MINUTES),
        )

    def _preset_azimuth(self, preset: str) -> float | None:
        raw = self._client.get_option(f"{preset}_azimuth")
        try:
            return float(raw)
        except (TypeError, ValueError):
            return None

    @property
    def extra_state_attributes(self) -> dict:
        """Expose home location, preset buttons, beamwidth and live position."""
        lat, lon, locator = resolve_home_location(
            self.hass, self._entry.data, self._entry.options
        )
        attrs = {"home_latitude": lat, "home_longitude": lon}
        if locator:
            attrs["qth_locator"] = locator
        antenna_name = self._client.get_option(CONF_ANTENNA_NAME)
        if antenna_name:
            attrs["antenna_name"] = antenna_name
        for preset in PRESET_BUTTONS:
            azimuth = self._preset_azimuth(preset)
            if azimuth is not None:
                attrs[f"{preset}_azimuth"] = azimuth
            if preset not in _FIXED_LABEL_PRESETS:
                label = self._client.get_option(f"{preset}_label")
                if label:
                    attrs[f"{preset}_label"] = label
        beamwidth = resolve_beamwidth(self._entry.data, self._entry.options)
        if beamwidth is not None:
            attrs["beamwidth"] = beamwidth
        if self._real_azimuth is not None:
            attrs["real_azimuth"] = self._real_azimuth
        attrs["tracking"] = self._tracking
        if self._wind_direction is not None:
            attrs["wind_direction"] = self._wind_direction
        if self._wind_direction_avg is not None:
            attrs["wind_direction_avg"] = self._wind_direction_avg
        if self._guard is not None:
            attrs["wind_alert"] = self._guard.active
            if self._guard.average is not None:
                attrs["wind_average"] = round(self._guard.average, 1)
            return attrs
        threshold = self._client.get_option(CONF_WIND_SPEED_THRESHOLD)
        if self._wind_speed is not None and threshold not in (None, ""):
            try:
                attrs["wind_alert"] = self._wind_speed > float(threshold)
            except (TypeError, ValueError):
                pass
        return attrs

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        if last_state is not None:
            try:
                self._attr_native_value = float(last_state.state)
            except (TypeError, ValueError):
                pass

        if self._guard is not None:
            self._start_guard()

        wind_entity_id = self._client.get_option(CONF_WIND_SPEED_ENTITY)
        if wind_entity_id and not self._has_station:
            self.async_on_remove(
                async_track_state_change_event(
                    self.hass, [wind_entity_id], self._async_wind_speed_changed
                )
            )

        # Realtime wind direction, for the arrow shown on the card.
        wind_direction_entity_id = self._client.get_option(
            CONF_STATION_DIRECTION_ENTITY
            if self._has_station
            else CONF_WIND_DIRECTION_ENTITY
        )
        if wind_direction_entity_id:
            self.async_on_remove(
                async_track_state_change_event(
                    self.hass,
                    [wind_direction_entity_id],
                    self._async_wind_direction_changed,
                )
            )
            direction_state = self.hass.states.get(wind_direction_entity_id)
            if direction_state is not None:
                try:
                    self._wind_direction = float(direction_state.state)
                except (TypeError, ValueError):
                    pass

        # 10-minute-average wind direction, used to pick the storm azimuth --
        # smoother than the realtime reading, so a single gust doesn't send
        # the antenna chasing it.
        wind_direction_avg_entity_id = self._client.get_option(
            CONF_WIND_DIRECTION_AVG_ENTITY
        )
        if wind_direction_avg_entity_id and not self._has_station:
            self.async_on_remove(
                async_track_state_change_event(
                    self.hass,
                    [wind_direction_avg_entity_id],
                    self._async_wind_direction_avg_changed,
                )
            )
            avg_state = self.hass.states.get(wind_direction_avg_entity_id)
            if avg_state is not None:
                try:
                    self._wind_direction_avg = float(avg_state.state)
                except (TypeError, ValueError):
                    pass

        self._tracker.add_listener(self._on_position_update)
        self.async_on_remove(
            lambda: self._tracker.remove_listener(self._on_position_update)
        )

    @callback
    def _start_guard(self) -> None:
        """Watch the weather station's wind and averaged direction."""
        self._runtime.wind_direction_avg_listeners.append(self._on_direction_avg)
        self.async_on_remove(
            lambda: self._runtime.wind_direction_avg_listeners.remove(
                self._on_direction_avg
            )
        )
        self._wind_direction_avg = self._runtime.wind_direction_avg

        wind_sensor = self._client.get_option(CONF_WIND_SENSOR)
        self._guard.update(
            time.monotonic(),
            read_speed(self.hass.states.get(wind_sensor), self._wind_unit),
        )
        self.async_on_remove(
            async_track_state_change_event(
                self.hass, [wind_sensor], self._async_station_wind_changed
            )
        )
        self.async_on_remove(
            async_track_time_interval(
                self.hass, self._async_check_wind, _WIND_CHECK_INTERVAL
            )
        )

    @callback
    def _on_direction_avg(self) -> None:
        # Not written to the state here: the regular wind check does that.
        # A quiet spell without readings keeps the last known direction.
        if self._runtime.wind_direction_avg is not None:
            self._wind_direction_avg = self._runtime.wind_direction_avg

    async def _async_station_wind_changed(self, event: Event) -> None:
        self._guard.update(
            time.monotonic(), read_speed(event.data.get("new_state"), self._wind_unit)
        )
        await self._async_apply_guard()

    async def _async_check_wind(self, _now) -> None:
        self._guard.evaluate(time.monotonic())
        await self._async_apply_guard()

    async def _async_apply_guard(self) -> None:
        """Turn the antenna if the wind alarm asks for it."""
        if not self._guard.active:
            self._storm_target = None
        elif not self._storm_turning:
            await self._async_turn_for_storm()
        self.async_write_ha_state()

    def _is_near(self, target: float, margin: float) -> bool:
        """Whether both the commanded and the real position are close enough."""
        positions = [self._attr_native_value]
        if self._real_azimuth is not None:
            positions.append(self._real_azimuth)
        return all(
            position is not None and _angle_diff(position, target) <= margin
            for position in positions
        )

    async def _async_turn_for_storm(self) -> None:
        """Turn once per alarm, and again only if the wind really shifts.

        Compared with the previous storm target rather than the current
        position: whoever turns the antenna by hand during the alarm keeps
        control until the wind shifts.
        """
        previous = self._storm_target
        target = self._storm_target_azimuth(previous)
        if target is None:
            return
        margin = self._number_option(CONF_WIND_TURN_MARGIN, DEFAULT_WIND_TURN_MARGIN)
        if previous is not None and _angle_diff(previous, target) <= margin:
            return

        if previous is None and self._is_near(target, margin):
            # Already in position, for example after a restart mid-storm.
            self._storm_target = target
            return

        self._storm_turning = True
        try:
            _LOGGER.warning("Windalarm - antenne naar %.1f°", target)
            await self.async_set_native_value(target)
            self._storm_target = target
        except HomeAssistantError as err:
            # The target stays unset, so the next check tries again.
            _LOGGER.error("Kon niet naar stormstand draaien: %s", err)
        finally:
            self._storm_turning = False

    def _on_position_update(
        self, azimuth: float | None, tracking: bool, external: bool
    ) -> None:
        self._real_azimuth = azimuth
        self._tracking = tracking
        if external and azimuth is not None:
            # The antenna moved without us commanding it (the rotor software
            # itself, a physical control box, ...) -- treat the new reading as the
            # new target so the card's needle follows reality instead of
            # staying pinned to a now-stale HA-side command.
            self._attr_native_value = azimuth
        self.async_write_ha_state()

    async def _async_wind_direction_changed(self, event: Event) -> None:
        """Track the realtime wind direction, shown as an arrow on the card."""
        new_state = event.data.get("new_state")
        if new_state is None:
            return
        try:
            self._wind_direction = float(new_state.state)
        except (TypeError, ValueError):
            return
        self.async_write_ha_state()

    async def _async_wind_direction_avg_changed(self, event: Event) -> None:
        """Track the averaged wind direction, used for storm turns and the card's second arrow."""
        new_state = event.data.get("new_state")
        if new_state is None:
            return
        try:
            self._wind_direction_avg = float(new_state.state)
        except (TypeError, ValueError):
            return
        self.async_write_ha_state()

    def _storm_target_azimuth(self, reference: float | None = None) -> float | None:
        """Pick where to turn for storm protection.

        Prefers the averaged wind direction (turned into or perpendicular to
        the wind, per the configured mode) over the fixed storm azimuth, so
        the antenna tracks the actual wind instead of a single static value.
        """
        if self._wind_direction_avg is not None:
            mode = self._client.get_option(
                CONF_STORM_TURN_MODE, STORM_TURN_MODE_WITH_WIND
            )
            if mode == STORM_TURN_MODE_PERPENDICULAR:
                # Of the two perpendicular positions, take the nearest one.
                current = reference
                if current is None:
                    current = self._attr_native_value or 0.0
                option_a = _wrap360(self._wind_direction_avg + 90)
                option_b = _wrap360(self._wind_direction_avg - 90)
                if _angle_diff(current, option_a) <= _angle_diff(current, option_b):
                    return option_a
                return option_b
            return _wrap360(self._wind_direction_avg)
        return self._preset_azimuth("storm")

    async def _async_wind_speed_changed(self, event: Event) -> None:
        """Move to the storm azimuth once wind speed crosses the threshold."""
        new_state = event.data.get("new_state")
        if new_state is None:
            return

        threshold_raw = self._client.get_option(CONF_WIND_SPEED_THRESHOLD)
        if threshold_raw is None:
            return

        try:
            wind_speed = float(new_state.state)
            threshold = float(threshold_raw)
        except (TypeError, ValueError):
            return

        self._wind_speed = wind_speed

        target_azimuth = self._storm_target_azimuth()

        if wind_speed > threshold:
            if not self._storm_active:
                self._storm_active = True
                if target_azimuth is not None:
                    _LOGGER.warning(
                        "Windsnelheid (%s) boven drempel (%s) - antenne naar "
                        "%.1f°",
                        new_state.state,
                        threshold_raw,
                        target_azimuth,
                    )
                    try:
                        await self.async_set_native_value(target_azimuth)
                    except HomeAssistantError as err:
                        _LOGGER.error("Kon niet naar stormstand draaien: %s", err)
        else:
            self._storm_active = False
        self.async_write_ha_state()

    async def async_set_native_value(self, value: float) -> None:
        """Send the new azimuth to the rotor controller and update state."""
        value = round(value % 360, 1)
        try:
            await self._client.async_set_azimuth(value)
        except RotatorConnectionError as err:
            raise HomeAssistantError(str(err)) from err

        self._tracker.notify_command_sent()
        self._attr_native_value = value
        self.async_write_ha_state()
