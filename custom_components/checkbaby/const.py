"""Constants for the CheckBaby integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

from homeassistant.const import Platform

DOMAIN: Final = "checkbaby"

# Config entry data: the child.
CONF_CHILD_NAME: Final = "child_name"
CONF_BIRTH_DATE: Final = "birth_date"
CONF_ACKNOWLEDGED: Final = "acknowledged"

# Config entry options: who is told, and what else is connected.
CONF_NOTIFY_SERVICES: Final = "notify_services"
CONF_BABYSITTER_SERVICE: Final = "babysitter_service"
CONF_LOCAL_ALARM: Final = "local_alarm_entities"
CONF_HEARTBEAT_BUTTONS: Final = "heartbeat_buttons"
CONF_PUSH_IMAGE: Final = "push_image"
CONF_PUSH_CLIP: Final = "push_clip"
CONF_CRITICAL_TTS_SERVICES: Final = "critical_tts_services"
CONF_AI_ENTITIES: Final = "ai_task_entities"
CONF_DECISION_KEY: Final = "openrouter_key"
CONF_AI_CONSENT: Final = "ai_consent"
CONF_AI_BUDGET: Final = "ai_calls_per_hour"
CONF_VOX_PLAYER: Final = "vox_media_player"
CONF_TALK_ENTITY: Final = "talk_entity"
CONF_INTERNET_ENTITY: Final = "internet_entity"
CONF_SMOKE_ENTITIES: Final = "smoke_entities"
CONF_TOPIC_PREFIX: Final = "frigate_topic_prefix"
CONF_DASHBOARD_PATH: Final = "dashboard_path"

# Sub-entry data: one sleep place.
SUBENTRY_PLACE: Final = "sleep_place"
CONF_PLACE_NAME: Final = "name"
CONF_FRIGATE_CAMERA: Final = "frigate_camera"
CONF_CAMERA_ENTITY: Final = "camera_entity"
CONF_BED_ZONE: Final = "bed_zone"
CONF_PERSON_IS_CAREGIVER: Final = "person_is_caregiver"
CONF_PRESENCE_ENTITY: Final = "presence_entity"
CONF_DOOR_ENTITY: Final = "door_entity"
CONF_TEMPERATURE_ENTITY: Final = "temperature_entity"
CONF_HUMIDITY_ENTITY: Final = "humidity_entity"
CONF_BREATH_RATE_ENTITY: Final = "breath_rate_entity"
CONF_HEART_RATE_ENTITY: Final = "heart_rate_entity"
CONF_VITAL_STATUS_ENTITY: Final = "vital_status_entity"
CONF_VITAL_HEARTBEAT_ENTITY: Final = "vital_heartbeat_entity"
CONF_ENGINE_ID: Final = "engine_id"
CONF_AUDIO_URL: Final = "audio_stream_url"
CONF_CRY_ENTITY: Final = "cry_entity"
CONF_MOTION_ENTITY: Final = "motion_entity"
CONF_LEVEL_ENTITY: Final = "level_entity"
CONF_DISTANCE_ENTITY: Final = "distance_entity"
CONF_IN_BED_STATES: Final = "in_bed_states"
CONF_EMPTY_STATES: Final = "empty_states"
CONF_CAREGIVER_STATES: Final = "caregiver_states"
CONF_BED_DISTANCE_MIN: Final = "bed_distance_min_cm"
CONF_BED_DISTANCE_MAX: Final = "bed_distance_max_cm"
DEFAULT_BED_DISTANCE_MIN: Final = 20
DEFAULT_BED_DISTANCE_MAX: Final = 120

DEFAULT_TOPIC_PREFIX: Final = "frigate"
DEFAULT_ENGINE_PREFIX: Final = "checkbaby/engine"
# The parents' view; notifications open it unless another dashboard was chosen.
PANEL_PATH: Final = DOMAIN
DEFAULT_DASHBOARD_PATH: Final = f"/{PANEL_PATH}"
# What setups before the parents' view stored without anybody choosing it.
OLD_DASHBOARD_PATH: Final = "/lovelace"
# A view that hears nothing for longer than this says that it is out of date.
VIEW_KEEPALIVE: Final = timedelta(seconds=20)
DEFAULT_AI_BUDGET: Final = 30

TICK_SECONDS: Final = 2
HEARTBEAT_SECONDS: Final = 30
AI_TIMEOUT_SECONDS: Final = 20
SNOOZE_SECONDS: Final = 300
# A gap this long in the stored "last alive" time counts as an interruption.
INTERRUPTION_SECONDS: Final = 120

# Names of the watchdog sources.
SOURCE_MQTT: Final = "mqtt"
SOURCE_FRIGATE: Final = "frigate"
SOURCE_AUDIO: Final = "audio_level"
SOURCE_CAMERA: Final = "camera"
SOURCE_ENGINE: Final = "engine"
SOURCE_VITAL_SENSOR: Final = "vital_sensor"
SOURCE_DISTANCE_SENSOR: Final = "distance_sensor"
SOURCE_NOTIFY: Final = "notify"
SOURCE_PLACE: Final = "sleep_place"
SOURCE_CRY_SENSOR: Final = "cry_sensor"
SOURCE_LOCAL_ALARM: Final = "local_alarm"
SOURCE_DOOR: Final = "door_sensor"
SOURCE_SMOKE: Final = "smoke_sensor"
SOURCE_PRESENCE: Final = "presence_sensor"
SOURCE_MOTION: Final = "motion_sensor"
SOURCE_TEMPERATURE: Final = "temperature_sensor"
SOURCE_HUMIDITY: Final = "humidity_sensor"
SOURCE_INTERNET: Final = "internet_sensor"

VITAL_VIDEO: Final = "video"
VITAL_RADAR: Final = "radar"

ACTION_ACK: Final = "CHECKBABY_ACK"
ACTION_SNOOZE: Final = "CHECKBABY_SNOOZE"

PLATFORMS: Final[list[Platform]] = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.EVENT,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.TIME,
]
