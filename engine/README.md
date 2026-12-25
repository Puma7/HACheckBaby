# CheckBaby Vital Engine

[Deutsche Fassung](README.de.md)

A small standalone process that watches a low-resolution RTSP sub-stream (from go2rtc), looks for
breathing-like micro-motion in a region of interest and publishes what it finds over MQTT. The
CheckBaby Home Assistant integration consumes these messages.

**This is a breathing-movement hint, not a medical monitor.** It cannot detect or prevent SIDS, it
misses things and it raises false hints. Keep following safe-sleep guidance and keep a plain audio
baby monitor as a fallback. The thresholds in this directory were tuned on synthetic data only;
tuning on real footage is still required. Any alarm built on this signal is gated behind a "shadow
mode" in the integration (log only, evaluate for at least two weeks, then decide).

## What it does

- Pulls the stream with PyAV at its native frame rate, converts to grayscale, cuts the
  region of interest and shrinks it to about 64 pixels width.
- Splits the picture into 8 x 8 blocks and follows each block's brightness relative to the mean
  brightness of the whole region. A chest moving by a fraction of a pixel shows up as a small
  periodic change in the blocks that contain an edge or a fold.
- About once per second it analyses the last 12 to 25 seconds: detrend, Hann window, FFT per block,
  spectra averaged over the blocks, strongest component between 0.3 and 1.5 Hz (18 to 90
  breaths per minute). The confidence is the share of in-band power in that component that stands
  out above the noise floor.
- Separately it measures gross motion: the mean change of the blocks over half a second. Strong
  breathing can exceed that threshold on its own. It does not count as gross motion as long as it has
  a rhythm in the band and each third of the last 12 s stays within the positions of the other two.
  Once strong breathing was recognised, leaving those positions is gross motion, however slowly.
- It reports one of four statuses, and it is strict about one thing: missing or bad data is
  `unusable`, never `no_motion`.

## What it does not do

- No medical measurement, no oxygen, no heart rate, no apnoea diagnosis.
- No Eulerian video magnification, no pose or face detection, no automatic placement of the
  region of interest. It does not know whether a child is in the picture; presence has to come
  from elsewhere (the integration combines it with Frigate zones and other sensors).
- No recording. Frames are analysed in memory and discarded. Nothing is sent anywhere except the
  MQTT messages described below.
- No alarm logic. Whether and when to alert is decided in the integration.

## MQTT contract

Upgrade the integration and engine together. Engine 0.2 adds a mandatory `synthetic` flag and
timestamps the latest accepted frame. Synchronize both system clocks. Older engines cannot
establish live monitoring with this contract. The live prefix is fixed at `checkbaby/engine`.

| Topic | Payload | Retained |
|---|---|---|
| `checkbaby/engine/<engine_id>/availability` | `online` / `offline`. `offline` is the last will and is also published on a clean shutdown. If the broker does not confirm that, the engine leaves without saying goodbye, so that the last will does it. | yes |
| `checkbaby/engine/<engine_id>/state` | JSON, see below. About every 2 seconds, and at once when the status changes. | no |

```json
{"status": "periodic", "rate": 41.3, "confidence": 0.87, "motion": 0.42, "ts": 1795280308.569, "synthetic": false}
```

| Field | Meaning |
|---|---|
| `status` | `periodic`, `gross_motion`, `no_motion` or `unusable` (exact strings) |
| `rate` | breaths per minute as a float; `null` unless `status` is `periodic` |
| `confidence` | 0..1; 0 for `gross_motion` and `unusable` |
| `motion` | gross motion measure of the newest frame, in percent of mean brightness; 0 when `unusable` |
| `ts` | Unix time in seconds of the newest accepted frame. An unusable report carries the evaluation time. |
| `synthetic` | Boolean. Only `false` can count as a live observation. |

