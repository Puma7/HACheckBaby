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
# A night average from fewer samples than this (ticks of 1 s while asleep) is
# not taken: ten minutes of readings.
MIN_SAMPLES = 600


def _mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


class _Sum:
    def __init__(self, total: float = 0.0, count: int = 0) -> None:
        self.total = total
        self.count = count

    def add(self, value: float | None) -> None:
        if value is not None:
            self.total += value
            self.count += 1

    def mean(self) -> float | None:
        return round(self.total / self.count, 1) if self.count >= MIN_SAMPLES else None


class NightHistory:
    """Averages of the running night and a short record of earlier nights."""

    def __init__(self) -> None:
        """Start empty."""
        self.nights: list[dict[str, Any]] = []
        self._open: float | None = None
        self._breath = _Sum()
        self._heart = _Sum()

    def sample(self, night: float, breath_rate: float | None, heart_rate: float | None) -> None:
        """One reading while the child sleeps; `night` names the night (its evening)."""
        if night != self._open:
            self._open, self._breath, self._heart = night, _Sum(), _Sum()
        self._breath.add(breath_rate)
        self._heart.add(heart_rate)

    def means(self, night: float) -> tuple[float | None, float | None]:
        """Average breathing and heart rate while asleep in this night so far."""
        if night != self._open:
            return None, None
        return self._breath.mean(), self._heart.mean()

    def closed(self, night: float) -> bool:
        """True once the night has been recorded."""
        return any(record["night"] == night for record in self.nights)

    def close(self, night: float, *, coughs: int, slept_s: float, wakeups: int) -> dict[str, Any]:
        """Record the night and return its comparison with the nights before."""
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
        self.nights.append(record)
        self.nights.sort(key=lambda item: item["night"])
        del self.nights[:-MAX_NIGHTS]
        return _trend(record, earlier)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable copy."""
        return {
            "nights": [dict(record) for record in self.nights],
            "open": self._open,
            "breath": [self._breath.total, self._breath.count],
            "heart": [self._heart.total, self._heart.count],
        }

    def restore(self, raw: dict[str, Any] | None) -> None:
        """Take over stored data; malformed entries are dropped."""
        if not isinstance(raw, dict):
            return
        for item in raw.get("nights", []):
            try:
                self.nights.append(
                    {
                        "night": float(item["night"]),
                        "coughs": int(item.get("coughs", 0)),
                        "slept_s": round(float(item.get("slept_s", 0))),
                        "wakeups": int(item.get("wakeups", 0)),
                        "breath_rate": _optional(item.get("breath_rate")),
                        "heart_rate": _optional(item.get("heart_rate")),
                    }
                )
            except (KeyError, TypeError, ValueError, AttributeError):
                continue
        try:
            opened = raw.get("open")
            self._open = None if opened is None else float(opened)
            self._breath = _Sum(float(raw["breath"][0]), int(raw["breath"][1]))
            self._heart = _Sum(float(raw["heart"][0]), int(raw["heart"][1]))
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
