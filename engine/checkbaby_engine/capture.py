"""Frame sources: an RTSP reader built on PyAV and a synthetic scene for tests."""

from __future__ import annotations

import logging
import math
import queue
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any, Protocol

import numpy as np
import numpy.typing as npt

from .config import Roi, mask_url, redact
from .signal import MIN_SIDE

_LOGGER = logging.getLogger(__name__)

Image = npt.NDArray[np.float32]

# A stream that brings no video for this long is opened anew.
VIDEO_TIMEOUT_S = 5.0
# How far the first frames may have come late before the times they got count as wrong ...
BURST_S = 0.25
# ... if that shows within this time. Two clocks that merely run apart need longer.
BURST_WITHIN_S = 2.0


@dataclass(frozen=True)
class Frame:
    ts: float  # unix epoch seconds
    image: Image  # grayscale ROI, grey levels 0..255
    discontinuity: bool = False  # first frame after a break; discard any earlier analysis
    keyframe: bool = False  # encoded without reference to other frames


class FrameSource(Protocol):
    def read(self, timeout: float) -> Frame | None:
        """Return the next frame, or None if none arrived within ``timeout`` seconds."""
        ...

    def close(self) -> None: ...


def crop_and_downsize(gray: npt.NDArray[Any], roi: Roi, width: int) -> Image:
    """Cut the ROI (fractions of the picture) and shrink it by averaging whole pixels.

    The shrink factor is an integer, so the result is at least ``width`` wide,
    and at least MIN_SIDE high if the ROI is.
    Averaging keeps the sub-pixel brightness changes the analysis lives on.
    """
    height_px, width_px = gray.shape
    x0 = min(int(roi.x * width_px), width_px - 1)
    y0 = min(int(roi.y * height_px), height_px - 1)
    x1 = max(x0 + 1, min(width_px, round((roi.x + roi.w) * width_px)))
    y1 = max(y0 + 1, min(height_px, round((roi.y + roi.h) * height_px)))
    crop = gray[y0:y1, x0:x1]
    k = max(1, min(crop.shape[1] // max(1, width), crop.shape[0] // MIN_SIDE))
    rows, cols = crop.shape[0] // k, crop.shape[1] // k
    blocks = crop[: rows * k, : cols * k].reshape(rows, k, cols, k)
    return np.asarray(blocks.mean(axis=(1, 3), dtype=np.float32), dtype=np.float32)


def _open_av(url: str) -> Any:
    import av  # imported here so that tests and the synthetic source need no PyAV

    options = {}
    if url.lower().startswith(("rtsp://", "rtsps://")):
        # Sound is not asked for at all: its packets would hide that the video has stopped.
        options = {"rtsp_transport": "tcp", "allowed_media_types": "video"}
    # (open timeout, read timeout) in seconds; a stalled stream raises instead of hanging.
    return av.open(url, options=options, timeout=(10.0, VIDEO_TIMEOUT_S))


class RtspSource:
    """Decodes a stream in a background thread and hands out ROI frames.

    Reconnects with exponential backoff. ``read`` never blocks longer than its
    timeout, so the caller can keep reporting while the stream is down.
    """

    def __init__(
        self,
        url: str,
        roi: Roi,
        fps: float,
        frame_width: int,
        *,
        opener: Callable[[str], Any] | None = None,
        clock: Callable[[], float] = time.time,
        monotonic: Callable[[], float] = time.monotonic,
        backoff_s: tuple[float, float] = (1.0, 30.0),
        backoff_wait: Callable[[float], bool] | None = None,
        stale_after_s: float = 2.0,
    ) -> None:
        self._url = url
        self._roi = roi
        # Keep the fps argument for existing callers. Only the synthetic source
        # selects a rate. RTSP needs every native frame to avoid temporal aliasing.
        self._stale_after_s = stale_after_s
        self._frame_width = frame_width
        self._opener = opener or _open_av
        self._clock = clock
        self._monotonic = monotonic
        self._wall_offset: float | None = None
        self._backoff_s = backoff_s
        self._frames: queue.Queue[Frame] = queue.Queue(maxsize=64)
        self._stop = threading.Event()
        self._backoff_wait = backoff_wait or self._stop.wait
        self._thread: threading.Thread | None = None
        self._anchor: float | None = None
        self._previous_pts: float | None = None
        self._last_kept: float | None = None
        self._reset_pending = True
        self._backlog_since: float | None = None
        self._burst: tuple[float, float] | None = None  # (since when, anchor then)

    def read(self, timeout: float) -> Frame | None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name="rtsp-reader", daemon=True)
            self._thread.start()
        try:
            return self._frames.get(timeout=timeout)
        except queue.Empty:
            return None

    def close(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=7.0)

    def _run(self) -> None:
        delay = self._backoff_s[0]
        masked = mask_url(self._url)
        while not self._stop.is_set():
            try:
                container = self._opener(self._url)
                try:
                    _LOGGER.info("stream open: %s", masked)
                    self._anchor = None
                    self._previous_pts = self._last_kept = None
                    self._reset_pending = True
                    self._backlog_since = None
                    for av_frame in self._decoded(container):
                        delay = self._backoff_s[0]
                        self._handle(av_frame)
                        # A slow camera clock and accumulating delivery lag cannot
                        # be distinguished from PTS alone. Reopen the transport
                        # instead of promoting delayed frames on the same stream.
                        if self._backlog_timed_out():
                            raise TimeoutError("persistent video backlog")
                finally:
                    container.close()
                _LOGGER.warning("stream ended: %s", masked)
            except Exception as err:  # PyAV raises many unrelated error types
                # FFmpeg error texts can quote the URL including its password.
                _LOGGER.warning("stream error on %s: %s", masked, redact(str(err), self._url))
            if self._backoff_wait(delay):
                return
            delay = min(delay * 2.0, self._backoff_s[1])

    def _decoded(self, container: Any) -> Iterator[Any]:
        """The frames of the first video stream, until it ends, stalls or the reader is closed.

        Reading packet by packet, because sound that goes on keeps the read timeout
        from ever passing, and so would the wait for the next picture.
        """
        video = container.streams.video[0]
        heard = self._monotonic()
        for packet in container.demux():
            if self._stop.is_set():
                return
            if packet.stream.index == video.index:
                heard = self._monotonic()
                for av_frame in packet.decode():
                    if self._stop.is_set():
                        return
                    yield av_frame
            elif self._monotonic() - heard > VIDEO_TIMEOUT_S:
                raise TimeoutError("the video has stopped, other tracks go on")

    def _backlog_timed_out(self) -> bool:
        since = self._backlog_since
        return since is not None and self._monotonic() - since >= max(30.0, 2 * self._stale_after_s)

    def _discard_queue(self) -> None:
        self._reset_pending = True
        while True:
            try:
                self._frames.get_nowait()
            except queue.Empty:
                return

    def _handle(self, av_frame: Any) -> None:
        ts = self._timestamp(av_frame.time)
        if ts is None or ts == self._last_kept:
            return
        self._last_kept = ts
        gray = av_frame.to_ndarray(format="gray")
        image = crop_and_downsize(gray, self._roi, self._frame_width)
        if self._frames.full():
            # Do not silently sample every nth frame under overload.
            self._discard_queue()
        keyframe = bool(getattr(av_frame, "key_frame", False))
        self._frames.put_nowait(Frame(ts, image, self._reset_pending, keyframe))
        self._reset_pending = False

    def _timestamp(self, media_time: float | None) -> float | None:
        """Measure relative lag on a steady clock and publish Unix observation time."""
        arrival = self._monotonic()
        now = self._clock()
        wall_offset = now - arrival
        if self._wall_offset is not None and abs(wall_offset - self._wall_offset) > 0.25:
            # The mapping to Unix time changed. Do not mix frames across
            # the step or erase a real backlog measured on the steady clock.
            self._discard_queue()
            self._last_kept = None
        self._wall_offset = wall_offset
        if media_time is None or not math.isfinite(media_time):
            # Arrival time alone cannot establish frame age.
            self._reset_pending = True
            return None
        previous, self._previous_pts = self._previous_pts, media_time
        if previous == media_time:
            self._reset_pending = True
            return None
        offset = arrival - media_time
        if self._anchor is None or (previous is not None and media_time < previous):
            # A new stream or a backwards media-clock jump starts a new epoch.
            self._anchor = offset
            self._burst = arrival, offset
            self._reset_pending = True
            self._backlog_since = None
        if offset < self._anchor:
            # This frame shows that all earlier ones came late, by at least as much.
            # After connecting, the seconds that a server has kept come within
            # milliseconds: their times lie much too close together.
            if self._burst is None or arrival - self._burst[0] > BURST_WITHIN_S:
                self._burst = arrival, self._anchor
            if self._burst[1] - offset > BURST_S:
                self._reset_pending = True
                self._burst = arrival, offset
            self._anchor = offset
        delay = offset - self._anchor
        if delay > self._stale_after_s and self._backlog_since is None:
            self._backlog_since = arrival
            self._reset_pending = True
        if self._backlog_since is not None:
            if delay > min(0.25, self._stale_after_s):
                return None
            self._backlog_since = None
        return now - max(0.0, delay)


def _still(_t: float) -> float:
    return 0.0


def _unity(_t: float) -> float:
    return 1.0


@dataclass
class SyntheticSource:
    """A textured surface that shifts vertically by ``displacement(t)`` pixels.

    Used by the tests and by ``synthetic://`` URLs for trying the MQTT side
    without a camera. ``t`` is seconds since the first frame.
    """

    displacement: Callable[[float], float] = _still
    fps: float = 8.0
    duration_s: float = 60.0
    width: int = 64
    height: int = 48
    brightness: float = 110.0
    contrast: float = 35.0  # standard deviation of the texture in grey levels
    noise_sigma: float = 2.0
    gain: Callable[[float], float] = _unity  # brightness factor over time (lighting, exposure)
    start_ts: float = 1_700_000_000.0
    seed: int = 0
    realtime: bool = False  # pace read() with the wall clock, starting now
    _index: int = field(default=0, init=False, repr=False)

    def __post_init__(self) -> None:
        self._rng = np.random.default_rng(self.seed)
        waves = 8
        wavelength = self._rng.uniform(8.0, 48.0, waves)
        angle = self._rng.uniform(0.0, 2.0 * np.pi, waves)
        self._kx = 2.0 * np.pi / wavelength * np.cos(angle)
        self._ky = 2.0 * np.pi / wavelength * np.sin(angle)
        self._phase = self._rng.uniform(0.0, 2.0 * np.pi, waves)
        self._y, self._x = np.mgrid[0 : self.height, 0 : self.width].astype(np.float64)
        if self.realtime:
            self.start_ts = time.time()

    def render(self, t: float) -> Image:
        """The frame at ``t`` seconds, as an 8-bit camera would deliver it."""
        y: npt.NDArray[np.float64] = self._y - self.displacement(t)
        pattern = np.zeros_like(y)
        for kx, ky, phase in zip(self._kx, self._ky, self._phase, strict=True):
            pattern += np.sin(kx * self._x + ky * y + phase)
        pattern *= np.sqrt(2.0 / self._kx.size)  # unit standard deviation
        image = self.gain(t) * (self.brightness + self.contrast * pattern)
        image += self._rng.normal(0.0, self.noise_sigma, image.shape)
        return np.asarray(np.clip(np.rint(image), 0.0, 255.0), dtype=np.float32)

    def read(self, timeout: float = 0.0) -> Frame | None:
        t = self._index / self.fps
        if t > self.duration_s:
            if self.realtime:
                time.sleep(timeout)
            return None
        if self.realtime:
            wait = self.start_ts + t - time.time()
            if wait > timeout:
                time.sleep(timeout)
                return None
            time.sleep(max(0.0, wait))
        self._index += 1
        return Frame(self.start_ts + t, self.render(t))

    def close(self) -> None:
        return None
