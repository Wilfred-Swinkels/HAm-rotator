"""Config flow for the HAm-rotator integration."""
from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    CONF_ANTENNA_GAIN,
    CONF_ANTENNA_NAME,
    CONF_BEAMWIDTH,
    CONF_CUSTOM_IS_UDP,
    CONF_CUSTOM_TEMPLATE,
    CONF_DIR1_AZIMUTH,
    CONF_DIR1_LABEL,
    CONF_DIR2_AZIMUTH,
    CONF_DIR2_LABEL,
    CONF_DIR3_AZIMUTH,
    CONF_DIR3_LABEL,
    CONF_DIR4_AZIMUTH,
    CONF_DIR4_LABEL,
    CONF_ELEVATION,
    CONF_FRIEND1_AZIMUTH,
    CONF_FRIEND1_LABEL,
    CONF_FRIEND2_AZIMUTH,
    CONF_FRIEND2_LABEL,
    CONF_HOME_LATITUDE,
    CONF_HOME_LONGITUDE,
    CONF_HOST,
    CONF_PARK_AZIMUTH,
    CONF_PORT,
    CONF_PROTOCOL,
    CONF_QTH_LOCATOR,
    CONF_STATION_DIRECTION_ENTITY,
    CONF_STORM_AZIMUTH,
    CONF_STORM_TURN_MODE,
    CONF_WEATHER_STATION,
    CONF_WIND_AVERAGE_LIMIT,
    CONF_WIND_AVG_MINUTES,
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
    DEFAULT_CUSTOM_TEMPLATE,
    DEFAULT_NAME,
    DEFAULT_PSTROTATOR_UDP_PORT,
    DEFAULT_WIND_AVERAGE_LIMIT_KMH,
    DEFAULT_WIND_DIRECTION_MINUTES,
    DEFAULT_WIND_HOLD_MINUTES,
    DEFAULT_WIND_INSTANT_LIMIT_KMH,
    DEFAULT_WIND_TURN_MARGIN,
    DEFAULT_WIND_WINDOW_MINUTES,
    DOMAIN,
    PROTOCOL_CUSTOM,
    PROTOCOL_PSTROTATOR_UDP,
    PROTOCOL_ROTCTLD,
    PROTOCOL_YAESU_GS232,
    STORM_TURN_MODE_PERPENDICULAR,
    STORM_TURN_MODE_WITH_WIND,
)
from .maidenhead import InvalidLocatorError, locator_to_latlon
from .wind_guard import KIND_GUST
from .wind_station import find_wind_sensors, from_kmh, sensor_unit, wind_kind

# Everything that belongs to the chosen weather station.
STATION_KEYS = (
    CONF_WEATHER_STATION,
    CONF_WIND_SENSOR,
    CONF_WIND_SENSOR_KIND,
    CONF_WIND_UNIT,
    CONF_STATION_DIRECTION_ENTITY,
    CONF_WIND_AVERAGE_LIMIT,
    CONF_WIND_INSTANT_LIMIT,
)

PROTOCOL_OPTIONS = {
    PROTOCOL_PSTROTATOR_UDP: "PstRotator native UDP (default, port 12000)",
    PROTOCOL_ROTCTLD: "Hamlib rotctld-compatible",
    PROTOCOL_YAESU_GS232: "Yaesu GS-232(B) (direct to rotor controller)",
    PROTOCOL_CUSTOM: "Custom text command (UDP/TCP)",
}

STORM_TURN_MODE_OPTIONS = {
    STORM_TURN_MODE_WITH_WIND: "Turn into the wind",
    STORM_TURN_MODE_PERPENDICULAR: "Turn perpendicular to the wind",
}


def _is_number(value: Any) -> bool:
    try:
        float(value)
    except (TypeError, ValueError):
        return False
    return True


def _validate_qth_locator(user_input: dict[str, Any], errors: dict[str, str]) -> None:
    """Validate the optional QTH locator field in place."""
    locator = (user_input.get(CONF_QTH_LOCATOR) or "").strip()
    if not locator:
        return
    try:
        locator_to_latlon(locator)
    except InvalidLocatorError:
        errors[CONF_QTH_LOCATOR] = "invalid_qth_locator"


class HamRotatorConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for HAm-rotator."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        errors: dict[str, str] = {}

        if user_input is not None:
            _validate_qth_locator(user_input, errors)

            if not errors:
                host = user_input[CONF_HOST]
                port = user_input[CONF_PORT]
                await self.async_set_unique_id(f"{host}:{port}")
                self._abort_if_unique_id_configured()

                name = user_input.pop("name", DEFAULT_NAME)
                return self.async_create_entry(title=name, data=user_input)

        schema = vol.Schema(
            {
                vol.Optional("name", default=DEFAULT_NAME): str,
                vol.Required(CONF_HOST): str,
                vol.Required(
                    CONF_PORT, default=DEFAULT_PSTROTATOR_UDP_PORT
                ): vol.Coerce(int),
                vol.Required(
                    CONF_PROTOCOL, default=PROTOCOL_PSTROTATOR_UDP
                ): vol.In(PROTOCOL_OPTIONS),
                vol.Optional(CONF_QTH_LOCATOR, default=""): str,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> HamRotatorOptionsFlow:
        return HamRotatorOptionsFlow(config_entry)


class HamRotatorOptionsFlow(config_entries.OptionsFlow):
    """Handle HAm-rotator options, presented as a menu."""

    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        self._config_entry = config_entry
        self._station: dict[str, Any] = {}

    def _current(self) -> dict[str, Any]:
        return {**self._config_entry.data, **self._config_entry.options}

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        # With a weather station the manual sensor + threshold form has no
        # effect, so it is only offered without one.
        if self._current().get(CONF_WEATHER_STATION):
            wind_options = ["weather_station", "wind_advanced"]
        else:
            wind_options = ["weather_station", "storm"]
        return self.async_show_menu(
            step_id="init",
            menu_options=["connection", *wind_options, "antenna", "presets"],
        )

    async def async_step_weather_station(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Pick the weather station; its sensors are looked up from there."""
        errors: dict[str, str] = {}
        current = self._current()

        if user_input is not None:
            device_id = user_input.get(CONF_WEATHER_STATION)
            if not device_id:
                return self.async_create_entry(
                    title="",
                    data={k: v for k, v in current.items() if k not in STATION_KEYS},
                )
            if device_id == current.get(CONF_WEATHER_STATION):
                self._station = {k: current[k] for k in STATION_KEYS if k in current}
                return await self._async_show_wind_alarm()
            found = find_wind_sensors(self.hass, device_id)
            if found.wind is None:
                errors[CONF_WEATHER_STATION] = "no_wind_sensor"
            else:
                self._station = {
                    CONF_WEATHER_STATION: device_id,
                    CONF_WIND_SENSOR: found.wind,
                    CONF_WIND_UNIT: sensor_unit(self.hass, found.wind),
                }
                if found.direction:
                    self._station[CONF_STATION_DIRECTION_ENTITY] = found.direction
                return await self._async_show_wind_alarm()

        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_WEATHER_STATION,
                    description={"suggested_value": current.get(CONF_WEATHER_STATION)},
                ): selector.DeviceSelector(
                    selector.DeviceSelectorConfig(
                        entity=[{"domain": "sensor", "device_class": "wind_speed"}]
                    )
                )
            }
        )
        return self.async_show_form(
            step_id="weather_station", data_schema=schema, errors=errors
        )

    async def _async_show_wind_alarm(self) -> config_entries.ConfigFlowResult:
        # Two steps with the same fields, so that the (translated) text can
        # tell whether the station reports gusts or only wind speed.
        if wind_kind(self.hass, self._station[CONF_WIND_SENSOR]) == KIND_GUST:
            return await self.async_step_wind_gust()
        return await self.async_step_wind_speed()

    async def async_step_wind_gust(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        return await self._async_step_wind_alarm("wind_gust", user_input)

    async def async_step_wind_speed(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        return await self._async_step_wind_alarm("wind_speed", user_input)

    async def _async_step_wind_alarm(
        self, step_id: str, user_input: dict[str, Any] | None
    ) -> config_entries.ConfigFlowResult:
        """Confirm the sensors that were found, and set the limits."""
        errors: dict[str, str] = {}
        current = self._current()
        unit = self._station[CONF_WIND_UNIT]
        values = {**current, **self._station}

        if user_input is not None:
            values = {
                **current,
                CONF_WEATHER_STATION: self._station[CONF_WEATHER_STATION],
                CONF_WIND_UNIT: unit,
                **user_input,
            }
            if CONF_STATION_DIRECTION_ENTITY not in user_input:
                values.pop(CONF_STATION_DIRECTION_ENTITY, None)
                if not _is_number(user_input.get(CONF_STORM_AZIMUTH)):
                    errors[CONF_STORM_AZIMUTH] = "no_storm_target"
            if user_input[CONF_WIND_INSTANT_LIMIT] < user_input[CONF_WIND_AVERAGE_LIMIT]:
                errors[CONF_WIND_INSTANT_LIMIT] = "instant_below_average"
            if not errors:
                values[CONF_WIND_SENSOR_KIND] = wind_kind(
                    self.hass, user_input[CONF_WIND_SENSOR]
                )
                return self.async_create_entry(title="", data=values)

        limit = selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=1,
                max=300,
                step=0.1,
                unit_of_measurement=unit,
                mode=selector.NumberSelectorMode.BOX,
            )
        )
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_WIND_SENSOR, default=values[CONF_WIND_SENSOR]
                ): selector.EntitySelector(
                    selector.EntitySelectorConfig(
                        domain="sensor", device_class="wind_speed"
                    )
                ),
                vol.Required(
                    CONF_WIND_AVERAGE_LIMIT,
                    default=values.get(
                        CONF_WIND_AVERAGE_LIMIT,
                        from_kmh(DEFAULT_WIND_AVERAGE_LIMIT_KMH, unit),
                    ),
                ): limit,
                vol.Required(
                    CONF_WIND_INSTANT_LIMIT,
                    default=values.get(
                        CONF_WIND_INSTANT_LIMIT,
                        from_kmh(DEFAULT_WIND_INSTANT_LIMIT_KMH, unit),
                    ),
                ): limit,
                vol.Optional(
                    CONF_STATION_DIRECTION_ENTITY,
                    description={
                        "suggested_value": values.get(CONF_STATION_DIRECTION_ENTITY)
                    },
                ): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="sensor")
                ),
                vol.Required(
                    CONF_STORM_TURN_MODE,
                    default=values.get(CONF_STORM_TURN_MODE, STORM_TURN_MODE_WITH_WIND),
                ): vol.In(STORM_TURN_MODE_OPTIONS),
                vol.Optional(
                    CONF_STORM_AZIMUTH, default=values.get(CONF_STORM_AZIMUTH, "")
                ): str,
            }
        )
        return self.async_show_form(
            step_id=step_id, data_schema=schema, errors=errors
        )

    async def async_step_wind_advanced(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Times and margin; the defaults suit most antennas."""
        current = self._current()

        if user_input is not None:
            # The manual storm form keeps this one as text.
            user_input[CONF_WIND_AVG_MINUTES] = (
                f"{user_input[CONF_WIND_AVG_MINUTES]:g}"
            )
            return self.async_create_entry(title="", data={**current, **user_input})

        def number(minimum: float, maximum: float, unit: str) -> selector.NumberSelector:
            return selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=minimum,
                    max=maximum,
                    step=1,
                    unit_of_measurement=unit,
                    mode=selector.NumberSelectorMode.BOX,
                )
            )

        direction_minutes = current.get(CONF_WIND_AVG_MINUTES)
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_WIND_WINDOW_MINUTES,
                    default=current.get(
                        CONF_WIND_WINDOW_MINUTES, DEFAULT_WIND_WINDOW_MINUTES
                    ),
                ): number(2, 60, "min"),
                vol.Required(
                    CONF_WIND_HOLD_MINUTES,
                    default=current.get(
                        CONF_WIND_HOLD_MINUTES, DEFAULT_WIND_HOLD_MINUTES
                    ),
                ): number(0, 240, "min"),
                vol.Required(
                    CONF_WIND_TURN_MARGIN,
                    default=current.get(
                        CONF_WIND_TURN_MARGIN, DEFAULT_WIND_TURN_MARGIN
                    ),
                ): number(0, 90, "°"),
                vol.Required(
                    CONF_WIND_AVG_MINUTES,
                    default=float(direction_minutes)
                    if _is_number(direction_minutes)
                    else DEFAULT_WIND_DIRECTION_MINUTES,
                ): number(1, 240, "min"),
            }
        )
        return self.async_show_form(step_id="wind_advanced", data_schema=schema)

    async def async_step_connection(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        errors: dict[str, str] = {}
        current = self._current()

        if user_input is not None:
            _validate_qth_locator(user_input, errors)
            if not errors:
                return self.async_create_entry(
                    title="", data={**current, **user_input}
                )

        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_ANTENNA_NAME, default=current.get(CONF_ANTENNA_NAME, "")
                ): str,
                vol.Required(CONF_HOST, default=current.get(CONF_HOST, "")): str,
                vol.Required(
                    CONF_PORT,
                    default=current.get(CONF_PORT, DEFAULT_PSTROTATOR_UDP_PORT),
                ): vol.Coerce(int),
                vol.Required(
                    CONF_PROTOCOL,
                    default=current.get(CONF_PROTOCOL, PROTOCOL_PSTROTATOR_UDP),
                ): vol.In(PROTOCOL_OPTIONS),
                vol.Optional(
                    CONF_ELEVATION, default=current.get(CONF_ELEVATION, 0)
                ): vol.Coerce(float),
                vol.Optional(
                    CONF_CUSTOM_TEMPLATE,
                    default=current.get(CONF_CUSTOM_TEMPLATE, DEFAULT_CUSTOM_TEMPLATE),
                ): str,
                vol.Optional(
                    CONF_CUSTOM_IS_UDP, default=current.get(CONF_CUSTOM_IS_UDP, True)
                ): bool,
                vol.Optional(
                    CONF_QTH_LOCATOR, default=current.get(CONF_QTH_LOCATOR, "")
                ): str,
                vol.Optional(
                    CONF_HOME_LATITUDE, default=current.get(CONF_HOME_LATITUDE, "")
                ): str,
                vol.Optional(
                    CONF_HOME_LONGITUDE, default=current.get(CONF_HOME_LONGITUDE, "")
                ): str,
            }
        )
        return self.async_show_form(
            step_id="connection", data_schema=schema, errors=errors
        )

    async def async_step_storm(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        current = self._current()

        if user_input is not None:
            merged = {**current, **user_input}
            # An EntitySelector can't have default="" (an empty string isn't
            # a valid entity ID/UUID), so it's offered as a suggestion
            # instead -- which means leaving it blank omits the key from
            # user_input entirely rather than submitting "". Without this,
            # the blind dict-merge above would keep inheriting the old
            # value from `current` forever, and clearing the sensor would
            # be impossible.
            if CONF_WIND_SPEED_ENTITY not in user_input:
                merged.pop(CONF_WIND_SPEED_ENTITY, None)
            if CONF_WIND_DIRECTION_ENTITY not in user_input:
                merged.pop(CONF_WIND_DIRECTION_ENTITY, None)
            if CONF_WIND_DIRECTION_AVG_ENTITY not in user_input:
                merged.pop(CONF_WIND_DIRECTION_AVG_ENTITY, None)
            return self.async_create_entry(title="", data=merged)

        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_STORM_AZIMUTH, default=current.get(CONF_STORM_AZIMUTH, "")
                ): str,
                vol.Optional(
                    CONF_WIND_SPEED_ENTITY,
                    description={
                        "suggested_value": current.get(CONF_WIND_SPEED_ENTITY)
                    },
                ): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="sensor")
                ),
                vol.Optional(
                    CONF_WIND_SPEED_THRESHOLD,
                    default=current.get(CONF_WIND_SPEED_THRESHOLD, ""),
                ): str,
                vol.Optional(
                    CONF_WIND_DIRECTION_ENTITY,
                    description={
                        "suggested_value": current.get(CONF_WIND_DIRECTION_ENTITY)
                    },
                ): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="sensor")
                ),
                vol.Optional(
                    CONF_WIND_DIRECTION_AVG_ENTITY,
                    description={
                        "suggested_value": current.get(CONF_WIND_DIRECTION_AVG_ENTITY)
                    },
                ): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="sensor")
                ),
                vol.Optional(
                    CONF_WIND_AVG_MINUTES,
                    default=current.get(CONF_WIND_AVG_MINUTES, ""),
                ): str,
                vol.Optional(
                    CONF_STORM_TURN_MODE,
                    default=current.get(
                        CONF_STORM_TURN_MODE, STORM_TURN_MODE_WITH_WIND
                    ),
                ): vol.In(STORM_TURN_MODE_OPTIONS),
            }
        )
        return self.async_show_form(step_id="storm", data_schema=schema)

    async def async_step_antenna(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        current = self._current()

        if user_input is not None:
            return self.async_create_entry(title="", data={**current, **user_input})

        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_BEAMWIDTH, default=current.get(CONF_BEAMWIDTH, "")
                ): str,
                vol.Optional(
                    CONF_ANTENNA_GAIN, default=current.get(CONF_ANTENNA_GAIN, "")
                ): str,
            }
        )
        return self.async_show_form(step_id="antenna", data_schema=schema)

    async def async_step_presets(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        current = self._current()

        if user_input is not None:
            return self.async_create_entry(title="", data={**current, **user_input})

        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_PARK_AZIMUTH, default=current.get(CONF_PARK_AZIMUTH, "")
                ): str,
                vol.Optional(
                    CONF_FRIEND1_LABEL, default=current.get(CONF_FRIEND1_LABEL, "")
                ): str,
                vol.Optional(
                    CONF_FRIEND1_AZIMUTH,
                    default=current.get(CONF_FRIEND1_AZIMUTH, ""),
                ): str,
                vol.Optional(
                    CONF_FRIEND2_LABEL, default=current.get(CONF_FRIEND2_LABEL, "")
                ): str,
                vol.Optional(
                    CONF_FRIEND2_AZIMUTH,
                    default=current.get(CONF_FRIEND2_AZIMUTH, ""),
                ): str,
                vol.Optional(
                    CONF_DIR1_LABEL, default=current.get(CONF_DIR1_LABEL, "")
                ): str,
                vol.Optional(
                    CONF_DIR1_AZIMUTH, default=current.get(CONF_DIR1_AZIMUTH, "")
                ): str,
                vol.Optional(
                    CONF_DIR2_LABEL, default=current.get(CONF_DIR2_LABEL, "")
                ): str,
                vol.Optional(
                    CONF_DIR2_AZIMUTH, default=current.get(CONF_DIR2_AZIMUTH, "")
                ): str,
                vol.Optional(
                    CONF_DIR3_LABEL, default=current.get(CONF_DIR3_LABEL, "")
                ): str,
                vol.Optional(
                    CONF_DIR3_AZIMUTH, default=current.get(CONF_DIR3_AZIMUTH, "")
                ): str,
                vol.Optional(
                    CONF_DIR4_LABEL, default=current.get(CONF_DIR4_LABEL, "")
                ): str,
                vol.Optional(
                    CONF_DIR4_AZIMUTH, default=current.get(CONF_DIR4_AZIMUTH, "")
                ): str,
            }
        )
        return self.async_show_form(step_id="presets", data_schema=schema)
