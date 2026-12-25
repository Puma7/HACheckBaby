"""ESPHome external component for CheckBaby MR60BHA2 60 GHz vital-movement radar."""

import logging
import math

import esphome.codegen as cg
from esphome.components import uart
from esphome.components.safe_mode import SafeModeComponent
import esphome.config_validation as cv
from esphome.const import CONF_ID
import esphome.final_validate as fv

_LOGGER = logging.getLogger(__name__)

DEPENDENCIES = ["uart"]
AUTO_LOAD = ["binary_sensor", "sensor", "text_sensor"]
MULTI_CONF = True

CONF_CHECKBABY_MR60BHA2_ID = "checkbaby_mr60bha2_id"
CONF_PROFILE = "profile"
CONF_USE_2D_ZONE = "use_2d_zone"
CONF_BED_X_MIN_CM = "bed_x_min_cm"
CONF_BED_X_MAX_CM = "bed_x_max_cm"
CONF_BED_Y_MIN_CM = "bed_y_min_cm"
CONF_BED_Y_MAX_CM = "bed_y_max_cm"
CONF_BED_YAW_DEG = "bed_yaw_deg"
CONF_BED_DISTANCE_MIN_CM = "bed_distance_min_cm"
CONF_BED_DISTANCE_MAX_CM = "bed_distance_max_cm"
CONF_ENTER_DELAY = "enter_delay"
CONF_LEAVE_DELAY = "leave_delay"
CONF_PUBLISH_INTERVAL = "publish_interval"
CONF_UPDATE_GUARD = "update_guard"
CONF_SAFE_MODE_ID = "safe_mode_id"
CONF_MIN_UPTIME = "min_uptime"
CONF_DEADLINE = "deadline"
CONF_MIN_RADAR_FRAMES = "min_radar_frames"
CONF_API_HOLD = "api_hold"

checkbaby_mr60bha2_ns = cg.esphome_ns.namespace("checkbaby_mr60bha2")
CheckBabyMR60BHA2Component = checkbaby_mr60bha2_ns.class_(
    "CheckBabyMR60BHA2Component", cg.Component, uart.UARTDevice
)


def validate_calibration(config):
    """Reject invalid geometry before writing a firmware image."""
    for lower, upper in (
        (CONF_BED_X_MIN_CM, CONF_BED_X_MAX_CM),
        (CONF_BED_Y_MIN_CM, CONF_BED_Y_MAX_CM),
        (CONF_BED_DISTANCE_MIN_CM, CONF_BED_DISTANCE_MAX_CM),
    ):
        lo, hi = config[lower], config[upper]
        if not (math.isfinite(lo) and math.isfinite(hi) and lo < hi):
            raise cv.Invalid(f"Expected finite bounds with {lower} < {upper}", path=[lower])
        if lower != CONF_BED_X_MIN_CM and lo < 0:
            raise cv.Invalid(f"{lower} cannot be negative", path=[lower])
    if not math.isfinite(config[CONF_BED_YAW_DEG]):
        raise cv.Invalid("Expected a finite yaw", path=[CONF_BED_YAW_DEG])
    if not 500 <= config[CONF_PUBLISH_INTERVAL].total_milliseconds <= 3000:
        raise cv.Invalid("Use a publish interval of 500 ms to 3 s", path=[CONF_PUBLISH_INTERVAL])
    far_corner = math.hypot(
        max(abs(config[CONF_BED_X_MIN_CM]), abs(config[CONF_BED_X_MAX_CM])), config[CONF_BED_Y_MAX_CM]
    )
    if config[CONF_USE_2D_ZONE] and config[CONF_BED_DISTANCE_MAX_CM] < far_corner:
        _LOGGER.warning(
            "%s is %.0f cm, but a corner of the bed zone is %.0f cm away: "
            "a target there counts as outside while only its range is known",
            CONF_BED_DISTANCE_MAX_CM,
            config[CONF_BED_DISTANCE_MAX_CM],
            far_corner,
        )
    return config


