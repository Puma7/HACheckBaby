"""One line per night, to compare a night with the child's own earlier nights.

Pure, no Home Assistant imports. The numbers are for the parents' morning
report only. They never raise an alert: a heart rate above the child's own
average can mean a warm room, a cold or a fever, and CheckBaby cannot tell
which. It is not a medical device.
"""

from __future__ import annotations

from typing import Any

MAX_NIGHTS = 60
# Compare with at most this many earlier nights.
TREND_NIGHTS = 7
# A rate average needs this many earlier nights with a reading.
MIN_NIGHTS = 3
# Clearly above the child's own average. The heart rate rises by about 10 per
# minute for each degree of fever; the breathing rate varies more from night
# to night, so a relative margin.
HEART_ABOVE_BPM = 15.0
BREATH_ABOVE_FACTOR = 1.25
# A night average from less than this much time with readings is not taken:
# ten minutes. Each reading counts for the time since the one before, so the
# refresh rate does not matter.
MIN_SECONDS = 600.0
# A gap longer than this (Home Assistant was down, the child was awake) counts
# only this long for the reading after it.
MAX_STEP_S = 10.0


def _mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


class _Sum:
    """A time-weighted sum: value times the seconds it stood for."""

    def __init__(self, total: float = 0.0, seconds: float = 0.0) -> None:
        self.total = total
        self.seconds = seconds

    def add(self, value: float | None, step: float) -> None:
        if value is not None and step > 0:
            self.total += value * step
            self.seconds += step

    def mean(self) -> float | None:
        return round(self.total / self.seconds, 1) if self.seconds >= MIN_SECONDS else None


