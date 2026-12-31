"""Constants for the DoHome Light integration."""

DOMAIN = "dohome_light"

MANUFACTURER = "DoHome"

DEFAULT_NAME = "DoHome Light"
DEFAULT_PORT = 6091
DEFAULT_TIMEOUT = 1.0
# The first answer of a Wi-Fi bulb that was idle can take over a second.
PING_TIMEOUT = 3.0
# Delay before reading the bulb back after a command: the state has to be
# published immediately, but brightness and colour settle a moment later.
READBACK_DELAY = 0.4

# How often the bulb state is polled, in seconds.
DEFAULT_SCAN_INTERVAL = 30
MIN_SCAN_INTERVAL = 5
MAX_SCAN_INTERVAL = 600

# Protocol colour value range: 0..5000.
MAX_COLOR_VAL = 5000

# Colour temperature range of the WYRGB bulbs.
DEFAULT_MIN_KELVIN = 2700
DEFAULT_MAX_KELVIN = 6500

CONF_HOST = "host"
CONF_PORT = "port"
CONF_SID = "sid"
CONF_NAME = "name"
CONF_SCAN_INTERVAL = "scan_interval"