def validate_update_guard(config):
    """The deadline must leave room for the uptime and the Home Assistant hold."""
    min_uptime = config[CONF_MIN_UPTIME].total_milliseconds
    api_hold = config[CONF_API_HOLD].total_milliseconds
    if config[CONF_DEADLINE].total_milliseconds < min_uptime + api_hold + 60_000:
        raise cv.Invalid(
            "deadline must be at least one minute longer than min_uptime plus api_hold", path=[CONF_DEADLINE]
        )
    return config


UPDATE_GUARD_SCHEMA = cv.All(
    cv.Schema(
        {
            cv.GenerateID(CONF_SAFE_MODE_ID): cv.use_id(SafeModeComponent),
            cv.Optional(CONF_MIN_UPTIME, default="60s"): cv.All(
                cv.positive_time_period_milliseconds, cv.Range(min=cv.TimePeriod(seconds=30))
            ),
            cv.Optional(CONF_API_HOLD, default="30s"): cv.All(
                cv.positive_time_period_milliseconds, cv.Range(min=cv.TimePeriod(seconds=10))
            ),
            cv.Optional(CONF_MIN_RADAR_FRAMES, default=20): cv.int_range(min=1, max=100000),
            cv.Optional(CONF_DEADLINE, default="10min"): cv.All(
                cv.positive_time_period_milliseconds, cv.Range(max=cv.TimePeriod(minutes=60))
            ),
        }
    ),
    validate_update_guard,
)


CONFIG_SCHEMA = cv.All(
    cv.Schema(
        {
            cv.GenerateID(): cv.declare_id(CheckBabyMR60BHA2Component),
            cv.Optional(CONF_PROFILE, default="infant"): cv.one_of("infant", "adult", lower=True),
            cv.Optional(CONF_USE_2D_ZONE, default=True): cv.boolean,
            cv.Optional(CONF_BED_X_MIN_CM, default=-45.0): cv.float_,
            cv.Optional(CONF_BED_X_MAX_CM, default=45.0): cv.float_,
            cv.Optional(CONF_BED_Y_MIN_CM, default=25.0): cv.float_,
            cv.Optional(CONF_BED_Y_MAX_CM, default=120.0): cv.float_,
            cv.Optional(CONF_BED_YAW_DEG, default=0.0): cv.float_range(min=-90.0, max=90.0),
            cv.Optional(CONF_BED_DISTANCE_MIN_CM, default=25.0): cv.float_,
            cv.Optional(CONF_BED_DISTANCE_MAX_CM, default=130.0): cv.float_,
            cv.Optional(CONF_ENTER_DELAY, default="10s"): cv.positive_time_period_seconds,
            cv.Optional(CONF_LEAVE_DELAY, default="60s"): cv.positive_time_period_seconds,
            cv.Optional(CONF_PUBLISH_INTERVAL, default="2s"): cv.positive_time_period_milliseconds,
            cv.Optional(CONF_UPDATE_GUARD): UPDATE_GUARD_SCHEMA,
        }
    )
    .extend(cv.COMPONENT_SCHEMA)
    .extend(uart.UART_DEVICE_SCHEMA),
    validate_calibration,
)

_UART_FINAL_VALIDATE = uart.final_validate_device_schema(
    "checkbaby_mr60bha2",
    require_tx=True,
    require_rx=True,
    baud_rate=115200,
    parity="NONE",
    stop_bits=1,
)