class NightHistory:
    """Averages of the running night and a short record of earlier nights."""

    def __init__(self) -> None:
        """Start empty."""
        self.nights: list[dict[str, Any]] = []
        self._open: float | None = None
        self._breath = _Sum()
        self._heart = _Sum()
        self._last: float | None = None
        # The night (its evening) the morning report was last sent for.
        self.reported: float | None = None

    @property
    def open_night(self) -> float | None:
        """The night whose readings are being summed, closed or not."""
        return self._open

    def sample(self, night: float, now: float, breath_rate: float | None, heart_rate: float | None) -> None:
        """One reading while the child sleeps; `night` names the night (its evening).

        A closed night takes no more readings, so its averages stay as recorded.
        """
        if self.closed(night):
            return
        if night != self._open:
            self._open, self._breath, self._heart, self._last = night, _Sum(), _Sum(), None
        step = 0.0 if self._last is None else min(max(now - self._last, 0.0), MAX_STEP_S)
        self._last = now
        self._breath.add(breath_rate, step)
        self._heart.add(heart_rate, step)

    def means(self, night: float) -> tuple[float | None, float | None]:
        """Average breathing and heart rate while asleep in this night so far."""
        if night != self._open:
            return None, None
        return self._breath.mean(), self._heart.mean()

    def closed(self, night: float) -> bool:
        """True once the night has been recorded."""
        return any(record["night"] == night for record in self.nights)

    def discard_open_samples(self) -> None:
        """A rollback can overlap the running sums, which have no individual timestamps."""
        if self._open is not None and not self.closed(self._open):
            self._open, self._breath, self._heart, self._last = None, _Sum(), _Sum(), None

    def preview(self, night: float, *, coughs: int, slept_s: float, wakeups: int) -> dict[str, Any]:
        """Compare the night so far with the nights before, without recording it."""
        record, earlier = self._record(night, coughs=coughs, slept_s=slept_s, wakeups=wakeups)
        return _trend(record, earlier)

    def close(
        self,
        night: float,
        *,
        coughs: int,
        slept_s: float,
        wakeups: int,
        cried_s: float | None = None,
        longest_s: float | None = None,
    ) -> dict[str, Any]:
        """Record the night and return its comparison with the nights before."""
        record, earlier = self._record(night, coughs=coughs, slept_s=slept_s, wakeups=wakeups)
        record["cried_s"] = None if cried_s is None else round(cried_s)
        record["longest_s"] = None if longest_s is None else round(longest_s)
        self.nights.append(record)
        self.nights.sort(key=lambda item: item["night"])
        del self.nights[:-MAX_NIGHTS]
        return _trend(record, earlier)

    def _record(
        self, night: float, *, coughs: int, slept_s: float, wakeups: int
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        breath, heart = self.means(night)
        # Nights without any recorded sleep (monitoring off, away) do not count.
        earlier = [record for record in self.nights if record["night"] < night and record["slept_s"] > 0]
        earlier = earlier[-TREND_NIGHTS:]
        record = {
            "night": night,
            "coughs": coughs,
            "slept_s": round(slept_s),
            "wakeups": wakeups,
            "breath_rate": breath,
            "heart_rate": heart,
        }
        return record, earlier

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable copy."""
        return {
            "nights": [dict(record) for record in self.nights],
            "open": self._open,
            "breath": [self._breath.total, self._breath.seconds],
            "heart": [self._heart.total, self._heart.seconds],
            "reported": self.reported,
        }

    def restore(self, raw: dict[str, Any] | None) -> None:
        """Take over stored data; malformed entries are dropped."""
        if not isinstance(raw, dict):
            return
        stored = raw.get("nights")
        for item in stored if isinstance(stored, list) else []:
            try:
                self.nights.append(
                    {
                        "night": float(item["night"]),
                        "coughs": int(item.get("coughs", 0)),
                        "slept_s": round(float(item.get("slept_s", 0))),
                        "wakeups": int(item.get("wakeups", 0)),
                        "breath_rate": _optional(item.get("breath_rate")),
                        "heart_rate": _optional(item.get("heart_rate")),
                        # Not recorded before 0.1.0.
                        "cried_s": _optional(item.get("cried_s")),
                        "longest_s": _optional(item.get("longest_s")),
                    }
                )
            except (KeyError, TypeError, ValueError, AttributeError):
                continue
        reported = raw.get("reported")
        if isinstance(reported, (int, float)) and not isinstance(reported, bool):
            self.reported = float(reported)
        elif "reported" not in raw and self.nights:
            # Stored before reporting and recording were separate: a night was
            # recorded when its report went out, so do not send it again.
            self.reported = self.nights[-1]["night"]
        try:
            opened = raw.get("open")
            self._open = None if opened is None else float(opened)
            self._breath = _Sum(float(raw["breath"][0]), float(raw["breath"][1]))
            self._heart = _Sum(float(raw["heart"][0]), float(raw["heart"][1]))
        except (KeyError, TypeError, ValueError, IndexError):
            self._open, self._breath, self._heart = None, _Sum(), _Sum()


def _optional(value: Any) -> float | None:
    return None if value is None else float(value)


def _trend(record: dict[str, Any], earlier: list[dict[str, Any]]) -> dict[str, Any]:
    """This night next to the average of the nights before it."""
    trend: dict[str, Any] = {
        "nights": len(earlier),
        "coughs": record["coughs"],
        "coughs_mean": round(sum(item["coughs"] for item in earlier) / len(earlier), 1) if earlier else None,
    }
    for key in ("breath_rate", "heart_rate"):
        values = [item[key] for item in earlier if item[key] is not None]
        mean = _mean(values) if len(values) >= MIN_NIGHTS else None
        trend[key] = record[key]
        trend[f"{key}_mean"] = None if mean is None else round(mean, 1)
        if record[key] is None or mean is None:
            trend[f"{key}_high"] = False
        elif key == "heart_rate":
            trend[f"{key}_high"] = record[key] > mean + HEART_ABOVE_BPM
        else:
            trend[f"{key}_high"] = record[key] > mean * BREATH_ABOVE_FACTOR
    return trend
