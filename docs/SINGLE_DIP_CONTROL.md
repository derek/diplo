# A second noise test for single dips: the empty-sky control (DIPLO 0.5)

Status: registered 2 Dec 2026 (DIPLO 0.5); deep scorecard 28 of 28 unchanged (Transit Trials run 46835812544). The settings below were fixed on 1 Dec 2026, before any control light
curve was searched. Nothing here changes a result until `calibration/single_transit_gates_v5.yaml` is registered
after its deep scorecard.

## The problem

A single dip counts only if its score (SES) beats the biggest "dip" that noise alone makes. The noise level comes
from the upside-down search: flip the light curve, search it the same way, and see how high the fake dips reach.

Flipping only shows noise that pushes the light up and down alike. Some effects only ever make dips: scattered
light, a pointing jump, a neighbour's eclipse leaking in, the background being over-subtracted when an asteroid
crosses it. Flipped, those become bumps, so the upside-down search never sees them as dips. (Transit Trials
method audit, finding 5; TTS-0056 section 4 found no sign of many such dips, but the counts were tiny.)

## The fix

Search a patch of empty sky next to every star as well, at the same times and with the same camera. A planet cannot
dim empty sky, so any dip there is a camera or background effect: a dip that stays a dip. The single-dip cutoff
becomes the highest of three numbers, per duration class (under 6 h, 6 h and longer):

1. the pooled floor for a search of this many stars (as v4),
2. the search's own upside-down maximum (as v4),
3. **new:** the search's own empty-sky maximum, after every other gate.

The control must be measured for at least 90% of the stars searched; otherwise the SES gate is not measured for
the whole search and no single dip passes. A star with no cut-out is never counted as clean.

## How a control light curve is made (`tools/transit/skyctl.py`)

| Step | Setting (fixed 1 Dec 2026) | Why |
| --- | --- | --- |
| Images | TESScut cut-out, 15 x 15 pixels, per sector | the pixel tests' own size |
| Background | per cadence, median of the faintest quarter of the cut-out's pixels | as `aperture.py`; the sky patch gets the same kind of subtraction as the star |
| Star aperture | circle, radius 1.5 px, on the target | used only to put the sky in units of the star's brightness |
| Sky aperture | same circle, at the emptiest of 8 positions 4 px from the target | clears the star's circle by a pixel; the emptiest spot avoids a neighbour (neighbours are the pixel tests' job) |
| Noise fill | white noise added to bring the sky's cadence-to-cadence scatter up to the star's, seeded by TIC and sector | empty sky is quieter than a star; without the fill a sky wiggle would score higher than the same wiggle on the star |
| Everything else | the star's own times, flags, background and centroid columns, camera | every single-dip gate runs on the control exactly as on the star |
| Search | `single.search`, dips (not flipped), events stored above SES 7 | same as real dips |

## How it will be scored

Never on the 40 TTS-0057 blind-test stars, the Trackway stars, or a fresh scorecard set.

1. **Measure** the control on the stored single-dip samples in `tests/data/single_dip/` (the K-dwarf slices
   TTS-0072, TTS-0081, TTS-0084, TTS-0089, and TTS-0042 if the run time allows), with these fixed settings. Control
   dips are added to `replay.csv.gz` as rows with `sign` 0; stars measured per sample go in `control_coverage.csv`.
2. **Report**, per sample: control dips that pass every other gate (with a 95% range on the rate per star), the new
   cutoffs, upside-down false alarms (can only stay the same or fall), planted fakes passing (the cost), and every
   real dip whose result changes. Solo (TIC 193980106) is reported under v4 and v5 side by side.
3. **Deep scorecard** in Transit Trials with the v5 file, after 0.3 and 0.4 have shipped. Never get worse.

What counts as a useful result either way: if the control finds dips above the upside-down maximum, the old cutoff
was too low for those stars and v5 fixes it; if it finds none, that is measured evidence (with a range) that
dip-only effects are rare, which the project could only guess before.

## Cost

