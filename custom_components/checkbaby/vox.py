"""Voice-activated audio relay: open on noise, close after quiet. Pure."""

from __future__ import annotations

from enum import StrEnum


# A speaker that refused to play is asked again after this long, while the noise goes on.
START_RETRY_S = 30.0


class VoxAction(StrEnum):
    """What the audio relay should do now."""

    START = "start"
    STOP = "stop"


class VoxController:
    """Decides when the child's room audio plays on the parents' speaker."""

    def __init__(self, open_after_s: float = 2.0, close_after_s: float = 60.0) -> None:
        """Open after a short confirmation, close after a longer quiet period."""
        self._open_after_s = open_after_s
        self._close_after_s = close_after_s
        self.playing = False
        self._not_before = 0.0

    def start_failed(self, now: float) -> None:
        """The speaker did not take the stream: it is not playing, and is asked again later."""
        self.playing = False
        self._not_before = now + START_RETRY_S

    def update(self, *, enabled: bool, noise_for: float, quiet_for: float, now: float) -> VoxAction | None:
        """Return an action when the relay should change, else None."""
        if self.playing and (not enabled or quiet_for >= self._close_after_s):
            self.playing = False
            return VoxAction.STOP
        if not self.playing and enabled and noise_for >= self._open_after_s and now >= self._not_before:
            self.playing = True
            return VoxAction.START
        return None
