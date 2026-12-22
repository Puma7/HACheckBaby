"""How much of the sleep the breathing-movement alert could have worked. Pure, no Home Assistant imports."""

from __future__ import annotations

from collections import deque

# So much sleep is looked back on. A newborn's restless sleep makes breathing
# unreadable for minutes at a time, which is normal and no reason to wake anybody.
WINDOW_S = 1800.0
# Below this share the alert is on in name only; above the other one it works again.
POOR = 0.25
GOOD = 0.4
# A source that has been silent for longer has a problem of its own, which is shown by itself.
SILENT_S = 60.0
# A longer pause between two looks was not observed at all.
_LONGEST_STEP_S = 10.0
_PIECE_S = 60.0


class Coverage:
    """The share of the last sleeping time in which a stop would have been noticed."""

    def __init__(self) -> None:
        """Start without any past."""
        self._pieces: deque[list[float]] = deque()  # seconds of sleep, seconds judged
        self._reported_at: float | None = None
        self._last: float | None = None
        self.poor = False

    def pause(self) -> None:
        """The child is awake: this time does not count, neither for nor against."""
        self._last = None

    def look(self, now: float, *, reporting: bool, judged: bool) -> None:
        """Count the time since the last look."""
        if reporting:
            self._reported_at = now
        if self._reported_at is None or now - self._reported_at > SILENT_S:
            self.pause()
            return
        step = 0.0 if self._last is None else min(_LONGEST_STEP_S, max(0.0, now - self._last))
        self._last = now
        if not self._pieces or self._pieces[-1][0] >= _PIECE_S:
            self._pieces.append([0.0, 0.0])
        self._pieces[-1][0] += step
        if judged:
            self._pieces[-1][1] += step
        total = sum(piece[0] for piece in self._pieces)
        while total - self._pieces[0][0] >= WINDOW_S:
            total -= self._pieces.popleft()[0]
        share = sum(piece[1] for piece in self._pieces) / total if total else 0.0
        if share >= GOOD:
            self.poor = False
        elif total >= WINDOW_S and share < POOR:
            self.poor = True
