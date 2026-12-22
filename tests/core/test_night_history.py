"""The record of earlier nights for the morning report."""

from __future__ import annotations

from typing import Any

from custom_components.checkbaby.night_history import MAX_NIGHTS, MAX_STEP_S, MIN_SECONDS, NightHistory
from custom_components.checkbaby.report import morning_report_text

DAY = 86400.0


def _night(history: NightHistory, night: float, breath: float | None, heart: float | None, **kw: Any) -> dict[str, Any]:
    for second in range(int(MIN_SECONDS) + 1):
        history.sample(night, night + second, breath, heart)
    values = {"coughs": 0, "slept_s": 36000.0, "wakeups": 1} | kw
    return history.close(night, **values)


def test_rates_are_averaged_only_with_enough_readings() -> None:
    history = NightHistory()
    history.sample(0.0, 0.0, 30.0, 120.0)
    assert history.means(0.0) == (None, None)
    assert history.means(DAY) == (None, None)
    # Readings every 2 s: 300 of them make ten minutes. Half at 30, half at 34.
    for tick in range(1, 301):
        history.sample(0.0, tick * 2.0, 30.0 if tick <= 150 else 34.0, None)
    assert history.means(0.0) == (32.0, None)


def test_readings_count_for_their_time_not_their_number() -> None:
    history = NightHistory()
    # A burst of refreshes in the same second adds no time.
    for _ in range(1000):
        history.sample(0.0, 0.0, 30.0, 110.0)
    assert history.means(0.0) == (None, None)
    # A long gap (Home Assistant down) counts for at most MAX_STEP_S.
    history.sample(0.0, 5000.0, 30.0, 110.0)
    assert history._breath.seconds == MAX_STEP_S
    # A clock going back adds nothing.
    history.sample(0.0, 4000.0, 30.0, 110.0)
    assert history._breath.seconds == MAX_STEP_S


def test_a_closed_night_takes_no_more_readings() -> None:
    history = NightHistory()
    _night(history, 0.0, 30.0, 110.0)
    frozen = history.means(0.0)
    for second in range(2000):
        history.sample(0.0, 1000.0 + second, 60.0, 200.0)
    assert history.means(0.0) == frozen


def test_first_nights_have_no_average_and_no_flag() -> None:
    history = NightHistory()
    trend = _night(history, 0.0, 30.0, 120.0, coughs=2)
    assert trend == {
        "nights": 0, "coughs": 2, "coughs_mean": None,
        "breath_rate": 30.0, "breath_rate_mean": None, "breath_rate_high": False,
        "heart_rate": 120.0, "heart_rate_mean": None, "heart_rate_high": False,
    }  # fmt: skip
    assert history.closed(0.0)
    assert not history.closed(DAY)


def test_a_night_clearly_above_the_own_average_is_flagged() -> None:
    history = NightHistory()
    for day in range(3):
        _night(history, day * DAY, 30.0, 110.0, coughs=day)
    # A night with no sleep recorded does not count for the average.
    _night(history, 3 * DAY, None, None, coughs=0, slept_s=0)
    trend = _night(history, 4 * DAY, 38.0, 126.0, coughs=9)
    assert trend["nights"] == 3
    assert trend["coughs_mean"] == 1.0
    assert (trend["breath_rate_mean"], trend["breath_rate_high"]) == (30.0, True)
    assert (trend["heart_rate_mean"], trend["heart_rate_high"]) == (110.0, True)

    calm = _night(history, 5 * DAY, 32.0, 120.0)
    assert not calm["breath_rate_high"]
    assert not calm["heart_rate_high"]


def test_history_is_bounded_and_survives_a_restart() -> None:
    history = NightHistory()
    for day in range(MAX_NIGHTS + 5):
        _night(history, day * DAY, 30.0, None)
    history.sample(99 * DAY, 99 * DAY, 31.0, 100.0)
    assert len(history.nights) == MAX_NIGHTS

    restored = NightHistory()
    restored.restore(history.to_dict())
    assert restored.nights == history.nights
    # The time of the last reading is not stored: the first one after a restart adds nothing.
    for second in range(int(MIN_SECONDS) + 1):
        restored.sample(99 * DAY, 99 * DAY + 1000 + second, 31.0, 100.0)
    assert restored.means(99 * DAY) == (31.0, 100.0)


def test_broken_stored_data_is_dropped() -> None:
    history = NightHistory()
    history.restore(None)
    history.restore({"nights": None})
    assert history.nights == []
    history.restore({"nights": [{"coughs": 1}, {"night": 5.0, "breath_rate": "31.5"}], "breath": "x"})
    assert history.nights == [
        {
            "night": 5.0, "coughs": 0, "slept_s": 0, "wakeups": 0, "breath_rate": 31.5, "heart_rate": None,
            "cried_s": None, "longest_s": None,
        }
    ]
    assert history.means(5.0) == (None, None)


REPORT = {"slept_seconds": 36000, "wakeups": 1, "cried_seconds": 0, "longest_stretch_seconds": 18000, "coughs": 0}


def _trend(**changes: Any) -> dict[str, Any]:
    base = {
        "nights": 7, "coughs": 0, "coughs_mean": None,
        "breath_rate": None, "breath_rate_mean": None, "breath_rate_high": False,
        "heart_rate": None, "heart_rate_mean": None, "heart_rate_high": False,
    }  # fmt: skip
    return base | changes


def test_morning_report_text() -> None:
    plain = morning_report_text("en", "Mia", REPORT, _trend())
    assert plain.startswith("Good morning. Mia")
    assert "average" not in plain

    coughs = morning_report_text("de", "Mia", REPORT | {"coughs": 5}, _trend(coughs=5, coughs_mean=1.4))
    assert "5-mal Husten" in coughs
    assert "7 Nächten davor im Schnitt 1.4-mal" in coughs
    quiet = morning_report_text("de", "Mia", REPORT, _trend(coughs_mean=2.0))
    assert "0-mal Husten" in quiet

    new = morning_report_text("en", "Mia", REPORT, _trend(breath_rate=30.0))
    assert "too few nights" in new
    high = morning_report_text(
        "en", "Mia", REPORT, _trend(heart_rate=130.0, heart_rate_mean=110.0, heart_rate_high=True)
    )
    assert "own average 110.0" in high
    assert "not a medical device" in high


T0 = 1_800_000_000.0


def test_reported_night_survives_a_restart_and_old_data_counts_as_reported() -> None:
    history = NightHistory()
    history.close(T0, coughs=0, slept_s=3600, wakeups=0)
    history.reported = T0 + DAY
    restored = NightHistory()
    restored.restore(history.to_dict())
    assert restored.reported == T0 + DAY

    legacy = history.to_dict()
    del legacy["reported"]
    restored = NightHistory()
    restored.restore(legacy)
    assert restored.reported == T0  # recorded meant reported before
    empty = NightHistory()
    empty.restore({"nights": [], "reported": "x"})
    assert empty.reported is None


def test_preview_does_not_record() -> None:
    history = NightHistory()
    trend = history.preview(T0, coughs=2, slept_s=3600, wakeups=1)
    assert trend["coughs"] == 2 and history.nights == [] and not history.closed(T0)