| Status | Meaning |
|---|---|
| `periodic` | Breathing-like periodic motion with sufficient confidence. |
| `gross_motion` | Large movement now, or within the last 12 s (`min_window_s`): after a movement the engine needs that long without one before it can judge again. Breathing is not measurable, which is fine. Breathing with a rhythm seen from close up is `periodic` instead. |
| `no_motion` | At least 12 s of valid, regular, live frames, and neither periodic nor gross motion nor a slower regular or an irregular movement in them. |
| `unusable` | Nothing can be said: not enough data yet, stream stalled or stale, picture too dark, saturated, too noisy, without contrast or frozen, timestamps irregular, a regular movement slower than the band (`below_band`), a movement in the band without a steady rhythm (`irregular`), a rhythm that the encoder may have made (`keyframes`), or a region of less than 8 pixels (`roi_too_small`). The log names the reason on every change. |

Consequences worth knowing on the consuming side:

- After start, after a reconnect and after any bad stretch the status is `unusable` for 12 s.
- When breathing motion stops, `no_motion` follows within the window length (25 s, in the synthetic
  tests after 18 to 21 s), because the window still contains the earlier motion. This delay comes on
  top of whatever the integration waits.
- If the frame source fails or stalls, the engine keeps publishing `unusable`; it does not go
  silent while it is connected to the broker. If messages stop while availability is `online`,
  treat the engine as hung.
- The state interval is quantised by the one-second evaluation step.
- Each usable observation needs a new, recent timestamp. Stale, repeated or retained observations
  and invalid numeric fields cannot establish live monitoring. The Home Assistant clock tolerates
  up to 0.5 seconds of future skew. The observation expires after 15 seconds.
- The engine drops frames without presentation timestamps and frames delayed beyond
  `stale_after_s`. After a backlog it waits for catch-up and starts a fresh window. A constant
  delay already present at connection time cannot be measured from relative timestamps alone.
- The reader measures increasing delay using a monotonic clock. If the backlog persists
  for 30 seconds or twice `stale_after_s`, whichever is longer, the reader reconnects.
  A wall-clock step over 250 ms invalidates the old time mapping and analysis window.
  Keep the camera host, engine and HA clocks synchronized. After a clock rollback HA may
  reject older Unix timestamps until time catches up. Verify fresh reports before use.
- Pictures that a server keeps and sends at once after the connection do not count, because their time
  is not known. If the video stops while the sound of the same stream goes on, the reader reconnects
  after 5 s.
- The analyzer checks the spectral peak across the band boundary. Ambiguous boundary peaks,
  inadequate resolution and dominant high-frequency vibrations can yield `unusable`.

## Configuration

Every setting can be given as an environment variable (`CHECKBABY_` plus the key in upper case), in
a YAML or JSON file with the same flat keys (`--config FILE` or `CHECKBABY_CONFIG`), or as Home
Assistant add-on option. Environment wins over the file. Unknown keys in the file and unknown
`CHECKBABY_` variables are an error. Put text in a YAML file in quotes if it could pass for a number:
`mqtt_password: 0123` would arrive as 83 and is rejected.

