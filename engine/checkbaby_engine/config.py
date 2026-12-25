"""Configuration from a YAML/JSON file and environment variables.

File, environment and the Home Assistant add-on options all use the same flat
keys (see ``DEFAULTS``). Environment variables are the key in upper case with
the prefix ``CHECKBABY_`` and win over the file.
"""

from __future__ import annotations

import dataclasses
import ipaddress
import json
import math
import os
import re
import socket
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote

import yaml

from .signal import SignalConfig

ENV_PREFIX = "CHECKBABY_"
ADDON_OPTIONS = Path("/data/options.json")  # written by the Home Assistant Supervisor
RUN_AS_UID = ENV_PREFIX + "RUN_AS_UID"  # set in the image: the user to change to when started as root

_ADDRESS = re.compile(
    r"(?P<scheme>[a-z][a-z0-9+.-]*://)(?:(?P<user>[^/?#]*)@)?(?P<host>(?:[\w.-]+|\[[0-9a-f:.]+\])(?::[0-9]+)?)(?=[/?#]|$)",
    re.IGNORECASE,
)
# What the reader is made for, and the test pattern. FFmpeg would open files and more.
_SOURCES = ("rtsp://", "rtsps://", "http://", "https://", "synthetic://")
_SIGNAL_KEYS = tuple(f.name for f in dataclasses.fields(SignalConfig))

DEFAULTS: dict[str, str | int | float] = {
    "rtsp_url": "",
    "engine_id": "nursery",
    "roi_x": 0.0,
    "roi_y": 0.0,
    "roi_w": 1.0,
    "roi_h": 1.0,
    "fps": 8.0,
    "frame_width": 64,
    "mqtt_host": "localhost",
    "mqtt_port": 1883,
    "mqtt_username": "",
    "mqtt_password": "",
    "topic_prefix": "checkbaby/engine",
    "publish_interval_s": 2.0,
    "log_level": "INFO",
    **{key: getattr(SignalConfig(), key) for key in _SIGNAL_KEYS},
}


class ConfigError(ValueError):
    """The configuration is missing something or does not make sense."""


@dataclass(frozen=True)
class Roi:
    """Region of interest as fractions of the picture, origin top left."""

    x: float = 0.0
    y: float = 0.0
    w: float = 1.0
    h: float = 1.0


@dataclass(frozen=True)
class MqttConfig:
    host: str = "localhost"
    port: int = 1883
    username: str = ""
    password: str = field(default="", repr=False)
    topic_prefix: str = "checkbaby/engine"
    publish_interval_s: float = 2.0


@dataclass(frozen=True)
class Config:
    rtsp_url: str = field(repr=False)
    engine_id: str = "nursery"
    roi: Roi = Roi()
    fps: float = 8.0
    frame_width: int = 64
    mqtt: MqttConfig = MqttConfig()
    signal: SignalConfig = SignalConfig()
    log_level: str = "INFO"

    def describe(self) -> str:
        """One line for the start-up log, without credentials."""
        user = self.mqtt.username or "-"
        return (
            f"engine_id={self.engine_id} source={mask_url(self.rtsp_url)} roi={self.roi} "
            f"fps={self.fps:g} frame_width={self.frame_width} "
            f"mqtt={self.mqtt.host}:{self.mqtt.port} user={user} prefix={self.mqtt.topic_prefix}"
        )


def mask_url(url: str) -> str:
    """Scheme, host and port of a URL for logging; ``***`` stands for the rest.

    Cameras take passwords in the path and the query too, and some paths are
    secrets as a whole, so nothing but the address is shown. When it is not
    clear where the address ends (an ``@`` after the first ``/``), not even that.
    """
    found = _ADDRESS.match(url)
    if found is None:
        return "***" if url else ""
    rest = url[found.end() :]
    if "@" in rest:
        return f"{found['scheme']}***"
    return found["scheme"] + found["host"] + ("/***" if rest.strip("/") else rest)


def redact(text: str, url: str) -> str:
    """Remove the secrets of ``url`` from a text, such as an FFmpeg error that quotes it.

    Every part of the credentials, the path and the query counts as a secret,
    as it is written and decoded.
    """
    text = text.replace(url, mask_url(url))
    found = _ADDRESS.match(url)
    rest = url.partition("://")[2]
    secrets = [rest]
    if found is not None and "@" not in url[found.end() :]:
        secrets = [found["user"] or "", url[found.end() :]]
    # Whatever may be the password as a whole: a camera quotes it as it is, with
    # the separators in it. Where it ends is not clear with more than one "@".
    secrets += [rest[: at.start()].partition(":")[2] for at in re.finditer("@", rest)]
    secrets += [part for secret in secrets for part in re.split(r"[/?&;#=:@]", secret)]
    secrets += [unquote(secret) for secret in secrets]
    secrets += [part for secret in secrets for part in re.split(r"[/?&;#=:@]", secret)]
    secrets += [part for secret in secrets for part in secret.split("_")]
    # Long ones first: a short one may be part of them. One or two characters
    # say nothing on their own, and hiding them would garble every message.
    for secret in sorted(set(secrets), key=len, reverse=True):
        if len(secret) > 2:
            text = text.replace(secret, "***")
    return text


