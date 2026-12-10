"""Vital status text sensor (periodic / gross_motion / no_motion / bed_empty / unusable)."""

import esphome.codegen as cg
from esphome.components import text_sensor
import esphome.config_validation as cv

from . import CONF_CHECKBABY_MR60BHA2_ID, CheckBabyMR60BHA2Component

DEPENDENCIES = ["checkbaby_mr60bha2"]

CONF_VITAL_STATUS = "vital_status"

CONFIG_SCHEMA = cv.Schema(
    {
        cv.GenerateID(CONF_CHECKBABY_MR60BHA2_ID): cv.use_id(CheckBabyMR60BHA2Component),
        cv.Optional(CONF_VITAL_STATUS): text_sensor.text_sensor_schema(
            icon="mdi:lungs",
        ),
    }
)


async def to_code(config):
    hub = await cg.get_variable(config[CONF_CHECKBABY_MR60BHA2_ID])
    if status_cfg := config.get(CONF_VITAL_STATUS):
        sens = await text_sensor.new_text_sensor(status_cfg)
        cg.add(hub.set_vital_status_text_sensor(sens))
