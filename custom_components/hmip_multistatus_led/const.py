"""Shared configuration for Homematic Multi-Status LED."""

DOMAIN = "hmip_multistatus_led"
HMIP_DOMAIN = "homematicip_local"
TARGET = "target_led"
TARGET_UID = "target_unique_id"
TEST_ONLY = "test_only"
INTERVAL = "interval"
BRIGHTNESS = "brightness"
BLINK_SINGLE = "blink_single"
RESET_BETWEEN_COLORS = "reset_between_colors"
NATIVE_TIMER = "native_timer"
DUTY_SENSORS = "duty_sensors"
DUTY_LIMIT = "duty_limit"

# Fixed palette; order also defines the rotation order. Magenta is Homematic violet.
COLORS = {
    "red": (255, 0, 0),
    "green": (0, 255, 0),
    "blue": (0, 0, 255),
    "yellow": (255, 255, 0),
    "violet": (255, 0, 255),
    "cyan": (0, 255, 255),
    "white": (255, 255, 255),
}
HS_COLORS = {
    "red": (0.0, 100.0),
    "green": (120.0, 100.0),
    "blue": (240.0, 100.0),
    "yellow": (60.0, 100.0),
    "violet": (300.0, 100.0),
    "cyan": (180.0, 100.0),
    "white": (0.0, 0.0),
}
DEFAULT_INTERVAL = 10
MIN_INTERVAL = 1
SLOW_INTERVAL = 5
DEFAULT_BRIGHTNESS = 35
DEFAULT_DUTY_LIMIT = 70
GLOBAL_GAP = 5.0
FAST_GAP = 1.0
TEST_COOLDOWN = 60.0
TIMER_SERVICE = "light_set_on_time"
RETRY_DELAY = 60.0
TEST_TIMEOUT = 12.0
FULL_TEST_TIMEOUT = 24.0
TEST_INTERVAL = 1.0
COLOR_MODES = {"hs", "rgb", "rgbw", "rgbww", "xy"}
UNAVAILABLE_STATES = {"unknown", "unavailable"}
