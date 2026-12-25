"""Configuration loading and the rule that credentials never reach a log line."""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path

import pytest
import yaml

from checkbaby_engine import config as config_module
from checkbaby_engine.config import DEFAULTS, Config, ConfigError, Roi, load_config, mask_url, redact
from checkbaby_engine.signal import SignalConfig

ENGINE_DIR = Path(__file__).resolve().parent.parent
SECRET_URL = "rtsp://viewer:c4m-s3cr3t@192.168.1.20:554/stream2"
ENV = {"CHECKBABY_RTSP_URL": SECRET_URL, "CHECKBABY_MQTT_PASSWORD": "mqtt-s3cr3t"}


@pytest.fixture(autouse=True)
def no_addon_options(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(config_module, "ADDON_OPTIONS", tmp_path / "no-options.json")


def test_defaults_with_only_the_url_set() -> None:
    config = load_config(env={"CHECKBABY_RTSP_URL": "rtsp://cam/sub"})
    assert config.rtsp_url == "rtsp://cam/sub"
    assert (config.engine_id, config.fps, config.frame_width) == ("nursery", 8.0, 64)
    assert config.roi == Roi(0.0, 0.0, 1.0, 1.0)
    assert (config.mqtt.host, config.mqtt.port) == ("localhost", 1883)
    assert (config.mqtt.topic_prefix, config.mqtt.publish_interval_s) == ("checkbaby/engine", 2.0)
    assert config.signal == SignalConfig()
    assert (config.signal.band_low_hz, config.signal.band_high_hz) == (0.3, 1.5)
    assert 20.0 <= config.signal.window_s <= 30.0


def test_environment_values_are_converted() -> None:
    config = load_config(
        env={
            **ENV,
            "CHECKBABY_ENGINE_ID": "bed_2",
            "CHECKBABY_ROI_X": "0.25", "CHECKBABY_ROI_Y": "0.3", "CHECKBABY_ROI_W": "0.5", "CHECKBABY_ROI_H": "0.4",
            "CHECKBABY_FPS": "10",
            "CHECKBABY_MQTT_HOST": "broker", "CHECKBABY_MQTT_PORT": "8883", "CHECKBABY_MQTT_USERNAME": "cb",
            "CHECKBABY_TOPIC_PREFIX": "checkbaby/engine",
            "CHECKBABY_PERIODIC_CONFIDENCE": "0.35", "CHECKBABY_GRID": "6", "CHECKBABY_LOG_LEVEL": "debug",
        }
    )
    assert config.engine_id == "bed_2" and config.roi == Roi(0.25, 0.3, 0.5, 0.4) and config.fps == 10.0
    assert (config.mqtt.host, config.mqtt.port, config.mqtt.username) == ("broker", 8883, "cb")
    assert config.mqtt.password == "mqtt-s3cr3t" and config.mqtt.topic_prefix == "checkbaby/engine"
    assert config.signal.periodic_confidence == 0.35 and config.signal.grid == 6
    assert isinstance(config.signal.grid, int) and isinstance(config.mqtt.port, int)
    assert config.log_level == "DEBUG"


@pytest.mark.parametrize("suffix", [".yaml", ".json"])
def test_file_is_read_and_environment_wins(tmp_path: Path, suffix: str) -> None:
    data = {"rtsp_url": "rtsp://file/sub", "engine_id": "from_file", "fps": 6, "roi_w": 0.5, "mqtt_port": 1884}
    path = tmp_path / f"engine{suffix}"
    path.write_text(json.dumps(data) if suffix == ".json" else yaml.safe_dump(data))
    config = load_config(str(path), env={})
    assert (config.rtsp_url, config.engine_id, config.fps, config.roi.w, config.mqtt.port) == (
        "rtsp://file/sub", "from_file", 6.0, 0.5, 1884,
    )
    # The same file through $CHECKBABY_CONFIG, with one value overridden.
    config = load_config(env={"CHECKBABY_CONFIG": str(path), "CHECKBABY_ENGINE_ID": "from_env"})
    assert (config.engine_id, config.fps) == ("from_env", 6.0)


def test_addon_options_file_is_used_when_nothing_else_is_given(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    options = tmp_path / "options.json"
    options.write_text(json.dumps({"rtsp_url": "rtsp://addon/sub", "mqtt_host": "core-mosquitto"}))
    monkeypatch.setattr(config_module, "ADDON_OPTIONS", options)
    config = load_config(env={})
    assert (config.rtsp_url, config.mqtt.host) == ("rtsp://addon/sub", "core-mosquitto")


@pytest.mark.parametrize("url", ["rtsp://127.0.0.1:8554/sub", "rtsp://u:p@localhost/sub", "rtsp://[::1]:8554/sub",
    "rtsp://0.0.0.0:8554/sub", "rtsp://[::]:8554/sub", "rtsp://[0:0:0:0:0:0:0:1]:8554/sub", "rtsp://[::ffff:127.0.0.1]/sub",
    "rtsp://localhost.:8554/sub", "rtsp://2130706433:8554/sub", "RTSP://0x7f000001:8554/sub", "rtsp://0177.0.0.1/sub",
    "rtsp://127.1/sub",
])
def test_addon_options_may_not_point_at_the_addon_itself(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, url: str
) -> None:
    options = tmp_path / "options.json"
    options.write_text(json.dumps({"rtsp_url": url}))
    monkeypatch.setattr(config_module, "ADDON_OPTIONS", options)
    with pytest.raises(ConfigError, match="is the add-on itself"):
        load_config(env={})
    # Elsewhere the stream may well come from the same machine.
    own_file = tmp_path / "engine.json"
    own_file.write_text(json.dumps({"rtsp_url": url}))
    assert load_config(str(own_file), env={}).rtsp_url == url


@pytest.mark.parametrize(
    ("env", "message"),
    [
        ({}, "rtsp_url is required"),
        ({"CHECKBABY_ENGINE_ID": "a/b"}, "engine_id"),
        ({"CHECKBABY_ENGINE_ID": "a+#"}, "engine_id"),
        ({"CHECKBABY_ROI_X": "0.8", "CHECKBABY_ROI_W": "0.5"}, "roi"),
        ({"CHECKBABY_ROI_H": "0"}, "roi"),
        ({"CHECKBABY_ROI_Y": "-0.1"}, "roi"),
        ({"CHECKBABY_FPS": "2"}, "fps"),
        ({"CHECKBABY_FPS": "fast"}, "fps: expected float"),
        ({"CHECKBABY_MQTT_PORT": "70000"}, "mqtt_port"),
        ({"CHECKBABY_MQTT_PORT": "18.5"}, "mqtt_port: expected int"),
        ({"CHECKBABY_TOPIC_PREFIX": "checkbaby/#"}, "topic_prefix"),
        ({"CHECKBABY_TOPIC_PREFIX": "/checkbaby"}, "topic_prefix"),
        ({"CHECKBABY_TOPIC_PREFIX": "home/checkbaby"}, "topic_prefix"),
        ({"CHECKBABY_PUBLISH_INTERVAL_S": "5.01"}, "publish_interval_s"),
        ({"CHECKBABY_ENGINE_ID": "a" * 65}, "engine_id"),
        ({"CHECKBABY_MIN_AMPLITUDE": "NaN"}, "min_amplitude"),
        ({"CHECKBABY_MIN_AMPLITUDE": "0"}, "min_amplitude"),
        ({"CHECKBABY_MIN_AMPLITUDE": "0.1"}, "min_amplitude"),
        ({"CHECKBABY_PERIODIC_CONFIDENCE": "0.1"}, "periodic_confidence"),
        ({"CHECKBABY_PERIODIC_CONFIDENCE": "0.5"}, "periodic_confidence"),
        ({"CHECKBABY_FROZEN_AFTER_S": "12"}, "frozen_after_s must be below min_window_s"),
        ({"CHECKBABY_FROZEN_AFTER_S": "60"}, "frozen_after_s must be below min_window_s"),
        ({"CHECKBABY_ROI_WIDTH": "0.4"}, "unknown environment variables: CHECKBABY_ROI_WIDTH"),
        ({"CHECKBABY_ENGINE_IDS": "a", "CHECKBABY_": "b"}, "CHECKBABY_, CHECKBABY_ENGINE_IDS"),
        ({"CHECKBABY_MAX_BREATHING_MOTION": "101"}, "max_breathing_motion"),
        ({"CHECKBABY_BELOW_BAND_LOW_HZ": "0"}, "below_band_low_hz"),
        ({"CHECKBABY_BELOW_BAND_LOW_HZ": "0.5"}, "below_band_low_hz"),
        ({"CHECKBABY_DARK_LEVEL": "-1"}, "dark_level"),
        ({"CHECKBABY_STALE_AFTER_S": "30"}, "stale_after_s"),
        ({"CHECKBABY_MQTT_PORT": "Inf"}, "mqtt_port"),
        ({"CHECKBABY_BAND_LOW_HZ": "0.58", "CHECKBABY_BAND_HIGH_HZ": "0.62"}, "FFT bins"),
        ({"CHECKBABY_BAND_HIGH_HZ": "2.1"}, "band_high_hz"),
        ({"CHECKBABY_MIN_WINDOW_S": "40"}, "min_window_s"),
        ({"CHECKBABY_MIN_WINDOW_S": "5"}, "min_window_s"),
        ({"CHECKBABY_MIN_FPS": "2.5"}, "min_fps"),
        ({"CHECKBABY_LOG_LEVEL": "LOUD"}, "log_level"),
    ],
)
def test_invalid_settings_are_rejected(env: dict[str, str], message: str) -> None:
    base = {} if not env else {"CHECKBABY_RTSP_URL": "rtsp://cam/sub"}
    with pytest.raises(ConfigError, match=message):
        load_config(env={**base, **env})


def test_file_problems_are_reported(tmp_path: Path) -> None:
    typo = tmp_path / "typo.yaml"
    typo.write_text("rtsp_url: rtsp://cam/sub\nmqtt_pasword: hunter2\n")
    with pytest.raises(ConfigError, match="unknown config keys.*mqtt_pasword") as caught:
        load_config(str(typo), env={})
    assert "hunter2" not in str(caught.value)
    broken = tmp_path / "broken.yaml"
    broken.write_text("mqtt_password: [hunter2\n")
    with pytest.raises(ConfigError, match="cannot read config file") as caught:
        load_config(str(broken), env={})
    assert "hunter2" not in str(caught.value)
    with pytest.raises(ConfigError, match="cannot read config file"):
        load_config(str(tmp_path / "missing.yaml"), env={})
    listing = tmp_path / "list.yaml"
    listing.write_text("- a\n- b\n")
    with pytest.raises(ConfigError, match="mapping"):
        load_config(str(listing), env={})


@pytest.mark.parametrize("value", ["0123", "4711", "1.50", "no", "2026-12-22"])
@pytest.mark.parametrize("key", ["mqtt_password", "engine_id"])
def test_text_that_yaml_reads_as_something_else_is_rejected(tmp_path: Path, key: str, value: str) -> None:
    path = tmp_path / "engine.yaml"
    path.write_text(f"rtsp_url: rtsp://cam/sub\n{key}: {value}\n")
    with pytest.raises(ConfigError, match=f"{key}: expected text; put the value in quotes") as caught:
        load_config(str(path), env={})
    assert value not in str(caught.value)
    path.write_text(f"rtsp_url: rtsp://cam/sub\nmqtt_password: '{value}'\n")
    assert load_config(str(path), env={}).mqtt.password == value


def test_an_unknown_variable_does_not_show_its_value() -> None:
    with pytest.raises(ConfigError) as caught:
        load_config(env={"CHECKBABY_RTSP_URL": "rtsp://cam/sub", "CHECKBABY_MQTT_PASWORD": "hunter2"})
    assert "CHECKBABY_MQTT_PASWORD" in str(caught.value) and "hunter2" not in str(caught.value)
    # Variables of other programs, and those the image itself sets, are fine.
    load_config(env={"CHECKBABY_RTSP_URL": "rtsp://cam/sub", "CHECKBABY_RUN_AS_UID": "10001", "CHECKBAB": "x"})


def test_a_secret_in_the_wrong_field_is_not_echoed() -> None:
    with pytest.raises(ConfigError) as caught:
        load_config(env={"CHECKBABY_RTSP_URL": "rtsp://cam/sub", "CHECKBABY_MQTT_PORT": "hunter2"})
    assert "hunter2" not in str(caught.value)


# --- credentials --------------------------------------------------------------


@pytest.mark.parametrize(
    ("url", "masked"),
    [
        ("rtsp://viewer:c4m-s3cr3t@192.168.1.20:554/stream2", "rtsp://192.168.1.20:554/***"),
        ("rtsp://t0ken-only@cam.local/live", "rtsp://cam.local/***"),
        ("rtsp://viewer:p%40ss@[fe80::1]:554/live", "rtsp://[fe80::1]:554/***"),
        ("rtsp://cam.local:8554/nursery_sub", "rtsp://cam.local:8554/***"),
        ("rtsp://cam.local:8554", "rtsp://cam.local:8554"),
        # Cameras that take the credentials in the path or the query.
        ("rtsp://10.0.0.9:554/user=admin&password=hunter2&channel=1&stream=1.sdp?real_stream", "rtsp://10.0.0.9:554/***"),
        ("rtsp://10.0.0.9:554/user=admin_password=hunter2_channel=1_stream=1.sdp", "rtsp://10.0.0.9:554/***"),
        ("rtsps://192.168.1.1:7441/hunter2Alias?enableSrtp", "rtsps://192.168.1.1:7441/***"),
        ("rtsp://cam.local/live?user=admin&password=hunter2", "rtsp://cam.local/***"),
        ("rtsp://cam.local?password=hunter2", "rtsp://cam.local/***"),
        # Not clear where the address ends: a part of the password could pass for a host.
        ("rtsp://admin:p@ss/w:rd@cam.local/live", "rtsp://***"),
        ("rtsp://admin:1234?p@ss@cam.local/live", "rtsp://***"),
        ("rtsp://cam.local/user=admin&password=hunter2@home", "rtsp://***"),
        ("rtsp://admin:hunter2/live", "***"),
        ("u:hunter2@cam/live", "***"),
        ("synthetic://40", "synthetic://40"),
        ("", ""),
    ],
)
def test_mask_url_shows_only_the_address(url: str, masked: str) -> None:
    assert mask_url(url) == masked


@pytest.mark.parametrize(
    "url",
    [
        "rtsp://viewer:S3cret@cam/live?token=S3cret",
        "rtsp://S3cret@cam/live",
        "rtsp://viewer:S3cret%40x@cam/live",
        "rtsp://cam/user=admin&password=S3cret&channel=1&stream=1.sdp?real_stream",
        "rtsp://cam/user=admin_password=S3cret_channel=1_stream=1.sdp",
        "rtsps://192.168.1.1:7441/S3cret?enableSrtp",
        "rtsp://admin:p@ss/S3cret@cam/live",
        "S3cret",
    ],
)
def test_redact_removes_every_secret_of_a_url_from_other_text(url: str) -> None:
    rest = url.partition("://")[2]
    for text in (f"open '{url}' failed", f"could not find {rest}", f"no stream {rest.partition('/')[2]}", "bad S3cret"):
        assert "S3cret" not in redact(text, url)
    assert "S3cret@x" not in redact("401 for S3cret@x", url)
    assert redact("Connection refused", url) == "Connection refused"


@pytest.mark.parametrize(
    ("url", "said"),
    [
        ("rtsp://admin:123456/secret@cam.local/live", "admin / 123456/secret"),
        ("rtsp://admin:8888?p@ss@cam.local/live", "for 8888?p@ss"),
        ("rtsp://viewer:p%4012%2Fxy@cam.local/live", "viewer / p@12/xy"),
        ("rtsp://viewer:ab%3Acd%3Aef@cam.local/live", "pass ab:cd:ef"),
        ("rtsp://viewer:ab:cd@cam.local/live", "pass ab:cd"),
    ],
)
def test_redact_removes_a_password_with_separators_in_it(url: str, said: str) -> None:
    left = redact(f"401 {said}", url)
    for secret in ("admin", "viewer", "123456", "secret", "8888", "p@ss", "p@12", "12/xy", "ab:cd", "cd:ef"):
        assert secret not in left


@pytest.mark.parametrize("url", ["file:///etc/passwd", "/dev/video0", "concat:a|b", "cam.local/sub", "ftp://cam/sub"])
def test_only_streams_are_accepted(url: str) -> None:
    with pytest.raises(ConfigError, match="must begin with rtsp"):
        load_config(env={"CHECKBABY_RTSP_URL": url})


def test_the_scheme_may_be_in_capitals_and_spaces_around_the_address_are_dropped() -> None:
    assert load_config(env={"CHECKBABY_RTSP_URL": " RTSP://cam/sub\n"}).rtsp_url == "RTSP://cam/sub"


def test_redact_keeps_the_rest_of_the_message() -> None:
    url = "rtsp://viewer:c4m-s3cr3t@cam/live?token=abc123"
    text = f"[Errno 111] Connection refused: '{url}' (viewer, c4m-s3cr3t)"
    assert redact(text, url) == "[Errno 111] Connection refused: 'rtsp://cam/***' (***, ***)"


def test_config_never_shows_credentials() -> None:
    config = load_config(env={**ENV, "CHECKBABY_MQTT_USERNAME": "cb"})
    for text in (repr(config), str(config), repr(config.mqtt), config.describe(), f"{config}"):
        assert "c4m-s3cr3t" not in text and "mqtt-s3cr3t" not in text
    assert "source=rtsp://192.168.1.20:554/*** " in config.describe()
    assert "user=cb" in config.describe()
    # The values themselves are intact for the code that needs them.
    assert config.rtsp_url == SECRET_URL and config.mqtt.password == "mqtt-s3cr3t"


def test_startup_log_line_is_free_of_credentials(caplog: pytest.LogCaptureFixture) -> None:
    config = load_config(env=ENV)
    with caplog.at_level(logging.DEBUG):
        logging.getLogger("checkbaby_engine").info("starting: %s", config.describe())
        logging.getLogger("checkbaby_engine").debug("config: %r", config)
    assert "starting: engine_id=nursery" in caplog.text
    assert "c4m-s3cr3t" not in caplog.text and "mqtt-s3cr3t" not in caplog.text


# --- the packaging files agree with the loader --------------------------------


def test_addon_manifest_matches_the_loader() -> None:
    manifest = yaml.safe_load((ENGINE_DIR / "config.yaml").read_text())
    assert (manifest["name"], manifest["slug"]) == ("CheckBaby Vital Engine", "checkbaby_engine")
    assert manifest["arch"] and set(manifest["arch"]) <= {"amd64", "aarch64", "armv7", "armhf", "i386"}
    options, schema = manifest["options"], manifest["schema"]
    assert set(options) <= set(schema) <= set(DEFAULTS)
    assert {"rtsp_url", "engine_id", "roi_x", "roi_y", "roi_w", "roi_h", "fps"} <= set(options)
    assert {"mqtt_host", "mqtt_port", "mqtt_username", "mqtt_password"} <= set(options)
    assert schema["mqtt_password"].startswith("password")
    # Only the camera is missing from the defaults, and the engine says so.
    with pytest.raises(ConfigError, match="rtsp_url is required.*nursery_sub"):
        load_config_from(options)
    assert isinstance(load_config_from({**options, "rtsp_url": "rtsp://cam/sub"}), Config)


def test_addon_schema_allows_nothing_the_engine_refuses() -> None:
    schema = yaml.safe_load((ENGINE_DIR / "config.yaml").read_text())["schema"]
    # What a number may be at most depends on these two; the widest window allows the most.
    base = {"rtsp_url": "rtsp://cam/sub", "min_window_s": 60, "window_s": 60, "roi_w": 0.01, "roi_h": 0.01}
    refused = []
    for key, kind in schema.items():
        if key in ("window_s", "min_window_s") or (limits := re.match(r"(?:float|int)\((.+),(.+)\)", kind)) is None:
            continue
        for value in limits.groups():
            try:
                load_config_from({**base, key: value})
            except ConfigError:
                refused.append(f"{key}={value}")
    # The ends of the region and the grey level may touch the limit but not make sense there.
    assert refused == ["roi_x=1", "roi_y=1", "roi_w=0", "roi_h=0", "dark_level=255"]


def load_config_from(options: dict[str, object]) -> Config:
    return load_config(env={f"CHECKBABY_{key.upper()}": str(value) for key, value in options.items()})


def test_compose_example_uses_known_settings_and_no_inline_password() -> None:
    compose = yaml.safe_load((ENGINE_DIR / "compose.example.yaml").read_text())
    (service,) = compose["services"].values()
    env: dict[str, str] = service["environment"]
    assert env and all(key.removeprefix("CHECKBABY_").lower() in DEFAULTS for key in env)
    assert service["user"] == "10001:10001"  # root without capabilities could not change the user
    assert env["CHECKBABY_MQTT_PASSWORD"].startswith("${")  # taken from .env, not written down
    usable = {**env, "CHECKBABY_MQTT_PASSWORD": "x"}
    assert load_config(env=usable).roi == Roi(0.30, 0.35, 0.40, 0.30)


def test_requirements_name_the_runtime_dependencies() -> None:
    lines = (ENGINE_DIR / "requirements.txt").read_text().splitlines()
    names = {line.split(">=")[0].split("<")[0].strip().lower() for line in lines if line and not line.startswith("#")}
    assert names == {"numpy", "av", "paho-mqtt", "pyyaml"}