| Key | Default | Meaning |
|---|---|---|
| `rtsp_url` | (required) | Sub-stream URL, e.g. `rtsp://go2rtc:8554/nursery_sub`. `synthetic://40` runs a test pattern breathing at 40/min instead of a camera. Also `rtsps://`, `http://` and `https://`; anything else, such as a file, is refused. |
| `engine_id` | `nursery` | Part of the topic. 1–64 ASCII letters, digits, `_`, `-`. |
| `roi_x`, `roi_y`, `roi_w`, `roi_h` | `0 0 1 1` | Region of interest as fractions of the picture, origin top left. Put it over the upper body. It must be at least 8 pixels wide and high, and should be much larger: below that noise cannot be told from movement, and the status is `unusable` (`roi_too_small`). |
| `fps` | `8` | Synthetic pattern rate (5 to 30). RTSP uses every frame. Set an appropriate native rate at the camera and check CPU headroom. The default analysis needs at least 4 fps. |
| `frame_width` | `64` | Width the region is shrunk to (by a whole factor, so it can come out wider). |
| `mqtt_host`, `mqtt_port` | `localhost`, `1883` | Broker. TLS is not supported yet. |
| `mqtt_username`, `mqtt_password` | empty | Broker credentials. |
| `topic_prefix` | `checkbaby/engine` | Fixed for Home Assistant. |
| `publish_interval_s` | `2` | 0.5 to 5 seconds. |
| `log_level` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR` |

All thresholds are tuned on synthetic data. Numeric options must be finite. Choose a band inside
0.1–2 Hz that spans at least three FFT bins at the shortest window. That window must cover at
least three cycles at the lower edge. Windows are limited to 60 s and `stale_after_s` to 0.5–5 s.

| Key | Default | Meaning |
|---|---|---|
| `window_s` / `min_window_s` | `25` / `12` | Longest stretch analysed / shortest stretch that may be judged. |
| `band_low_hz` / `band_high_hz` | `0.3` / `1.5` | Breathing band. For a trial on an adult (12 to 18 breaths per minute) use `band_low_hz=0.15` with `min_window_s=20`. |
| `periodic_confidence` | `0.3` | Confidence needed for `periodic`. 0.2 to 0.4. |
| `min_amplitude` | `0.02` | Smallest periodic component, percent of mean brightness. 0.01 to 0.05. |
| `gross_motion_threshold` | `3.0` | Block change over `motion_lag_s` (0.5 s), percent of mean brightness. |
| `max_breathing_motion` | `25` | Block change above which even regular movement stays `gross_motion`, percent of mean brightness. |
| `below_band_low_hz` | `0.08` | Slowest movement that is told apart from drift and gives `unusable` (`below_band`). |
| `dark_level` | `16` | Mean grey level below which the picture is too dark. |
| `saturated_level` / `max_saturated_fraction` | `250` / `0.25` | More than this share of pixels at or above the level: saturated. |
| `min_contrast` | `3.0` | Spread of the block brightness, percent of mean. Below it nothing could show a movement. |
| `max_noise` | `0.08` | Pixel noise divided by mean brightness. |
| `min_fps`, `max_gap_s`, `stale_after_s`, `frozen_after_s` | `4`, `1`, `2`, `5` | Timing rules: effective frame rate, longest gap that is bridged, age of the newest frame, identical frames (below `min_window_s`). |
| `peak_halfwidth_hz`, `grid` | `0.1`, `8` | Tolerated wobble of the rate; blocks per axis. |

The limits of two of these were measured on synthetic scenes. In a picture of low contrast (spread 7 %
of the mean) 16 % of the reports on a breathing child were `no_motion` with the defaults. With
`min_amplitude` it stays at 16 % up to 0.05 and is 36 % at 0.1 and 81 % at 0.2; with
`periodic_confidence` it is 32 % at 0.4 and 40 % at 0.5. In the other direction, a still picture in
clips of 150 to 400 kbit/s was `periodic` in 0.4 % of the reports at a `periodic_confidence` of 0.2 and
in 5 % at 0.1, and recognised as `no_motion` in 84 % at a `min_amplitude` of 0.02, 70 % at 0.01 and 32 %
at 0.

Credentials are never logged. Many cameras take the password in the path or the query of the URL, so
logs show only its scheme, host and port (`rtsp://host:554/***`). Every part of the user name, password,
path and query is replaced in error texts from FFmpeg before they are logged.

## Running with Docker

```bash
cd engine
docker build -t checkbaby-engine .
docker run --rm \
  -e CHECKBABY_RTSP_URL=rtsp://go2rtc:8554/nursery_sub \
  -e CHECKBABY_ENGINE_ID=nursery \
  -e CHECKBABY_ROI_X=0.30 -e CHECKBABY_ROI_Y=0.35 -e CHECKBABY_ROI_W=0.40 -e CHECKBABY_ROI_H=0.30 \
  -e CHECKBABY_MQTT_HOST=mosquitto -e CHECKBABY_MQTT_USERNAME=checkbaby -e CHECKBABY_MQTT_PASSWORD=... \
  checkbaby-engine
```

