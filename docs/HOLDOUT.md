# Held-out check: the timing guard (DIPLO 0.4)

**In one line:** the held-out check may only call a dip "missing" when it knows where the dips should be; when it
doesn't, it says "not measured".

## What the check does

Most deep tests take a dip as real and ask what causes it. The held-out check (`holdout.split_half`) asks whether
the dip is real at all. It splits the observed dips into an earlier and a later half, fits the period and timing
on one half only, predicts where the dips must fall in the other half, and measures the light curve there. Then
the halves swap roles. In Lighthouse terms it is a "lab vs field" check: a result found in one run should show up
again in a run that had no say in it.

It is record only: shown on reports, never part of a verdict (`record_only_tests` in `calibration/deep_tests_v*`).

## What was wrong

Transit Trials scored it on 135 settled TOIs and their upside-down twins (TTS-0056, section 5, 29 Nov 2026):

| | Tried | Seen again | Called missing | Not decisive |
| --- | --- | --- | --- | --- |
| Real signals (75 planets, 60 false positives) | 135 | 84 | 20 | 31 |
| Noise, three strongest per star | 405 | 2 | 43 | 360 |

A pass is trustworthy (noise passes about 1 time in 200). A "missing" is not: 15% of real, settled signals got
it, 11 known planets among them. In the four looked at, one half of the data was a single sector. The period
fitted from that half alone was off by a tiny amount (0.0015 days in 4.05 for TOI-442.01), and carried across a
two-year gap that put the predicted dips 0.2 to 0.7 days from the real ones, several dip-lengths away. The check
then looked at empty light curve.

## The fix (`calibration/deep_tests_v9.yaml`, `holdout.timing`)

Each direction now also estimates how far off the predicted dip times can be in the held-out half
(`holdout.timing_sigma`, one standard error):

- each kept dip's time is known to `duration / (2 x S/N per dip)`: the timing precision of the most V-shaped dip
  (way in and way out each half its length; Carter et al. 2008), the least precise case, so the estimate errs on
  the side of "not measured";
- the S/N is divided by the kept half's red-noise factor (how much worse than white noise its scatter is on the
  dip's time scale);
- a straight line through the kept dips' times gives the period's and middle time's errors, and the fit's own
  search-grid steps add their rounding error (the period grid alone is often the bigger part across a long gap);
- the worst held-out dip counts.

A direction may call the dip missing only if that uncertainty is at most a quarter of the dip's length
(`max_sigma_frac: 0.25`). The number comes from reasoning, not from fitting: a window the length of the dip, placed
two standard errors off, still covers half the dip, so a dip that is really there would show at half its depth or
more (95% of the time) and could not read as nothing.

What it can and cannot change:

- It can only move "missing" to "not measured". Passes are worked out exactly as before, so noise cannot pass more
  often because of it.
- Without the `timing` block (deep_tests_v8 and older), nothing new is computed or recorded: older configs give
  exactly the older results.
- The check stays record only. Whether it may change a verdict is Derek's decision after the re-score.

Tests: `tests/test_holdout_timing.py` (made-up light curves): one sector plus one two years later, period half a
grid step off, reproduces the old "missing" and now gives "not measured"; four sectors in a row where the dips stop
half way is still "missing" (the go-red case); a dip that is there passes as before.

## How it is scored (before release)

Settings above are fixed before any of these results are read.

1. **Development check (the motivating set):** the 20 real signals TTS-0056 called missing, v8 against v9 on the
   same light curves. It shows the fix does what it is meant to on the stars that prompted it, so it is not
   evidence that the fix is right.
2. **Re-score:** the TTS-0056 scoring on the same 135 development-half stars and their upside-down twins, v8 and
   v9 side by side in one run (same light curves, same search), with 95% ranges.
3. **Grade:** the same scoring, once, on the locked half of the TTS-0055 answer key, which the held-out check has
   never been run on or designed against. This is the number that counts.
4. **Deep scorecard** in Transit Trials against this branch, nothing worse (the scorecard does not run the
   held-out check, so it should be identical).

Success means: real signals called missing drop well below 15% (by more than the 95% range), noise passes stay
about 1 in 200, and a real "missing" (the go-red case) is still called. A signal that is "not measured" is not a
pass: it gains nothing.

## Results (1-2 Dec 2026, before registering deep_tests_v9)

| | Old rule (v8) | New rule (v9) |
| --- | --- | --- |
| **Development half** (135 settled TOIs; the stars that prompted the fix) | | |
| Real signals seen again | 84 | 84 |
| Real signals called missing | 20 (15%, 10-22%) | 1 (0.7%, 0.1-4%) |
| Upside-down signals that passed (of 405) | 2 | 2 |
| **Locked half, graded once** (122 settled TOIs, never used for this check) | | |
| Real signals seen again | 81 | 81 |
| Real signals called missing | 19 (16%, 10-23%) | 5 (4%, 2-9%) |
| Known planets among them | 7 | 1 (TOI-1422.01) |
| Upside-down signals that passed (of 366) | 0 | 0 |
| Upside-down signals called missing (of 366) | 32 | 4 |

Still called missing on the locked half: TOI-1422.01 (planet) and four known false positives (TOI-725.01,
3008.01, 3795.01, 1384.01); not examined, so the grade stays clean. The trade-off: the check now calls noise
"missing" far less often, because it only says "missing" when it knows where the dips fall. That matters only if
the check is ever allowed to hold a candidate back, which is a separate decision.

The development half gave identical results on 0.2.0 and 0.3.0 code. Transit Trials deep scorecard against this
branch (run 46750216518): 28 of 28 metrics the same as DIPLO 0.3.0 (run 46764534808). Every row:
`scripts/holdout_score.py` output, kept in the Transit Trials project files (diplo-0-4/).
