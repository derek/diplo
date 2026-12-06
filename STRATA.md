# Strata: Trackway results, release by release

Written by `scripts/trackway.py strata`; do not edit by hand. One row per DIPLO release, all measured with Trackway 6 on benchmark set v2 ([docs/TRACKWAY.md](../docs/TRACKWAY.md)). Seconds are for the whole set without archive lookups, adjusted to the reference machine with each machine's speed index.

| Version | Planets found | Planets within | False positives caught | Upside-down false alarms | Fakes found | Fakes within | Median s/star | Total s | Not measured | Measured |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.9.0 | 8/14 | 2/14 | 3/8 | 0 | 23/32 | 10/32 | 107.0 | 13133 | 0 | 2026-12-06 |
| 0.8.1 | 8/14 | 2/14 | 3/8 | 0 | 23/32 | 10/32 | 109.2 | 12618 | 0 | 2026-12-06 |
| 0.8.0 | 8/14 | 2/14 | 3/8 | 0 | 23/32 | 10/32 | 109.5 | 12738 | 0 | 2026-12-06 |

## Science: planets and fakes passing every test (more is better)

```mermaid
xychart-beta
  x-axis ["0.8.0", "0.8.1", "0.9.0"]
  y-axis "passing every test"
  bar [12, 12, 12]
```

## Speed: median seconds per star, without archive lookups (less is better)

```mermaid
xychart-beta
  x-axis ["0.8.0", "0.8.1", "0.9.0"]
  y-axis "seconds"
  bar [109.5, 109.2, 107.0]
```

## Older benchmark: Trackway 5

6 Dec 2026: runs on a saved data snapshot with the network off (Derek: "should use local data"), so the seconds of steps that used to download (the pixel step's TESScut images) and the tests that came out "not measured" after an archive hiccup no longer depend on the network. A star that asks for data the snapshot lacks fails loudly ("data missing") instead of counting as not measured. These results are kept as they were measured, but are not compared with the ones above.

| Version | Planets found | Planets within | False positives caught | Upside-down false alarms | Fakes found | Fakes within | Median s/star | Total s | Not measured | Measured |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.8.0 | 8/14 | 2/14 | 3/8 | 0 | 23/32 | 10/32 | 108.7 | 12736 | 0 | 2026-12-06 |
| 0.7.3 | 8/14 | 2/14 | 3/8 | 0 | 23/32 | 10/32 | 130.5 | 15782 | 0 | 2026-12-06 |
| 0.7.2 | 8/14 | 2/14 | 3/8 | 0 | 23/32 | 10/32 | 133.8 | 15280 | 0 | 2026-12-06 |
| 0.7.1 | 8/14 | 2/14 | 3/8 | 0 | 23/32 | 10/32 | 155.5 | 17025 | 0 | 2026-12-05 |
| 0.7.1rc1 | 8/14 | 2/14 | 3/8 | 0 | 23/32 | 10/32 | 142.5 | 16990 | 0 | 2026-12-05 |
| 0.7.0 | 8/14 | 2/14 | 3/8 | 0 | 23/32 | 10/32 | 150.1 | 16532 | 0 | 2026-12-05 |
| 0.6.0 | 8/14 | 2/14 | 3/8 | 0 | 23/32 | 10/32 | 150.2 | 16717 | 0 | 2026-12-05 |
| 0.5.0 | 8/14 | 0/14 | 3/8 | 0 | 23/32 | 10/32 | 188.3 | 20657 | 0 | 2026-12-05 |
| 0.4.0 | 8/14 | 0/14 | 3/8 | 0 | 23/32 | 10/32 | 188.6 | 20675 | 0 | 2026-12-05 |
| 0.3.0 | 8/14 | 0/14 | 3/8 | 0 | 23/32 | 10/32 | 189.8 | 20662 | 0 | 2026-12-05 |

## Older benchmark: Trackway 4

5 Dec 2026: benchmark set v2, harder on purpose (Derek: "a benchmark shouldn't always be at its max"): 100 runs with planets DIPLO misses today, planets around young spotted stars, long orbits, 8 false positives, 40 upside-down stars and a 32-fake size ladder down to barely visible. The previous release repeats only a speed subset; its science comes from its saved result. A science line only blocks when it moves beyond its 95% range. These results are kept as they were measured, but are not compared with the ones above.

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