def load_config(path: str | None = None, env: Mapping[str, str] | None = None) -> Config:
    """Build the configuration from an optional file plus the environment."""
    environ = os.environ if env is None else env
    file_path = path or environ.get(ENV_PREFIX + "CONFIG")
    if file_path is None and os.path.isfile(ADDON_OPTIONS):
        file_path = str(ADDON_OPTIONS)
    known = {ENV_PREFIX + key.upper() for key in DEFAULTS} | {ENV_PREFIX + "CONFIG", RUN_AS_UID}
    unknown = sorted(name for name in environ if name.startswith(ENV_PREFIX) and name not in known)
    if unknown:
        raise ConfigError(f"unknown environment variables: {', '.join(unknown)}")
    raw: dict[str, object] = dict(DEFAULTS)
    if file_path:
        raw.update(_read_file(Path(file_path)))
    for key in DEFAULTS:
        if (value := environ.get(ENV_PREFIX + key.upper())) is not None:
            raw[key] = value
    values = {key: _coerce(key, raw[key]) for key in DEFAULTS}
    signal = SignalConfig(**{key: values[key] for key in _SIGNAL_KEYS})  # type: ignore[arg-type]
    config = Config(
        rtsp_url=str(values["rtsp_url"]).strip(),
        engine_id=str(values["engine_id"]),
        roi=Roi(*(float(values[key]) for key in ("roi_x", "roi_y", "roi_w", "roi_h"))),
        fps=float(values["fps"]),
        frame_width=int(values["frame_width"]),
        mqtt=MqttConfig(
            host=str(values["mqtt_host"]),
            port=int(values["mqtt_port"]),
            username=str(values["mqtt_username"]),
            password=str(values["mqtt_password"]),
            topic_prefix=str(values["topic_prefix"]),
            publish_interval_s=float(values["publish_interval_s"]),
        ),
        signal=signal,
        log_level=str(values["log_level"]).upper(),
    )
    _validate(config)
    address = _ADDRESS.match(config.rtsp_url)
    if file_path == str(ADDON_OPTIONS) and address and _is_this_machine(address["host"]):
        raise ConfigError("rtsp_url: inside the add-on, 127.0.0.1 is the add-on itself; use the host of the camera stream")
    return config


def _is_this_machine(host: str) -> bool:
    """Whether a host, with or without a port, is the one the engine runs on, however it is written."""
    name = host[1 : host.index("]")] if host.startswith("[") else host.partition(":")[0]
    if name.rstrip(".").lower() == "localhost":
        return True
    try:
        # The system also takes 0x7f000001, 2130706433 and 127.1 for an address.
        found = ipaddress.ip_address(name if ":" in name else socket.inet_aton(name))
    except (OSError, ValueError):
        return False
    if isinstance(found, ipaddress.IPv6Address) and found.ipv4_mapped is not None:
        found = found.ipv4_mapped
    return found.is_loopback or found.is_unspecified


def drop_root(env: Mapping[str, str] | None = None) -> None:
    """Change from root to the user the image names, for good.

    Does nothing without that setting or when the process is not root.
    Raises :class:`ConfigError` if it would have to go on as root.
    """
    value = (os.environ if env is None else env).get(RUN_AS_UID)
    if value is None or 0 not in os.getresuid():
        return
    # The highest 32-bit number stands for "no change" in the system calls.
    if re.fullmatch(r"[0-9]{1,10}", value) is None or not 0 < int(value) < 2**32 - 1:
        raise ConfigError(f"{RUN_AS_UID} must be the number of a user other than root")
    uid = int(value)
    try:
        os.setgroups([])
        os.setgid(uid)
        os.setuid(uid)
    except OSError as err:
        raise ConfigError(
            f"cannot change from root to user {uid} ({type(err).__name__}); start the container with --user {uid}:{uid}"
        ) from None
    if os.getgroups() or {*os.getresuid(), *os.getresgid()} != {uid}:
        raise ConfigError(f"still not user {uid} after giving up root")


def _read_file(path: Path) -> dict[str, object]:
    try:
        text = path.read_text(encoding="utf-8")
        data = json.loads(text) if path.suffix == ".json" else yaml.safe_load(text)
    except (OSError, ValueError, yaml.YAMLError) as err:
        # Only the error type: a parser message may quote the offending line.
        raise ConfigError(f"cannot read config file {path}: {type(err).__name__}") from None
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ConfigError(f"config file {path} must contain a mapping of keys to values")
    unknown = sorted(str(key) for key in data if key not in DEFAULTS)
    if unknown:
        raise ConfigError(f"unknown config keys in {path}: {', '.join(unknown)}")
    return {str(key): value for key, value in data.items() if value is not None}


