# UART timing and lab deadlines

[Deutsch](README.de.md) · [Results](aggregate.csv) · [Lab controls](../../../docs/development/radar-lab.md) · [Bench protocol](../../../docs/development/radar-validation.md)

**A previous Lab Record can remain visible during a new fit.** Pair by the ID inside each record. In this experiment a previous ID persisted for up to 3,000 ms of scheduled service time. Every newly published record matched the current heartbeat, sample endpoint and live rate A.

## Reproduce

From the repository root, use Python 3 and a C++17 compiler. The runner defaults to g++ on Linux and clang++ on Windows. Set `CXX` to select another compiler. Builds are temporary. Only `--out` writes a persistent file and requires a new path.

```sh
python research/campaign/timing/run.py --quick
python research/campaign/timing/run.py
python research/campaign/timing/run.py --out timing-local.csv
```

[The driver](timing.cpp) links the [actual adapter](../../../esphome/components/checkbaby_mr60bha2/checkbaby_mr60bha2.cpp) with the adapter test doubles and a [synthetic clock](clock/esphome/core/hal.h). Two instances receive identical checksummed UART bytes and service times. One stays Off. The other uses A or All. Each 40 s run starts empty with a 0.707 Hz phase sine and a distance of 70 cm. After every pass the test compares live values, availability, publication counts and discards. It stops on disagreement, an incorrectly paired result or a lab value surviving a discard, simultaneous phase frames or more than 300 ms without samples.

## Trial matrix

- 10 or 25 samples/s, 500, 2,000 or 3,000 ms between scheduled publications, A or All and a synthetic charge of 0 or 400 µs per `micros()` read. This exercises the 1.5 ms cooperative budget. The next service time is fixed for both instances. Quick mode runs All at 10 Hz / 500 ms / 400 µs and 25 Hz / 2,000 ms / 0 µs across all schedules.
- `steady` services every 10 ms. `jitter` uses deterministic 6–24 ms gaps. `service40` and `sample_only` service every 40 ms and once per input sample respectively. `batch200` withholds frames until each 200 ms boundary.
- Other cases use 10 ms service with one exception. At 22.4 s, `gap249/250/500` delay the next pass by the indicated milliseconds. `rx895/896` inject that many zero bytes at 22.41 s into a 1,024-byte queue. `silence` suppresses input after 22.4 s until 25 s. `ms_wrap` and `us_wrap` start near 32-bit rollover, triggering an extra initial publication.

## Host results

Clang 21.1.6, Python 3.12.6, Windows. All 1,062,960 paired passes matched. Of 11,696 live publications per side, 8,892 were periodic. The 200 ms batches yielded no periodic reports. Gaps of 250 and 500 ms and a queue of 896 bytes triggered discards. A 249 ms gap still disrupted sampling despite no discard.

| Mode | Interval (ms) | Started | Records | Missed deadline | Cancelled | Pending at cutoff |
|---|---:|---:|---:|---:|---:|---:|
| A | All intervals | 4,446 | 4,380 | 0 | 0 | 66 |
| All | 500 | 3,098 | 1,892 | 1,160 | 5 | 41 |
| All | 2,000 | 812 | 712 | 51 | 9 | 40 |
| All | 3,000 | 536 | 500 | 30 | 0 | 6 |

**Alpha 6 correction.** In All mode with a 500 ms publication period and 400 µs per clock read, work was pending at 22,400 ms for a 22,500 ms deadline. Resuming after 250 or 500 ms was late. At both 10 and 25 Hz those four UART discards now count as missed deadlines instead of early cancellations. The test checks the deadline independently against scheduled service times before each discard. Compared with [alpha 5](https://github.com/Puma7/HACheckBaby/blob/f3fe00706e8aa1a2496850d7a47e540a10ff2cf2/research/campaign/timing/aggregate.csv), all other columns and the remaining 308 rows are unchanged. The 500 ms interval is a stress test. The USB bench candidate publishes every two seconds.

At 25 Hz, 2,000 ms, All and 400 µs, steady service completed 17 of 18 starts with one pending. With service only at sample arrivals, 17 missed their deadline and one remained pending.

CSV counts include startup. `batches` counts passes receiving multiple samples. `retained` counts new live publications still showing a previous record. `max_retained_ms` uses service boundaries. For completed records, `p95_delay_ms` measures nearest-rank time from the live pass start to simulated completion. `max_age_ms` starts at the last included UART service timestamp. Both are zero when no record finished. `max_periodic_gap_ms` includes the edges of the 40 s observation.

Fixed schedules cannot reveal real CPU contention, UART driver loss, Wi-Fi effects or Home Assistant latency. These synthetic checks establish neither device performance nor safety. Use an independent mechanical reference away from children for bench testing.
