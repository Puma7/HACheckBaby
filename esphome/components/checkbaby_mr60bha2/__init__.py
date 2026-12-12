"""ESPHome external component for CheckBaby MR60BHA2 60 GHz vital-movement radar."""

import math

import esphome.codegen as cg
from esphome.components import uart
import esphome.config_validation as cv
from esphome.const import CONF_ID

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
    return config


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
            cv.Optional(CONF_BED_DISTANCE_MAX_CM, default=120.0): cv.float_,
            cv.Optional(CONF_ENTER_DELAY, default="10s"): cv.positive_time_period_seconds,
            cv.Optional(CONF_LEAVE_DELAY, default="60s"): cv.positive_time_period_seconds,
            cv.Optional(CONF_PUBLISH_INTERVAL, default="2s"): cv.positive_time_period_milliseconds,
        }
    )
    .extend(cv.COMPONENT_SCHEMA)
    .extend(uart.UART_DEVICE_SCHEMA),
    validate_calibration,
)

FINAL_VALIDATE_SCHEMA = uart.final_validate_device_schema(
    "checkbaby_mr60bha2",
    require_tx=True,
    require_rx=True,
    baud_rate=115200,
    parity="NONE",
    stop_bits=1,
)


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
