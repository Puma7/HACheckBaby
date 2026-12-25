"""The last nights in the view, as a table and on paper."""

from __future__ import annotations

from datetime import date, timedelta

from custom_components.checkbaby.nights import Night, nights_csv, nights_report, nights_view

TODAY = date(2026, 12, 22)


def _night(days_ago: int, hours: float = 9.0, *, wakeups: int = 2, cried_min: float | None = 12, running: bool = False) -> Night:
    cried = None if cried_min is None else cried_min * 60
    longest = None if cried_min is None else hours * 1800
    return Night(TODAY - timedelta(days=days_ago), hours * 3600, wakeups, 0, cried, longest, running)


def test_a_night_reads_like_a_sentence() -> None:
    view = nights_view("de", [_night(1), _night(0, 3.5, running=True)])
    assert view["nights"] == [
        {"evening": "2026-12-21", "slept_s": 32400, "text": "9 Std. 0 Min. geschlafen, 2× aufgewacht, 12 Min. geweint"},
        {
            "evening": "2026-12-22",
            "slept_s": 12600,
            "text": "3 Std. 30 Min. geschlafen, 2× aufgewacht, 12 Min. geweint, bisher",
        },
    ]
    # In the evening, before the child sleeps, the last one shown is the night before.
    assert len(nights_view("de", [_night(1), _night(0, 0.0, running=True)])["nights"]) == 1
    # Two nights are no average, and the running one does not count.
    assert view["summary"] == ["Für einen Durchschnitt braucht es 3 aufgezeichnete Nächte in der letzten Woche."]


def test_a_night_without_monitoring_is_a_gap_and_not_zero_hours() -> None:
    view = nights_view("en", [_night(3), _night(1, 0.0), _night(0, cried_min=None)])
    assert [row["slept_s"] for row in view["nights"]] == [32400, None, None, 32400]
    assert view["nights"][1]["text"] == view["nights"][2]["text"] == "not recorded"
    # Older records do not know how long the child cried: nothing is said about it.
    assert view["nights"][3]["text"] == "9 h 0 min asleep, woke 2×"


def test_two_weeks_are_shown_and_compared_without_a_verdict() -> None:
    week = [_night(ago, 10.0, wakeups=1 + ago % 2) for ago in range(7)]
    before = [_night(ago, 8.0, wakeups=3, cried_min=None) for ago in range(7, 14)]
    old = [_night(ago, 1.0) for ago in range(14, 40)]
    view = nights_view("de", [*reversed(old), *reversed(before), *reversed(week)])
    assert len(view["nights"]) == 14
    assert view["summary"] == [
        "Eine Nacht der letzten Woche im Schnitt: 10 Std. 0 Min. geschlafen, 1,4× aufgewacht, 12 Min. geweint.",
        "In der Woche davor: 8 Std. 0 Min. geschlafen, 3× aufgewacht.",
    ]
    assert nights_view("en", [])["nights"] == []


def test_coughing_is_mentioned() -> None:
    night = Night(TODAY, 3600, 0, 4, 0, 3600)
    assert nights_view("en", [night])["nights"][0]["text"].endswith("cried for 0 min, coughed 4×")


def test_the_table_opens_in_a_spreadsheet() -> None:
    nights = [_night(3), _night(1, cried_min=None), _night(0, running=True)]
    assert nights_csv("de", nights).splitlines() == [
        "\ufeffAbend;Schlaf (Min.);Längster Schlaf (Min.);Aufgewacht;Geweint (Min.);Husten",
        "2026-12-19;540;270;2;12;0",
        "2026-12-20;;;;;",
        "2026-12-21;540;;2;;0",
    ]
    assert nights_csv("en", []).count("\n") == 1


def test_the_page_for_the_doctor() -> None:
    page = nights_report("de", "<Mia>", date(2026, 2, 3), [_night(3), _night(1, cried_min=None), _night(0, running=True)])
    assert "<h1>Nächte von &lt;Mia&gt;</h1>" in page
    assert "Geboren am 03.02.2026. Aufgezeichnete Nächte: 2." in page
    assert "<td>19.12.2026</td><td>9:00</td><td>4:30</td><td>2</td><td>12</td><td>0</td><td></td>" in page
    assert '<td>20.12.2026</td><td colspan="5">nicht aufgezeichnet</td><td></td>' in page
    assert "<td>21.12.2026</td><td>9:00</td><td>–</td><td>2</td><td>–</td>" in page
    assert "22.12.2026" not in page
    assert "kein Medizinprodukt" in page
    assert "Atem- und Herzfrequenz fehlen" in page
    assert '<html lang="en">' in nights_report("fr", "Mia", TODAY, [])


def test_the_table_holds_every_night_across_a_long_break() -> None:
    nights = [_night(ago) for ago in range(80, 0, -1) if not 30 <= ago < 50]
    rows = nights_csv("en", nights).splitlines()[1:]
    assert len(rows) == 80
    assert sum(row.endswith(",,,,,") for row in rows) == 20


def test_after_a_break_the_last_week_is_the_last_calendar_week() -> None:
    too_few = "An average needs 3 recorded nights within the last week."
    recorded = [_night(ago) for ago in range(22, 15, -1)]
    # Recorded as nights without sleep, or not at all because Home Assistant was off.
    for missing in ([_night(ago, 0.0) for ago in range(15, 0, -1)], []):
        nights = [*recorded, *missing, _night(0, 0.0, running=True)]
        view = nights_view("en", nights)
        assert view["summary"] == [too_few]
        assert [row["evening"] for row in view["nights"]] == [f"2026-12-{day:02d}" for day in range(8, 22)]
        assert all(row["slept_s"] is None for row in view["nights"])
        page = nights_report("en", "Mia", date(2026, 2, 3), nights)
        assert too_few in page
        assert "average night" not in page
        assert "<td>2026-12-21</td>" in page
        assert nights_csv("en", nights).splitlines()[-1] == "2026-12-21,,,,,"


def test_a_week_without_enough_nights_is_said_before_the_week_before() -> None:
    view = nights_view("en", [*(_night(ago) for ago in range(13, 6, -1)), _night(0, 0.0)])
    assert view["summary"] == [
        "An average needs 3 recorded nights within the last week.",
        "The week before: 9 h 0 min asleep, woke 2×, cried for 12 min.",
    ]
