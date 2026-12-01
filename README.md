# Strata: Trackway results, release by release

Written by `scripts/trackway.py strata`; do not edit by hand. One row per DIPLO release, all measured with Trackway 2 on benchmark set v1 ([docs/TRACKWAY.md](../docs/TRACKWAY.md)). Seconds are for the whole set without archive lookups, on the machine named in each result file; compare versions measured on the same kind of machine.

| Version | Planets found | Planets within | False positives caught | Upside-down false alarms | Fakes found | Fakes within | Median s/star | Total s | Not measured | Measured |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.3.0 | 4/4 | 2/4 | 2/2 | 0 | 8/8 | 8/8 | 104.0 | 3598 | 0 | 2026-12-01 |
| 0.2.1 | 4/4 | 2/4 | 2/2 | 0 | 8/8 | 8/8 | 90.1 | 3218 | 0 | 2026-12-01 |
| 0.2.0 | 4/4 | 2/4 | 2/2 | 0 | 8/8 | 8/8 | 157.2 | 5512 | 0 | 2026-12-01 |
| 0.1.0 | 4/4 | 2/4 | 2/2 | 0 | 8/8 | 8/8 | 107.0 | 3689 | 0 | 2026-12-01 |

## Science: planets and fakes passing every test (more is better)

```mermaid
xychart-beta
  x-axis ["0.1.0", "0.2.0", "0.2.1", "0.3.0"]
  y-axis "passing every test"
  bar [10, 10, 10, 10]
```

## Speed: median seconds per star, without archive lookups (less is better)

```mermaid
xychart-beta
  x-axis ["0.1.0", "0.2.0", "0.2.1", "0.3.0"]
  y-axis "seconds"
  bar [107.0, 157.2, 90.1, 104.0]
```

## Older benchmark: Trackway 1

1 Dec 2026: checking the search signals ("vetting") is timed as its own step; before, it was counted inside "search_null" with the upside-down search, which hid the 0.2.1 speed-up. These results are kept as they were measured, but are not compared with the ones above.

| Version | Planets found | Planets within | False positives caught | Upside-down false alarms | Fakes found | Fakes within | Median s/star | Total s | Not measured | Measured |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.2.1 | 4/4 | 2/4 | 2/2 | 0 | 8/8 | 8/8 | 118.9 | 4274 | 0 | 2026-12-01 |
| 0.2.0 | 4/4 | 2/4 | 2/2 | 0 | 8/8 | 8/8 | 122.2 | 4201 | 0 | 2026-12-01 |
| 0.1.0 | 4/4 | 2/4 | 2/2 | 0 | 8/8 | 8/8 | 122.4 | 4306 | 0 | 2026-12-01 |
