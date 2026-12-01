# A second noise test for single dips: the empty-sky control (DIPLO 0.5)

Status: built on a branch, not yet scored. The settings below were fixed on 1 Dec 2026, before any control light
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
