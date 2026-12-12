"""Binary sensors (2D bed occupancy and gross motion) for CheckBaby MR60BHA2."""

import esphome.codegen as cg
from esphome.components import binary_sensor
import esphome.config_validation as cv
from esphome.const import DEVICE_CLASS_MOTION, DEVICE_CLASS_OCCUPANCY, ENTITY_CATEGORY_DIAGNOSTIC

from . import CONF_CHECKBABY_MR60BHA2_ID, CheckBabyMR60BHA2Component

DEPENDENCIES = ["checkbaby_mr60bha2"]

CONF_IN_BED = "in_bed"
CONF_MOTION = "motion"
CONF_CONFIG_REJECTED = "config_rejected"

CONFIG_SCHEMA = cv.Schema(
    {
        cv.GenerateID(CONF_CHECKBABY_MR60BHA2_ID): cv.use_id(CheckBabyMR60BHA2Component),
        cv.Optional(CONF_IN_BED): binary_sensor.binary_sensor_schema(
            device_class=DEVICE_CLASS_OCCUPANCY,
            icon="mdi:crib",
        ),
        cv.Optional(CONF_MOTION): binary_sensor.binary_sensor_schema(
            device_class=DEVICE_CLASS_MOTION,
            icon="mdi:motion-sensor",
        ),
        cv.Optional(CONF_CONFIG_REJECTED): binary_sensor.binary_sensor_schema(
            device_class="problem",
            entity_category=ENTITY_CATEGORY_DIAGNOSTIC,
        ),
    }
)


async def to_code(config):
    hub = await cg.get_variable(config[CONF_CHECKBABY_MR60BHA2_ID])
    if in_bed_cfg := config.get(CONF_IN_BED):
        sens = await binary_sensor.new_binary_sensor(in_bed_cfg)
        cg.add(hub.set_in_bed_binary_sensor(sens))
    if motion_cfg := config.get(CONF_MOTION):
        sens = await binary_sensor.new_binary_sensor(motion_cfg)
        cg.add(hub.set_motion_binary_sensor(sens))
    if rejected_cfg := config.get(CONF_CONFIG_REJECTED):
        sens = await binary_sensor.new_binary_sensor(rejected_cfg)
        cg.add(hub.set_config_rejected_binary_sensor(sens))
