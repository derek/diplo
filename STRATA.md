# Strata: Trackway results, release by release

Written by `scripts/trackway.py strata`; do not edit by hand. One row per DIPLO release, all measured with Trackway 4 on benchmark set v1 ([docs/TRACKWAY.md](../docs/TRACKWAY.md)). Seconds are for the whole set without archive lookups, adjusted to the reference machine with each machine's speed index.

| Version | Planets found | Planets within | False positives caught | Upside-down false alarms | Fakes found | Fakes within | Median s/star | Total s | Not measured | Measured |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.7.0rc5 | 4/4 | 2/4 | 2/2 | 0 | 8/8 | 8/8 | 207.5 | 5850 | 0 | 2026-12-05 |
| 0.7.0rc4 | 4/4 | 2/4 | 2/2 | 0 | 8/8 | 8/8 | 168.6 | 5655 | 0 | 2026-12-05 |
| 0.7.0rc3 | 4/4 | 2/4 | 2/2 | 0 | 8/8 | 8/8 | 201.8 | 5841 | 0 | 2026-12-05 |
| 0.7.0rc2 | 4/4 | 2/4 | 2/2 | 0 | 8/8 | 8/8 | 201.7 | 5430 | 0 | 2026-12-05 |
| 0.7.0rc1 | 4/4 | 2/4 | 2/2 | 0 | 8/8 | 8/8 | 195.8 | 5932 | 0 | 2026-12-04 |
| 0.6.0 | 4/4 | 2/4 | 2/2 | 0 | 8/8 | 8/8 | 215.5 | 5769 | 0 | 2026-12-04 |
| 0.6.0rc1 | 4/4 | 2/4 | 2/2 | 0 | 8/8 | 8/8 | 164.4 | 5154 | 0 | 2026-12-04 |
| 0.5.1rc2 | 4/4 | 2/4 | 2/2 | 0 | 8/8 | 8/8 | 153.4 | 5277 | 0 | 2026-12-03 |
| 0.5.1rc1 | 4/4 | 2/4 | 2/2 | 0 | 8/8 | 8/8 | 147.4 | 5376 | 0 | 2026-12-03 |
| 0.5.0 | 4/4 | 2/4 | 2/2 | 0 | 8/8 | 8/8 | 158.5 | 5313 | 0 | 2026-12-02 |
| 0.5.0rc1 | 4/4 | 2/4 | 2/2 | 0 | 8/8 | 8/8 | 168.7 | 5139 | 0 | 2026-12-02 |
| 0.4.0 | 4/4 | 2/4 | 2/2 | 0 | 8/8 | 8/8 | 141.1 | 4947 | 0 | 2026-12-02 |
| 0.4.0rc2 | 4/4 | 2/4 | 2/2 | 0 | 8/8 | 8/8 | 160.1 | 5136 | 0 | 2026-12-02 |
| 0.4.0rc1 | 4/4 | 2/4 | 2/2 | 0 | 8/8 | 8/8 | 156.9 | 5232 | 0 | 2026-12-02 |
| 0.3.1 | 4/4 | 2/4 | 2/2 | 0 | 8/8 | 8/8 | 145.6 | 5354 | 0 | 2026-12-02 |
| 0.3.0 | 4/4 | 2/4 | 2/2 | 0 | 8/8 | 8/8 | 145.7 | 5355 | 0 | 2026-12-02 |
| 0.2.1 | 4/4 | 2/4 | 2/2 | 0 | 8/8 | 8/8 | 152.3 | 5411 | 0 | 2026-12-02 |
| 0.2.0 | 4/4 | 2/4 | 2/2 | 0 | 8/8 | 8/8 | 155.2 | 5490 | 0 | 2026-12-02 |
| 0.1.0 | 4/4 | 2/4 | 2/2 | 0 | 8/8 | 8/8 | 154.2 | 5456 | 0 | 2026-12-02 |

## Science: planets and fakes passing every test (more is better)

```mermaid
xychart-beta
  x-axis ["0.1.0", "0.2.0", "0.2.1", "0.3.0", "0.3.1", "0.4.0rc1", "0.4.0rc2", "0.4.0", "0.5.0rc1", "0.5.0", "0.5.1rc1", "0.5.1rc2", "0.6.0rc1", "0.6.0", "0.7.0rc1", "0.7.0rc2", "0.7.0rc3", "0.7.0rc4", "0.7.0rc5"]
  y-axis "passing every test"
  bar [10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10]
```

