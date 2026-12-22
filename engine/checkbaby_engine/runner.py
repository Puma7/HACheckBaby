"""The engine loop: frames in, a status out about once per second."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable

from .capture import FrameSource
from .publisher import Publisher
from .signal import BreathingAnalyzer, Result, Status

_LOGGER = logging.getLogger(__name__)


class Engine:
    def __init__(
        self,
        source: FrameSource,
        analyzer: BreathingAnalyzer,
        publisher: Publisher,
        *,
        clock: Callable[[], float] = time.time,
        monotonic: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        eval_interval_s: float = 1.0,
        read_timeout_s: float = 0.25,
    ) -> None:
        self._source = source
        self._analyzer = analyzer
        self._publisher = publisher
        self._clock = clock
        self._monotonic = monotonic
        self._wall_offset: float | None = None
        self._last_step: float | None = None
        self._sleep = sleep
        self._eval_interval_s = eval_interval_s
        self._read_timeout_s = read_timeout_s
        self._last_eval: float | None = None
        self._last_result: Result | None = None
        self._source_failed = False

    def step(self) -> None:
        """Take at most one frame, then evaluate and publish if it is time.

        A source that fails or delivers nothing must not stop the reporting:
        the analyzer answers ``unusable`` as soon as its newest frame is stale.
        """
        try:
            frame = self._source.read(self._read_timeout_s)
            if frame is not None:
                if frame.discontinuity:
                    self._analyzer.reset()
                self._analyzer.add_frame(frame.ts, frame.image, keyframe=frame.keyframe)
            if self._source_failed:
                _LOGGER.info("frame source recovered")
                self._source_failed = False
        except Exception as err:
            self._analyzer.reset()
            if not self._source_failed:  # log once, not on every retry
                _LOGGER.warning("frame source failed: %s", type(err).__name__)
                self._source_failed = True
            self._sleep(self._read_timeout_s)
        now = self._clock()
        steady = self._monotonic()
        offset = now - steady
        if (self._wall_offset is not None and abs(offset - self._wall_offset) > 0.25) or (
            self._last_step is not None and now < self._last_step
        ):
            # A stalled reader cannot signal the clock change. In particular a
            # rollback must not make an expired observation appear fresh again.
            self._analyzer.reset()
            self._last_eval = None
        self._wall_offset = offset
        self._last_step = now
        if self._last_eval is not None and 0.0 <= steady - self._last_eval < self._eval_interval_s:
            return
        self._last_eval = steady
        try:
            result = self._analyzer.evaluate(now)
        except Exception as err:
            self._analyzer.reset()
            _LOGGER.warning("analysis failed: %s", type(err).__name__)
            result = Result(Status.UNUSABLE, None, 0.0, 0.0, "analysis_failed")
        previous = self._last_result
        if previous is None or (previous.status, previous.reason) != (result.status, result.reason):
            _LOGGER.info("status %s (%s)", result.status.value, result.reason)
        self._last_result = result
        self._publisher.update(result, now)

    def run(self, stop: threading.Event) -> None:
        """Run until ``stop`` is set; always ends with ``offline``."""
        self._publisher.start()
        try:
            while not stop.is_set():
                self.step()
        finally:
            try:
                self._source.close()
            finally:
                self._publisher.stop()
