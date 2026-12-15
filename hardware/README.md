# Radar bench reference and delivery checks

[Synchronize lab records and HA arrivals](lab-capture.md)

[Score two independent sources](source-metrics.md)

[Deutsch](README.de.md) · [Prototype limits](3d-prints/README.md) · [ESPHome](../esphome/README.md)

Keep breathing-movement alerts off in normal use. Never run acceptance tests on children or use a breathing exercise as a reference. Use an isolated test configuration with synthetic identities, a mechanical target and separate notification targets. Do not mount prototypes near a cot. Keep an independent audio monitor.

1. Drive a mechanical reflector through known motion and stillness. Measure its actual motion independently, for example with an optical position sensor. Log the reference, timestamped UART, HA status and actual phone and local output on a common time base. Record clock offset and drift before and after each run. Discard unsynchronized runs. Note firmware versions, geometry, settings, duration and missing capture intervals.
2. Before looking at the output, annotate the measured reference. Include periodic motion before each sustained still interval, empty scenes, a second moving target, vibration, a link outage and reconnection. Repeat across target positions, amplitudes and frequencies. Keep negative controls. Check the source estimates against reference rates and record rejected samples separately.
3. For each channel, save a separate event CSV. Record actual observed incident starts, excluding deliberate repeats. Compare HA rule activation, push receipt and local output separately, with the expected events for that configuration. Only use `outage` for a test expecting a fault on this channel. An optional radar with audio and alerts off may produce only an INFO entry. Check missing output as well as late or unexpected output.

## Offline scoring

Both [reference](fixtures/reference.csv) and [observations](fixtures/observed.csv) are deliberately synthetic examples for testing the scorer. They contain no measurements from hardware. Use integer milliseconds from the same origin. Reference intervals start at zero, share boundaries and exclude their end time. Choose intervals long enough to include the allowed delay. The scorer expects one `hint` per qualified `still` interval and one `fault` per `outage`. It expects neither during `motion` or `interference`. An event after its window cannot erase a miss. Review adjacent incidents and delayed delivery manually.

```sh
python hardware/bench_metrics.py hardware/fixtures/reference.csv hardware/fixtures/observed.csv
python -m unittest discover -s hardware
```

The example intentionally misses one of two hints and one of two faults. It includes a duplicate and a false hint under interference. Latency is measured from the reference onset. The nearest-rank 95th percentile covers detected events only. Always report the full count of misses, unexpected events, duplicates and total recording time alongside latency. A passing software test cannot establish infant accuracy, clinical validity or delivery reliability.
