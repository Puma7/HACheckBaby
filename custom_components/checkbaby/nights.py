"""The last nights for parents and for the paediatrician. Pure, no Home Assistant imports.

Breathing and heart rates are left out on purpose. The radar has not been
compared with a reference on babies, and a number on paper looks like a
measurement. What stays is what the parents could have written down themselves.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import csv
from dataclasses import dataclass
from datetime import date, timedelta
from html import escape
import io
from typing import Any

from .night_history import MIN_NIGHTS, TREND_NIGHTS
from .texts import duration_text, text

SHOWN_NIGHTS = 14
REPORT_NIGHTS = 28
# Less than a minute is no sleep that anybody recorded.
_SLEPT_S = 60.0


@dataclass(frozen=True)
class Night:
    """One night, named after its evening. None means that it was not recorded."""

    evening: date
    slept_s: float
    wakeups: int
    coughs: int
    cried_s: float | None
    longest_s: float | None
    running: bool = False

    @classmethod
    def from_record(cls, evening: date, record: Mapping[str, Any]) -> Night:
        """A night that is over."""
        return cls(
            evening, record["slept_s"], record["wakeups"], record["coughs"], record["cried_s"], record["longest_s"]
        )

    @classmethod
    def from_report(cls, evening: date, report: Mapping[str, Any]) -> Night:
        """The night that is still running, or the morning after it."""
        return cls(
            evening,
            report["slept_seconds"],
            report["wakeups"],
            report["coughs"],
            report["cried_seconds"],
            report["longest_stretch_seconds"],
            running=True,
        )


def _last_over(nights: Sequence[Night]) -> date:
    """The evening of the last night that is over, recorded or not.

    After a break the newest record is old. Then the running night tells which
    night was the last one.
    """
    newest = nights[-1]
    return newest.evening - timedelta(days=1) if newest.running else newest.evening


def _last(
    nights: Sequence[Night], count: int | None = None, *, with_running: bool = False
) -> list[tuple[date, Night | None]]:
    """One row per evening up to the last night, for the last evenings or for all of them.

    A night without any recorded sleep was not monitored. It stays an empty
    row: "slept 0 hours" would be wrong, and leaving it out would hide it.
    The running night appears once the child has slept in it.
    """
    if not nights:
        return []
    known = {night.evening: night for night in nights if night.slept_s >= _SLEPT_S}
    newest = _last_over(nights)
    if with_running and nights[-1].evening in known:
        newest = nights[-1].evening
    first = nights[0].evening
    if count is not None:
        first = max(newest - timedelta(days=count - 1), first)
    days = (newest - first).days + 1
    return [(evening, known.get(evening)) for evening in (first + timedelta(days=i) for i in range(days))]


def _mean(values: Sequence[float]) -> float:
    return sum(values) / len(values)


def _average(language: str, nights: Sequence[Night]) -> str | None:
    """Sleep, waking and crying of an average night; None with too few nights for one."""
    if len(nights) < MIN_NIGHTS:
        return None
    parts = [
        text(language, "nights_slept", duration=duration_text(language, _mean([night.slept_s for night in nights]))),
        text(language, "nights_woke", count=_number(language, _mean([night.wakeups for night in nights]))),
    ]
    cried = [night.cried_s for night in nights if night.cried_s is not None]
    if len(cried) >= MIN_NIGHTS:
        parts.append(text(language, "nights_cried", minutes=round(_mean(cried) / 60)))
    return ", ".join(parts)


def _number(language: str, value: float) -> str:
    shown = f"{value:.1f}".removesuffix(".0")
    return shown.replace(".", ",") if language.startswith("de") else shown


def _weeks(language: str, nights: Sequence[Night]) -> list[str]:
    """The last seven nights and the seven before, in one sentence each. No verdict: babies differ, and so do weeks."""
    weeks: tuple[list[Night], list[Night]] = ([], [])
    for evening, night in _last(nights, 2 * TREND_NIGHTS):
        if night is not None:
            weeks[(_last_over(nights) - evening).days // TREND_NIGHTS].append(night)
    this, before = (_average(language, week) for week in weeks)
    sentences = [
        text(language, "nights_too_few", count=MIN_NIGHTS) if this is None else text(language, "nights_week", average=this)
    ]
    if before is not None:
        sentences.append(text(language, "nights_week_before", average=before))
    return sentences


def nights_view(language: str, nights: Sequence[Night]) -> dict[str, Any]:
    """The last two weeks for the parents' view."""
    rows = []
    for evening, night in _last(nights, SHOWN_NIGHTS, with_running=True):
        row: dict[str, Any] = {"evening": evening.isoformat(), "slept_s": None, "text": text(language, "nights_gap")}
        if night is not None:
            parts = [
                text(language, "nights_slept", duration=duration_text(language, night.slept_s)),
                text(language, "nights_woke", count=night.wakeups),
            ]
            if night.cried_s is not None:
                parts.append(text(language, "nights_cried", minutes=round(night.cried_s / 60)))
            if night.coughs:
                parts.append(text(language, "nights_coughed", count=night.coughs))
            if night.running:
                parts.append(text(language, "nights_so_far"))
            row |= {"slept_s": round(night.slept_s), "text": ", ".join(parts)}
        rows.append(row)
    return {"nights": rows, "summary": _weeks(language, nights)}