Or copy `compose.example.yaml`, adjust it and put `CHECKBABY_MQTT_PASSWORD=...` into a `.env` file
next to it. The image works with a read-only root file system. The container starts as root, reads its
configuration, changes to uid 10001 before it opens any connection, and stops if it cannot. With
`--user 10001:10001` it never is root; the configuration file then has to be readable for that user.
**With `cap_drop: ALL` that setting is needed**, because root without capabilities cannot change to
another user: add `user: "10001:10001"` to an older copy of the compose file. No image is published
yet; build it yourself.

Set `CHECKBABY_RTSP_URL=synthetic://40` for a test pattern. It uses its own MQTT client ID and
`checkbaby/lab/engine/<engine_id>/state` and `/availability`. The integration shows a simulation
notice. These values never participate in live monitoring. Stop the test to clear the notice.

Without Docker: `pip install -r requirements.txt && python -m checkbaby_engine --config engine.yaml`
(Python 3.13).

### Home Assistant add-on (untested)

`config.yaml` in this directory is an add-on manifest (name "CheckBaby Vital Engine", slug
`checkbaby_engine`), so the directory can later serve as an add-on. **This packaging has not been
installed or run under the Supervisor.** The manifest follows the documented format from memory.
Known open points:

- An add-on repository needs a `repository.yaml` at the repository root; that file does not exist yet.
- The Supervisor writes the add-on options to `/data/options.json`, readable for root only. The engine
  reads them as root and then changes to uid 10001. This was tested with a file of that mode and a
  process started as root, not with a real Supervisor.
- `rtsp_url` has no default and has to be filled in; the add-on stops with a message until it is.
  `127.0.0.1`, `localhost` and every other name of the machine itself are refused, because inside the add-on that is the add-on itself. Use the host name of the
  add-on that serves the stream, for example `rtsp://ccab4aaf-frigate:8554/nursery_sub` for the go2rtc
  inside the Frigate add-on (host name from memory, check it on the page of that add-on), or the
  address of the camera.
- The broker is configured by hand (`mqtt_host` defaults to `core-mosquitto`); the Supervisor's
  MQTT service discovery is not used.
- Only `amd64` and `aarch64` are listed, because PyAV publishes binary wheels for those.

## Known limits

- **Swaddles and thick blankets** damp or hide the chest movement.
- **Child turned away** from the camera, or lying on the side with the back to it: little or no
  visible movement.
- **A fan, a mobile or anything else that moves in the region of interest** is reported as
  `periodic` or `gross_motion`, whatever the child does. The same goes for a swinging cradle, a
  curtain, a pet, an adult's hand. Keep such things out of the region.
- **Flat camera angle:** the chest moves towards the camera instead of across the picture, which
  changes hardly any pixel.
- **Infrared noise at night** lowers the confidence; above `max_noise` the picture is `unusable`.
  Real sensor and compression noise is not white, and the thresholds have only seen white noise.
- **Plain surfaces:** the method needs edges, folds or texture. A smooth single-coloured sleeping
  bag in even light can breathe without a single block changing. Below `min_contrast` this is
  `unusable`; just above it, it can be `no_motion` although the child breathes. That is a false
  hint the engine cannot tell apart from a real one.
- **Slow strong movement** below the band (9 to 17 per minute, a pixel or more) can be reported at
  two or three times its rate, because its harmonics fall into the band. This also applies to
  adults trying the engine on themselves with the default band.
- **Aliasing:** a vibration faster than half the camera frame rate can still alias into the band
  at acquisition. Keeping the native cadence avoids introducing another downsampling step.
- **Keyframe pulsing:** at a low bitrate the picture jumps a little at every keyframe, usually every one
  to four seconds. That is periodic and in the band. A rhythm at a multiple of half the keyframe rate
  that is no stronger than those jumps can make, and that is gone once the jumps are taken out, is
  `unusable` (`keyframes`), so very weak breathing at such a rate can be `unusable` too. In 157 still clips (H.264 and MPEG-4, 46 to 403 kbit/s) this left 32
  false `periodic` reports of 533. The rest come from the bitrate control of the encoder, only at
  100 kbit/s and below.
