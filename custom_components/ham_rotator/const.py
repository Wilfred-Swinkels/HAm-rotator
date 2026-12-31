"""Constants for the HAm-rotator integration."""
from __future__ import annotations

DOMAIN = "ham_rotator"
DEFAULT_NAME = "HAm-rotator"

PLATFORMS = ["number", "sensor"]

CONF_ANTENNA_NAME = "antenna_name"
CONF_HOST = "host"
CONF_PORT = "port"
CONF_PROTOCOL = "protocol"
CONF_ELEVATION = "elevation"
CONF_CUSTOM_TEMPLATE = "custom_template"
CONF_CUSTOM_IS_UDP = "custom_is_udp"
CONF_QTH_LOCATOR = "qth_locator"
CONF_HOME_LATITUDE = "home_latitude"
CONF_HOME_LONGITUDE = "home_longitude"
CONF_STORM_AZIMUTH = "storm_azimuth"
CONF_WIND_SPEED_ENTITY = "wind_speed_entity"
CONF_WIND_SPEED_THRESHOLD = "wind_speed_threshold"
CONF_WIND_DIRECTION_ENTITY = "wind_direction_entity"
CONF_WIND_DIRECTION_AVG_ENTITY = "wind_direction_avg_entity"
CONF_STORM_TURN_MODE = "storm_turn_mode"
CONF_WIND_AVG_MINUTES = "wind_avg_minutes"

# Wind alarm based on a weather station. These only apply while a station is
# configured; without one the plain sensor + threshold options above are used.
CONF_WEATHER_STATION = "weather_station"
CONF_WIND_SENSOR = "wind_sensor"
CONF_WIND_SENSOR_KIND = "wind_sensor_kind"
CONF_WIND_UNIT = "wind_unit"
CONF_STATION_DIRECTION_ENTITY = "station_direction_entity"
CONF_WIND_AVERAGE_LIMIT = "wind_average_limit"
CONF_WIND_INSTANT_LIMIT = "wind_instant_limit"
CONF_WIND_WINDOW_MINUTES = "wind_window_minutes"
CONF_WIND_HOLD_MINUTES = "wind_hold_minutes"
CONF_WIND_TURN_MARGIN = "wind_turn_margin"

DEFAULT_WIND_AVERAGE_LIMIT_KMH = 25.0
DEFAULT_WIND_INSTANT_LIMIT_KMH = 45.0
DEFAULT_WIND_WINDOW_MINUTES = 10.0
DEFAULT_WIND_HOLD_MINUTES = 30.0
DEFAULT_WIND_TURN_MARGIN = 15.0
DEFAULT_WIND_DIRECTION_MINUTES = 10.0

STORM_TURN_MODE_WITH_WIND = "with_wind"
STORM_TURN_MODE_PERPENDICULAR = "perpendicular"

# unique_id suffix for the self-computed wind-direction-average sensor,
# with a user-chosen averaging window in minutes. Most weather station
# integrations already provide a 10-minute average, so this is for
# whatever other window the user wants instead.
WIND_AVG_SUFFIX = "wind_direction_avg"
CONF_BEAMWIDTH = "beamwidth"
CONF_ANTENNA_GAIN = "antenna_gain"
CONF_PARK_AZIMUTH = "park_azimuth"
CONF_FRIEND1_LABEL = "friend1_label"
CONF_FRIEND1_AZIMUTH = "friend1_azimuth"
CONF_FRIEND2_LABEL = "friend2_label"
CONF_FRIEND2_AZIMUTH = "friend2_azimuth"
CONF_DIR1_LABEL = "dir1_label"
CONF_DIR1_AZIMUTH = "dir1_azimuth"
CONF_DIR2_LABEL = "dir2_label"
CONF_DIR2_AZIMUTH = "dir2_azimuth"
CONF_DIR3_LABEL = "dir3_label"
CONF_DIR3_AZIMUTH = "dir3_azimuth"
CONF_DIR4_LABEL = "dir4_label"
CONF_DIR4_AZIMUTH = "dir4_azimuth"

# Button presets always shown on the card: (config key prefix, attribute
# prefix). "storm" and "park" keep their fixed translated label and only
# toggle between that label and blank; the rest show whatever free-text
# label the user configured.
PRESET_BUTTONS = ["storm", "park", "friend1", "friend2", "dir1", "dir2", "dir3", "dir4"]

# How long to keep actively polling PstRotator for its real position after
# the last detected change, before dropping back to idle. Idle polling still
# runs every second (not just on command) so a move made some other way --
# directly in PstRotator, from a different controller -- is picked up and
# reflected in HA quickly instead of only after the next commanded move.
POSITION_ACTIVE_POLL_INTERVAL = 0.5
POSITION_IDLE_POLL_INTERVAL = 1.0
POSITION_ACTIVE_TIMEOUT = 15.0

PROTOCOL_PSTROTATOR_UDP = "pstrotator_udp"
PROTOCOL_ROTCTLD = "rotctld"
PROTOCOL_CUSTOM = "custom"
PROTOCOL_YAESU_GS232 = "yaesu_gs232"

# PstRotator's own UDP input, e.g. <PST><AZIMUTH>123</AZIMUTH></PST> on
# port 12000 -- this is PstRotator's native/default remote-control input
# and needs no extra configuration inside PstRotator itself.
DEFAULT_PSTROTATOR_UDP_PORT = 12000
ROTCTLD_PORT = 4533
# Common default for rotor controllers (e.g. Green Heron, many DIY
# ethernet-to-serial bridges) that speak Yaesu GS-232(B) directly over TCP.
DEFAULT_YAESU_GS232_PORT = 4533

DEFAULT_CUSTOM_TEMPLATE = "{az:.1f}\n"

CARD_URL_BASE = "/ham_rotator_files"
CARD_FILENAME = "ham-rotator-card.js"
LAND_DATA_FILENAME = "land-110m.json"

INTEGRATION_VERSION = "2.6.0"