## Speed: median seconds per star, without archive lookups (less is better)

```mermaid
xychart-beta
  x-axis ["0.1.0", "0.2.0", "0.2.1", "0.3.0", "0.3.1", "0.4.0rc1", "0.4.0rc2", "0.4.0", "0.5.0rc1", "0.5.0", "0.5.1rc1", "0.5.1rc2", "0.6.0rc1", "0.6.0", "0.7.0rc1", "0.7.0rc2", "0.7.0rc3", "0.7.0rc4", "0.7.0rc5"]
  y-axis "seconds"
  bar [154.2, 155.2, 152.3, 145.7, 145.6, 156.9, 160.1, 141.1, 168.7, 158.5, 147.4, 153.4, 164.4, 215.5, 195.8, 201.7, 201.8, 168.6, 207.5]
```

## Older benchmark: Trackway 3

2 Dec 2026: the stars are split across machines instead of the versions: each machine runs every version on its share of the stars, taking turns, so every star of every version is timed on the same machine. The speed index (Trackway 3) only narrowed a 40% machine gap to 14%; a release comparison now needs no index at all (the index stays for Strata, which compares runs made on other days). These results are kept as they were measured, but are not compared with the ones above.

| Version | Planets found | Planets within | False positives caught | Upside-down false alarms | Fakes found | Fakes within | Median s/star | Total s | Not measured | Measured |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.3.0 | 4/4 | 2/4 | 2/2 | 0 | 8/8 | 8/8 | 151.6 | 5246 | 0 | 2026-12-02 |
| 0.2.1 | 4/4 | 2/4 | 2/2 | 0 | 8/8 | 8/8 | 152.5 | 5299 | 0 | 2026-12-02 |
| 0.2.0 | 4/4 | 2/4 | 2/2 | 0 | 8/8 | 8/8 | 155.4 | 5372 | 0 | 2026-12-02 |
| 0.1.0 | 4/4 | 2/4 | 2/2 | 0 | 8/8 | 8/8 | 156.5 | 5390 | 0 | 2026-12-02 |

## Older benchmark: Trackway 2

1 Dec 2026: a machine-speed index, like Lighthouse's benchmark index: each machine times a small fixed task after every star, and speeds are adjusted to a reference machine, because GitHub machines differed by up to 65% in speed. These results are kept as they were measured, but are not compared with the ones above.

| Version | Planets found | Planets within | False positives caught | Upside-down false alarms | Fakes found | Fakes within | Median s/star | Total s | Not measured | Measured |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.3.0 | 4/4 | 2/4 | 2/2 | 0 | 8/8 | 8/8 | 104.0 | 3598 | 0 | 2026-12-01 |
| 0.2.1 | 4/4 | 2/4 | 2/2 | 0 | 8/8 | 8/8 | 90.1 | 3218 | 0 | 2026-12-01 |
| 0.2.0 | 4/4 | 2/4 | 2/2 | 0 | 8/8 | 8/8 | 157.2 | 5512 | 0 | 2026-12-01 |
| 0.1.0 | 4/4 | 2/4 | 2/2 | 0 | 8/8 | 8/8 | 107.0 | 3689 | 0 | 2026-12-01 |

## Older benchmark: Trackway 1

1 Dec 2026: checking the search signals ("vetting") is timed as its own step; before, it was counted inside "search_null" with the upside-down search, which hid the 0.2.1 speed-up. These results are kept as they were measured, but are not compared with the ones above.

| Version | Planets found | Planets within | False positives caught | Upside-down false alarms | Fakes found | Fakes within | Median s/star | Total s | Not measured | Measured |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.2.1 | 4/4 | 2/4 | 2/2 | 0 | 8/8 | 8/8 | 118.9 | 4274 | 0 | 2026-12-01 |
| 0.2.0 | 4/4 | 2/4 | 2/2 | 0 | 8/8 | 8/8 | 122.2 | 4201 | 0 | 2026-12-01 |
| 0.1.0 | 4/4 | 2/4 | 2/2 | 0 | 8/8 | 8/8 | 122.4 | 4306 | 0 | 2026-12-01 |