- **Low bitrate hides stops:** the slow changes of a compressed still picture can look like a movement
  below the band (`below_band`), and a stop then does not count. In synthetic clips (640 x 360, 10 fps,
  region of 40 x 30 % of the picture) Home Assistant's rule counted 3 of 23 stops at 100 kbit/s, 7 of
  24 at 200 kbit/s and all 12 at 400 kbit/s.
- **Camera settings that follow from this:** for a sub-stream of 640 x 360 at 10 fps set at least
  200 kbit/s, better 400 kbit/s, and a keyframe interval of about 0.5 s, which is 120 per minute and
  outside the breathing band. If the camera cannot do that, raise the bitrate rather than lengthen the
  interval. These numbers come from two software encoders, not from real cameras.
- **Frozen picture versus perfectly still scene:** identical frames for 5 s are `unusable`
  (`frozen`), on the assumption that a live sensor always has some noise. A camera whose noise
  reduction and encoder deliver bit-identical frames of a still scene would therefore be `unusable`
  exactly when nothing moves. Not examined with real cameras.
- **Rates outside 18 to 90 per minute** are not meant to be reported as `periodic`. A regular
  movement of 6 to 18 per minute is `unusable` (`below_band`) and never `no_motion`. Below 6 per
  minute it cannot be told apart from drift and can be `no_motion`.
- **Irregular breathing:** when the length of the breaths varies by 20 % or more, there is often no single
  rate to report. If at least half of the in-band power of the last 12 s is one common pattern across
  the blocks, the status is `unusable` (`irregular`) instead of `no_motion`. This has a price: Home
  Assistant only counts a stop after it has seen `periodic` with nothing `unusable` in between, so some
  stops right after irregular breathing are missed. In 480 synthetic scenes (25 to 75 per minute, 0.1 to
  1.2 px, breath length varying by 0 to 40 %) breathing children caused 4 false alerts by Home
  Assistant's 20 s rule; without this check it was 22. The check on its own lost 9 of the 387 stops
  that were found within 70 s before: 1 of 308 when the breaths varied by up to 20 %, but **8 of 79,
  one in ten, when they varied by 30 to 40 %.** Of those children only 82 of 130 stops are found at
  all. Weak irregular breathing in a noisy picture can still be `no_motion`.
- **Strong breathing** (more than about 1 px) that varies a lot can still be `gross_motion`, for example
  after one deep breath, and a stop after it then does not count. In 300 synthetic scenes (1 to 3 px,
  25 to 75 per minute) 280 stops were found within 70 s: 235 of 240 when the breath length varied by up
  to 15 %, 45 of 60 at 20 %.
- **A slow turn right after strong breathing** is usually recognised because the child leaves its
  earlier position. In 7 of 200 synthetic scenes (turns and shifts lasting 0.4 to 8 s) it was not, and
  the still picture afterwards looked like a stop. After weak breathing a turn slower than about 1 px
  per second is not recognised at all.
- **Lighting changes** of the whole region (exposure steps, a lamp, day/night switch) are
  normalised out; a shadow or light moving across part of the region is not.
- **Latency:** see "Consequences" above. With the integration's own waiting time on top, a hint can
  be 40 s or more behind the event.
- One region, one child. Twins in one picture need two engines with two regions.

## Development

```bash
cd engine
python3.13 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
.venv/bin/python -m mypy          # strict, checks checkbaby_engine
```

The tests need no camera, no broker and no network: the MQTT client is faked and frames come from
`SyntheticSource`, a textured surface that shifts by a fraction of a pixel. Never add footage or
audio of real children to this repository.

Layout: `signal.py` (pure numpy, no I/O), `capture.py` (RTSP reader, synthetic source),
`publisher.py` (MQTT), `config.py`, `runner.py` (the loop), `__main__.py` (wiring, SIGTERM).

## What was tested and what was not

Tested, automatically (`pytest`, synthetic data only):

