"""Vital status, data source, qualification and firmware diagnostics."""

import esphome.codegen as cg
from esphome.components import text_sensor
import esphome.config_validation as cv
from esphome.const import ENTITY_CATEGORY_DIAGNOSTIC

from . import CONF_CHECKBABY_MR60BHA2_ID, CheckBabyMR60BHA2Component

DEPENDENCIES = ["checkbaby_mr60bha2"]

CONF_VITAL_STATUS = "vital_status"
CONF_FIRMWARE_VERSION = "firmware_version"
DIAGNOSTICS = ("source", "position_source", "quality", "research_record", "update_status")

CONFIG_SCHEMA = cv.Schema(
    {
        cv.GenerateID(CONF_CHECKBABY_MR60BHA2_ID): cv.use_id(CheckBabyMR60BHA2Component),
        cv.Optional(CONF_VITAL_STATUS): text_sensor.text_sensor_schema(
            icon="mdi:lungs",
        ),
        cv.Optional(CONF_FIRMWARE_VERSION): text_sensor.text_sensor_schema(
            icon="mdi:chip",
            entity_category=ENTITY_CATEGORY_DIAGNOSTIC,
        ),
        **{
            cv.Optional(key): text_sensor.text_sensor_schema(entity_category=ENTITY_CATEGORY_DIAGNOSTIC)
            for key in DIAGNOSTICS
        },
    }
)


async def to_code(config):
    hub = await cg.get_variable(config[CONF_CHECKBABY_MR60BHA2_ID])
    for key, setter in (
        (CONF_VITAL_STATUS, hub.set_vital_status_text_sensor),
        (CONF_FIRMWARE_VERSION, hub.set_firmware_version_text_sensor),
        *((key, getattr(hub, f"set_{key}_text_sensor")) for key in DIAGNOSTICS),
    ):
        if text_cfg := config.get(key):
            sens = await text_sensor.new_text_sensor(text_cfg)
            cg.add(setter(sens))
