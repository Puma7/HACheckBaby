"""Compatibility and validation of stored CheckBaby settings."""

import json
import math

import pytest

from custom_components.checkbaby.settings import Settings
from custom_components.checkbaby.types import Mode, Sensitivity, VitalFusion


def test_json_restore_preserves_valid_settings_and_known_legacy_fields() -> None:
    cfg = Settings(
        armed=True, privacy=True, mode=Mode.NAP, active_place="place", sensitivity=Sensitivity.HIGH,
        vital_fusion=VitalFusion.ANY, temp_min=20, temp_max=20, humidity_min=48, humidity_max=48,
    )
    saved = json.loads(json.dumps(cfg.to_dict()))
    assert Settings.restore_checked(saved, full_snapshot=True) == (cfg, set())
    cfg.validate()
    for legacy in (0, 1):
        restored, rejected = Settings.restore_checked({"armed": legacy, "on_duty": 5, "removed_key": "ignored"})
        assert not rejected
        assert restored.armed is bool(legacy)
        assert restored.on_duty == "5"


@pytest.mark.parametrize("bad", [0, 1, 0.0, "false", None, [], {}])
def test_damaged_privacy_or_ai_switch_cannot_enable_images(bad: object) -> None:
    cfg, rejected = Settings.restore_checked({"privacy": bad, "ai_enabled": bad, "armed": True})
    assert cfg.privacy and not cfg.ai_enabled and cfg.armed
    assert rejected == {"privacy", "ai_enabled"}
    with pytest.raises(ValueError):
        Settings(privacy=bad).validate()  # type: ignore[arg-type]


def test_incomplete_or_missing_settings_fail_closed() -> None:
    for bad in (None, {}, [], "unreadable"):
        cfg, rejected = Settings.restore_checked(bad)
        assert cfg.privacy and not cfg.ai_enabled and not cfg.armed
        assert rejected == {"privacy", "ai_enabled", "armed"}
    cfg, rejected = Settings.restore_checked({"armed": True}, full_snapshot=True)
    assert cfg.privacy and cfg.armed and not cfg.ai_enabled
    assert rejected == {"privacy", "ai_enabled"}
    cfg, rejected = Settings.restore_checked({"privacy": False}, full_snapshot=True)
    assert not cfg.privacy and not cfg.armed and not cfg.ai_enabled
    assert rejected == {"armed", "ai_enabled"}
    assert Settings.restore_checked({"armed": True}) == (Settings(armed=True), set())
    cfg, rejected = Settings.restore_checked({"active_place": ["wrong"]})
    assert cfg.privacy and rejected == {"active_place", "privacy"}


def test_invalid_fields_do_not_reset_unrelated_preferences() -> None:
    bad = {
        "temp_min": 22, "temp_max": 18, "noise_margin_db": "17", "cry_critical_s": True,
        "breathing_alert": 1.0, "armed": 1.0, "snooze_until": 10**400, "ai_interval_min": math.inf,
        "no_breathing_s": math.nan, "mode": "bad",
    }
    valid = {"privacy": True, "humidity_min": 40, "humidity_max": 55, "cry_warning_s": 18}
    cfg, rejected = Settings.restore_checked({**valid, **bad})
    assert rejected == set(bad)
    assert cfg == Settings(privacy=True, humidity_min=40, humidity_max=55, cry_warning_s=18)
    cfg.validate()


def test_a_schedule_without_length_is_replaced() -> None:
    cfg, rejected = Settings.restore_checked({"auto_arm": "schedule", "auto_arm_from": 600, "auto_arm_to": 600})
    assert (cfg.auto_arm.value, cfg.auto_arm_from, cfg.auto_arm_to) == ("schedule", 1140.0, 420.0)
    assert rejected == {"auto_arm_from", "auto_arm_to"}
    with pytest.raises(ValueError):
        Settings(auto_arm_from=60.0, auto_arm_to=60.0).validate()