def _coerce(key: str, value: object) -> str | int | float:
    """Convert a file or environment value to the type of the key's default."""
    kind = type(DEFAULTS[key])
    if kind is str:
        if not isinstance(value, str):
            # YAML turns 0123 into 83 and "no" into False: what was meant is lost.
            raise ConfigError(f"{key}: expected text; put the value in quotes")
        return value
    try:
        if isinstance(value, bool) or not isinstance(value, (str, int, float)):
            raise ValueError
        number = float(value)
        if not math.isfinite(number):
            raise ValueError
        if kind is int:
            if number != int(number):
                raise ValueError
            return int(number)
        return number
    except (ValueError, OverflowError):
        # The value itself is not shown: it could be a secret in the wrong field.
        raise ConfigError(f"{key}: expected {kind.__name__}") from None


def _validate(config: Config) -> None:
    def require(condition: bool, message: str) -> None:
        if not condition:
            raise ConfigError(message)

    roi, mqtt, signal = config.roi, config.mqtt, config.signal
    require(bool(config.rtsp_url), "rtsp_url is required: the camera sub-stream, e.g. rtsp://HOST:8554/nursery_sub")
    require(config.rtsp_url.lower().startswith(_SOURCES), f"rtsp_url must begin with {', '.join(_SOURCES)}")
    require(
        re.fullmatch(r"[A-Za-z0-9_-]{1,64}", config.engine_id) is not None,
        "engine_id may only contain letters, digits, '_' and '-'",
    )
    require(
        0.0 <= roi.x < 1.0 and 0.0 <= roi.y < 1.0 and roi.w > 0.0 and roi.h > 0.0,
        "roi must lie inside the picture and have a size",
    )
    require(
        roi.x + roi.w <= 1.0 + 1e-9 and roi.y + roi.h <= 1.0 + 1e-9,
        "roi must not reach beyond the picture (x + w <= 1, y + h <= 1)",
    )
    require(5.0 <= config.fps <= 30.0, "fps must be between 5 and 30")
    require(16 <= config.frame_width <= 320, "frame_width must be between 16 and 320")
    require(bool(mqtt.host), "mqtt_host is required")
    require(1 <= mqtt.port <= 65535, "mqtt_port must be between 1 and 65535")
    require(mqtt.topic_prefix == "checkbaby/engine", "topic_prefix must be checkbaby/engine for Home Assistant")
    require(0.5 <= mqtt.publish_interval_s <= 5.0, "publish_interval_s must be 0.5..5")
    require(
        config.log_level in ("DEBUG", "INFO", "WARNING", "ERROR"),
        "log_level must be DEBUG, INFO, WARNING or ERROR",
    )
    require(
        0.1 <= signal.band_low_hz < signal.band_high_hz <= 2.0,
        "band_low_hz must be below band_high_hz, both in 0.1..2 Hz",
    )
    require(
        signal.min_fps > 2.0 * signal.band_high_hz,
        "min_fps must be more than twice band_high_hz",
    )
    require(
        3.0 / signal.band_low_hz <= signal.min_window_s <= signal.window_s <= 60.0,
        "min_window_s must cover three of the slowest cycles and not exceed window_s (max 60 s)",
    )
    require(
        (signal.band_high_hz - signal.band_low_hz) * signal.min_window_s >= 3.0,
        "band_high_hz - band_low_hz must cover at least three FFT bins at min_window_s",
    )
    require(0.0 < signal.peak_halfwidth_hz < signal.band_high_hz - signal.band_low_hz, "invalid peak_halfwidth_hz")
    # Above the upper limits normal breathing in a picture of low contrast becomes
    # no_motion more often, below the lower ones a compressed still picture is
    # taken for a movement. See "Configuration" in README.md for the numbers.
    require(0.01 <= signal.min_amplitude <= 0.05, "min_amplitude must be 0.01..0.05")
    require(0.2 <= signal.periodic_confidence <= 0.4, "periodic_confidence must be 0.2..0.4")
    require(0.0 <= signal.gross_motion_threshold <= 100.0, "gross_motion_threshold must be 0..100")
    require(0.0 <= signal.max_breathing_motion <= 100.0, "max_breathing_motion must be 0..100")
    require(
        0.0 < signal.below_band_low_hz <= signal.band_low_hz,
        "below_band_low_hz must be above 0 and not exceed band_low_hz",
    )
    require(0.0 <= signal.dark_level < signal.saturated_level <= 255.0, "invalid dark_level or saturated_level")
    require(0.0 <= signal.max_saturated_fraction <= 1.0, "max_saturated_fraction must be 0..1")
    require(0.0 <= signal.min_contrast <= 100.0, "min_contrast must be 0..100")
    require(0.0 <= signal.max_noise <= 1.0, "max_noise must be 0..1")
    require(0.5 <= signal.stale_after_s <= 5.0, "stale_after_s must be 0.5..5")
    require(signal.grid >= 2, "grid must be at least 2")
    require(
        min(signal.max_gap_s, signal.stale_after_s, signal.frozen_after_s, signal.motion_lag_s) > 0.0,
        "max_gap_s, stale_after_s, frozen_after_s and motion_lag_s must be positive",
    )
    require(
        signal.frozen_after_s < signal.min_window_s,
        "frozen_after_s must be below min_window_s, or a frozen picture could be judged as no movement",
    )