Each star needs its image cut-outs (TESScut, often 10-60 s per sector). For a search this is a one-time cost per
star; later searches of the same star reuse the cache. The measuring run on 1,600 stars is several hours.

## Result of the measuring run (1-2 Dec 2026)

1,600 of 1,600 stars measured (the four K-dwarf slices, 400 each), no errors, about 6.5 hours of mostly downloads.
Source: `tests/data/single_dip/replay.csv.gz` rows with `sign` 0, `control_coverage.csv`; replay with
`sreplay.replay(sgates.load(4))` vs `load(5)`.

| | v4 (today) | v5 (with the sky control) |
| --- | --- | --- |
| Sky dips above SES 7 | (not measured) | 3,467 on 1,256 stars, highest 267 |
| Sky dips above SES 15 that pass every other gate | (not measured) | 5 of 327 (on 1,600 stars: 0.31%, 95% range 0.13-0.73%) |
| Highest sky dip passing every other gate | | 17.96 (under 6 h), 16.08 (6 h+) |
| Highest upside-down bump passing every other gate | 24.50 (under 6 h), 15.82 (6 h+) | same |
| Cutoffs, 400-star search | 24.50 / 15.82 | 24.50 / 16.08 |
| Upside-down false alarms | 0 | 0 |
| Planted fakes passing (of 1,600) | 229 | 229 |

- The checks already in place stop almost every sky dip. First failed check for the 327 above SES 15: camera-wide
  check (C1) 96, coverage (C2) 75, background (C5) 64, gap edge (C3) 29, NASA detection time (K1) 23, nearby bump
  (C8) 20, quality flags (C4) 8, known host (K0) 7, none 5.
- Dip-only effects do exist and a few pass every check, but on these stars they stay below the upside-down maximum
  for short dips; for long dips one (16.08, TTS-0084) sits just above it, so the long-dip floor rises by 0.26.
- Solo (TIC 193980106, 6.0 h, SES 39.71, TTS-0013): above the long-dip cutoff under v4 (15.82) and under the v5 pool
  (16.08). TTS-0013's 12,820 stars have no control measured, so a v5 replay of that search itself reports the SES
  gate as not measured (coverage rule).
- Not measured: Sun-like stars (TTS-0013), Gaia companion hosts (TTS-0042).

## Decision after the run (Derek, 2 Dec 2026): sky floor plus a sky check on passing dips

Measuring every star's sky in every search would add about 1.5 hours of image downloads per 400 stars, and on the
four samples it changed nothing beyond what the pooled numbers already give. So v5 does two things instead:

1. **The cutoff:** the 1,600 measured stars' sky dips are in the pool (`kind: control`), so every search's floor
   already allows for them (long dips 15.82 -> 16.08). Searches do not measure their own sky (`per_search: false`;
   the first design's 90% coverage rule was dropped before any use).
2. **Gate S1 (new, last):** for a dip that passes every other check, the sky next to the star is measured at that
   time (`skyctl.sky_check`). If the sky shows its own dip there (local depth z of 4 or more, the background
   check's limit, on the star's noise scale), the camera or background made the dip and it fails. No cut-out means
   not measured, and the dip does not pass. Fail-on-purpose test: `tests/test_single_dip_control.py`.

S1 on the 37 stored real dips that pass every other check (`scripts/sky_check.py`, column `sky_z`): 36 pass, all
measured. One fails: TIC 366675563 (TTS-0084, 15 h, SES 7.28, sky z 6.2), a weak lead already below the cutoff.
Solo (TIC 193980106): sky z 1.9, passes; under v4 and v5 alike it is above the cutoff (39.71 vs 15.82 and 16.08).

| Replay of all six samples | v4 | v5 |
| --- | --- | --- |
| Upside-down false alarms | 0 | 0 |
| Planted fakes passing (of 1,600) | 229 | 229 |
| Real dips above the cutoff and passing every check | 3 (TTS-0013: TIC 66692069, 92026919, 193980106) | the same 3 |
