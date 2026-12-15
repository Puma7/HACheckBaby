# R5 · Two-source protocol

[Deutsch](PLAN.de.md) · [R4](../r4/README.md)

Baseline 2bfde2e. The main test is a simulation with the ESPHome adapter on the host. Use the same scoring rules for a later mechanical capture. No device evidence, release or change to alerts.

- Paired seeds 26000–26031 at 10 and 25 Hz. Separate smoke seeds 26100–26101. Fresh adapter per stream, synthetic UART packets and 2 s cadence. An intervention at 14.2–15.8 s varies its phase relative to the clock. Score common checkpoints at 14 through 26 s. The first is a baseline.
- Recalculate R2 and R4 offline from completed v1 diagnostics and the corresponding input samples. R5 may only withhold R4 reports. It tests how well an earlier part of the last 2 s predicts the later part. The rate itself sees the whole window. This is not an independent forecast. No forward filling.
- **Stops**. From 2 through 10 s after intervention at most 5% of streams with any report per cadence and stop condition. Include holding the last position, increased and temporally correlated noise. Count later returns. Track missing diagnostics separately. Incomplete observation without a report cannot establish success.
- **Retention**. At the first checkpoint at least 2 s after intervention retain at least 90% of individual R4 hits per active scene and cadence. For restart count from 2 s after resumption. Empty reference sets remain open. Include hits and omissions over the whole denominator. Tolerance ±2 cycles/min. Separate matches to both sources.
- **Attribution**. No reports in the stop window with an equal, +3 or +12/min rival or identical substitute after target loss. Identical observations with changed origin must produce identical decisions. Identical reports disprove unique attribution.
- **Timing and data quality**. The separate scorer must distinguish exact duplicates, stale records, missing diagnostics, disabled methods, explicit omissions and late transport. Ambiguous reference boundaries, invalid synchronization and conflicting data cannot yield regular hits. Keep sampling and receipt times separate.