def _date(language: str, day: date) -> str:
    return f"{day:%d.%m.%Y}" if language.startswith("de") else day.isoformat()


_COLUMNS = ("evening", "slept", "longest", "woke", "cried", "coughed")


def nights_csv(language: str, nights: Sequence[Night]) -> str:
    """Every recorded night for a spreadsheet; durations in minutes."""

    def minutes(seconds: float | None) -> int | str:
        return "" if seconds is None else round(seconds / 60)

    out = io.StringIO()
    # A German Excel splits at semicolons.
    writer = csv.writer(out, delimiter=";" if language.startswith("de") else ",")
    writer.writerow(text(language, f"nights_csv_{column}") for column in _COLUMNS)
    for evening, night in _last(nights):
        if night is None:
            writer.writerow([evening.isoformat(), "", "", "", "", ""])
        else:
            writer.writerow([
                evening.isoformat(), minutes(night.slept_s), minutes(night.longest_s), night.wakeups,
                minutes(night.cried_s), night.coughs,
            ])
    # The mark at the start tells Excel that this is UTF-8.
    return "\ufeff" + out.getvalue()


_PAGE = """<!DOCTYPE html>
<html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
body {{ font: 15px/1.45 system-ui, sans-serif; color: #111; background: #fff; max-width: 48rem; margin: 2rem auto; padding: 0 1rem; }}
h1 {{ font-size: 1.4rem; margin: 0 0 .3rem; }} p {{ margin: 0 0 .7rem; }}
table {{ border-collapse: collapse; width: 100%; margin: 1rem 0; font-variant-numeric: tabular-nums; }}
th, td {{ border-bottom: 1px solid #bbb; padding: .3rem .5rem; text-align: right; }}
th:first-child, td:first-child, td[colspan] {{ text-align: left; }} th {{ vertical-align: bottom; }}
td:first-child {{ white-space: nowrap; }} th:last-child {{ width: 25%; text-align: left; }} td[colspan] {{ color: #555; }} .small {{ font-size: .85rem; color: #444; }}
@media print {{ body {{ margin: 0; max-width: none; }} tr {{ break-inside: avoid; }} .screen {{ display: none; }} }}
</style></head><body>
<h1>{title}</h1>
<p>{about}</p>
{summary}
<p class="screen small">{how_to_print}</p>
<table><thead><tr>{head}</tr></thead><tbody>
{rows}
</tbody></table>
<p class="small">{note}</p>
</body></html>
"""


def nights_report(language: str, child: str, birth_date: date, nights: Sequence[Night]) -> str:
    """A page to print for the paediatrician, with room for notes. Numbers only, no verdict."""

    def words(key: str, **values: Any) -> str:
        return escape(text(language, key, **values))

    def minutes(seconds: float | None) -> str:
        return "–" if seconds is None else str(round(seconds / 60))

    rows = []
    listed = _last(nights, REPORT_NIGHTS)
    for evening, night in listed:
        cells = f"<td>{_date(language, evening)}</td>"
        if night is None:
            cells += f'<td colspan="5">{words("nights_gap")}</td>'
        else:
            longest = "–" if night.longest_s is None else _clock(night.longest_s)
            cells += "".join(
                f"<td>{value}</td>"
                for value in (_clock(night.slept_s), longest, night.wakeups, minutes(night.cried_s), night.coughs)
            )
        rows.append(f"<tr>{cells}<td></td></tr>")
    head = "".join(f"<th>{words(f'nights_head_{column}')}</th>" for column in (*_COLUMNS, "notes"))
    return _PAGE.format(
        lang="de" if language.startswith("de") else "en",
        title=words("nights_title", child=child),
        about=words("nights_about", birth_date=_date(language, birth_date), count=sum(n is not None for _, n in listed)),
        summary="\n".join(f"<p>{escape(sentence)}</p>" for sentence in _weeks(language, nights)),
        how_to_print=words("nights_how_to_print"),
        head=head,
        rows="\n".join(rows),
        note=words("nights_note"),
    )


def _clock(seconds: float) -> str:
    minutes = round(seconds / 60)
    return f"{minutes // 60}:{minutes % 60:02d}"