- Breathing at 20, 30, 40, 60 and 80 per minute at 5, 8 and 10 fps is found within 3 per minute;
  also with sensor noise, with a rate that wanders, and under 20 % lighting flicker.
- Sensor noise alone, lighting flicker at 0.1, 0.7 and 1 Hz and movement at 0.1, 3 and 4 Hz are not
  reported as breathing.
- Breathing that stops becomes `no_motion` within the window length plus 3 s, also when it was
  strong enough to exceed the gross motion threshold (0.3 to 1.5 px at 25, 40 and 60 per minute).
- Irregular breathing (breath length varying by 20 to 40 %) is hardly ever `no_motion`, its stop is, and
  a still scene after low-bitrate MPEG-4 compression is not taken for irregular breathing.
- A still scene that pulses with the keyframes of a low-bitrate MPEG-4 stream is not `periodic`;
  breathing at exactly the keyframe rate still is.
- Movement at 6 to 20 per minute is never `no_motion`. Settling after a movement is.
- Gross motion, a single twitch and a slow turn are reported as `gross_motion`, and breathing is
  found again afterwards. Strong breathing whose breaths vary by 5 to 10 % is `periodic`, its stop is
  `no_motion`, and a child that leaves its position after it is `gross_motion`, also within 10 s.
- Too little data, dark, saturated, contrast-free and very noisy pictures, a stalled stream, low or
  irregular frame rates, timestamps that repeat or jump back and a frozen picture all give
  `unusable`. A randomised test lets a breathing child run through dark, saturated, noisy, frozen
  and missing stretches and checks that `no_motion` never appears.
- Publisher: topics, retained availability, last will, payload shape, immediate publish on a status
  change, `offline` on shutdown. Loop: a failing or stalling source keeps publishing `unusable`;
  SIGTERM ends the process with `offline`.
- RTSP reader against a fake container: native cadence, backlog recovery, grayscale conversion, region crop,
  reconnect with backoff, masked URLs in logs. One test decodes a generated MPEG-4 file with the
  real PyAV.
- Giving up root: a process started as root reads a file with mode 0600, continues as uid 10001 and
  cannot go back; it stops if any step fails.
- Configuration from environment and file, validation, and that credentials appear in no log line
  or `repr`.

Tested once by hand, not part of the test suite (versions: Python 3.13, numpy 2.5.5, PyAV 19.0.2,
paho-mqtt 2.2.0, PyYAML 6.0.4, Mosquitto 2.1.4, MediaMTX 1.21.4):

- An earlier version of the image, which started as uid 10001 (with the base image pulled through a
  registry mirror), ran with a read-only root file system against a Mosquitto broker with password
  authentication, using the synthetic source: state messages arrived, `offline` was published on
  `docker stop` (exit code 0), the last will fired on `docker kill`, availability was retained.
- The RTSP reader read a synthetic H.264 stream (320 x 240, 10 fps) over RTSP/TCP from a local
  MediaMTX server; the 40/min pattern was reported as 40.0. When the stream ended, and when the
  server was frozen so that the stream stalled without an error, the status became `unusable`
  within about 2 s, the reader gave up after its 5 s read timeout, reconnected with backoff and
  reported `periodic` again 12 s after frames returned.

Not tested:

- **Any real camera, any real child, any real room.** Everything about real noise, real compression
  artefacts, infrared pictures, real breathing amplitudes and real false-hint rates is unknown.
  The thresholds will need tuning; that is what the shadow mode is for.
- go2rtc as the RTSP server, RTSP over UDP, RTSP authentication, streams with B-frames or with
  missing presentation timestamps (handled in code, exercised only with a fake).
- The Home Assistant add-on packaging (see above), and the image since it starts as root.
- Long runs: memory use and clock drift over days, behaviour across broker restarts.
- CPU load on small hardware. On the development machine the analysis itself takes about 0.3 ms per
  frame and 1 ms per evaluation; decoding the stream was not measured.
- Other versions of the dependencies than the ones listed; `requirements.txt` allows a wider range.
