# B2 · Eight-drive polling budget

Yulai Duan · 2026-12-27 · Offline planning study on `f1760fb`

**Keep the two-bus layout as the first bench candidate.** A bus for four suspension drives can run in parallel with one for four wheel drives. The two buses finished every simulated sweep in the assumed 2 ms window. A single bus needed a wider window, which left less time before the oldest reading expired.

## Assumptions

The [schedule](../bus_timing.py) uses the team's November 16 CAN FD planning case with 1 Mbit/s arbitration and 5 Mbit/s data. A 32-byte request takes an assumed 128.8 µs and a 24-byte reply takes 112.8 µs including intermission. On each bus one transaction finishes before the next request. Turnaround adds an independent, uniformly drawn integer from 50 through 150 µs per drive. The retry experiment repeats the entire last wheel transaction with its original turnaround. These inputs are estimates. Hardware rates, actual payloads, response delays, other traffic, error recovery and MCU scheduling are unverified.

Each trial reserves the last 2 or 4 ms before a simulated 200 Hz decision to collect feedback. The two buses start together. A late report is excluded. There is no cross-cycle backlog in this screen. The [B1 adapter](motor-comms.md) receives eight static encoder values and conservatively timestamps each at its first request or earlier source time. The first request determines the oldest age for a complete fresh batch. This measures timing eligibility only. It cannot validate simultaneous capture or the effect of sensor skew during motion.

## Results

Each row uses 1,000 sweeps with seed 7. The two right columns count incomplete feedback batches.

| Layout | Retry | Peak sweep | 2 ms window | 4 ms window |
| --- | --- | ---: | ---: | ---: |
| One bus | None | 2.969 ms | 1,000 | 0 |
| One bus | Last wheel | 3.340 ms | 1,000 | 0 |
| Two buses | None | 1.534 ms | 0 | 0 |
| Two buses | Last wheel | 1.922 ms | 0 | 0 |

- **Sensitivity.** With 100 µs turnaround and no retry, elapsed time is 8 × 341.6 µs on one bus or 4 × 341.6 µs on two. At the assumed upper limit of 150 µs and one retry, five serialized transactions require 1,958 µs on the busiest of two buses. That leaves just 42 µs in a 2 ms budget. At 500 Hz that budget would occupy the entire update period.
- **Age.** A 2 ms polling window leaves 3 ms before the 5 ms encoder age limit, assuming no earlier source timestamp. A 4 ms window leaves only 1 ms. Budget acquisition and computation together.
- **Veto.** The [boundary test](../test_bus_timing.py) accepted a final reply at exactly 2,000 µs. At 2,001 µs the incomplete batch triggered the C encoder veto. A complete next batch could not restart motion by itself.

## Reproduce and verify

From the [app directory](../README.md), run `python -B bus_timing.py` for JSON and `python -B test_bus_timing.py` for the five host tests. Both ran successfully with Python 3.11. Confirm bus allocation, simultaneous polling capability, frame sizes, configured bit rates, timeout/retry policy and drive sampling timestamps. Then measure first request to last valid reply on both buses under concurrent load and compare the oldest capture time to decision completion.