def _final_validate_update_guard(config):
    """Refuse a guard that cannot hold back a bad image.

    The guard only works when the bootloader can roll back, nothing else
    confirms the image first, and an orderly restart does not count as success.
    """
    guard = config.get(CONF_UPDATE_GUARD)
    if guard is None:
        return config
    full = fv.full_config.get()
    if sum(CONF_UPDATE_GUARD in hub for hub in full["checkbaby_mr60bha2"]) > 1:
        # There is one image: the second guard could undo what the first has confirmed.
        raise cv.Invalid("Only one radar hub can have an update_guard", path=[CONF_UPDATE_GUARD])
    for component in ("ota", "api", "safe_mode"):
        if component not in full:
            raise cv.Invalid(f"update_guard needs the '{component}' component", path=[CONF_UPDATE_GUARD])
    advanced = full.get("esp32", {}).get("framework", {}).get("advanced", {})
    if not advanced.get("enable_ota_rollback", False):
        raise cv.Invalid(
            "update_guard needs esp32: framework: advanced: enable_ota_rollback: true", path=[CONF_UPDATE_GUARD]
        )
    safe_mode = full["safe_mode"]
    if safe_mode.get("disabled", False):
        raise cv.Invalid("update_guard needs safe_mode enabled", path=[CONF_UPDATE_GUARD])
    if safe_mode.get("boot_is_good_on_shutdown", True):
        raise cv.Invalid(
            "update_guard needs safe_mode: boot_is_good_on_shutdown: false, otherwise a restart keeps a bad image",
            path=[CONF_UPDATE_GUARD],
        )
    # The guard looks once per publish_interval and gives the log two seconds before it rolls back.
    needed = guard[CONF_DEADLINE].total_milliseconds + config[CONF_PUBLISH_INTERVAL].total_milliseconds + 10_000
    if safe_mode["boot_is_good_after"].total_milliseconds < needed:
        raise cv.Invalid(
            "safe_mode: boot_is_good_after must be longer than the update_guard deadline by publish_interval "
            f"and 10 s (at least {needed / 1000:g} s), otherwise safe_mode keeps a bad image first",
            path=[CONF_UPDATE_GUARD, CONF_DEADLINE],
        )
    return config


def FINAL_VALIDATE_SCHEMA(config):
    config = _UART_FINAL_VALIDATE(config)
    return _final_validate_update_guard(config)


async def to_code(config):
    var = cg.new_Pvariable(config[CONF_ID])
    await cg.register_component(var, config)
    await uart.register_uart_device(var, config)
    cg.add(var.set_profile_infant(config[CONF_PROFILE] == "infant"))
    cg.add(var.set_use_2d_zone(config[CONF_USE_2D_ZONE]))
    cg.add(var.set_bed_x_min_cm(config[CONF_BED_X_MIN_CM]))
    cg.add(var.set_bed_x_max_cm(config[CONF_BED_X_MAX_CM]))
    cg.add(var.set_bed_y_min_cm(config[CONF_BED_Y_MIN_CM]))
    cg.add(var.set_bed_y_max_cm(config[CONF_BED_Y_MAX_CM]))
    cg.add(var.set_bed_yaw_deg(config[CONF_BED_YAW_DEG]))
    cg.add(var.set_bed_distance_min_cm(config[CONF_BED_DISTANCE_MIN_CM]))
    cg.add(var.set_bed_distance_max_cm(config[CONF_BED_DISTANCE_MAX_CM]))
    cg.add(var.set_enter_delay_s(config[CONF_ENTER_DELAY].total_seconds))
    cg.add(var.set_leave_delay_s(config[CONF_LEAVE_DELAY].total_seconds))
    cg.add(var.set_publish_interval_ms(config[CONF_PUBLISH_INTERVAL].total_milliseconds))
    if guard := config.get(CONF_UPDATE_GUARD):
        cg.add_define("USE_CHECKBABY_UPDATE_GUARD")
        safe_mode = await cg.get_variable(guard[CONF_SAFE_MODE_ID])
        cg.add(
            var.set_update_guard(
                safe_mode,
                guard[CONF_MIN_UPTIME].total_milliseconds,
                guard[CONF_DEADLINE].total_milliseconds,
                guard[CONF_MIN_RADAR_FRAMES],
                guard[CONF_API_HOLD].total_milliseconds,
            )
        )
