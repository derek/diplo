# DIPLO 0.8: the flatness check stops rejecting real long transits (design, 5 Dec 2026)

**Status:** design and selection rule, written before any upside-down (null) result was looked at. The planted fakes'
design half had been looked at (numbers below); the sealed half had not.

## The problem, in plain words

Before a signal counts, DIPLO checks that the light is flat outside the dip (gate `G1_oot`). Since periodic_gates v7
the check passes a signal when either

- (a) the leftovers outside the dip are within the 15-minute scatter (`oot_chi2 < 3`), or
- (b) they are within the noise measured at the dip's own length (`oot_chi2_red < 3`, the "red-noise" version) **and**
  their size is under 3% of the dip (`sqrt(oot_chi2) / snr < 0.03`).

The 3% bar in (b) is a fixed size, not a noise level. A dip found at S/N 30 on a star whose slow flicker doubles the
noise at the dip's length (red-noise factor 2) has leftovers of about 2/30 = 7% of its depth from noise alone, so it
can never meet 3%, however flat the star really is. Long dips on big stars are exactly the case where that slow
flicker matters, so this is where real planets are lost.

## Evidence from the design half (fakes planted on real subgiant light curves)

`scripts/flatness_replay.py fakes`: 300 limb-darkened fakes (2-12 Earth radii, 2-60 days, impact parameter 0-0.9)
planted in the TESS light curves of the 524 subgiants searched in Transit Trials TTS-0092 and TTS-0096 to TTS-0113,
searched and vetted with DIPLO 0.7 code and periodic_gates v9. Split fixed before any run: even TIC = design half,
odd TIC = sealed half.

Design half: 142 planted, 121 found. Flatness was the first failure for 30 of 121 (25%; the roadmap's 22-31% from the
hunts). 26 of those 30 pass the red-noise version (`oot_chi2_red < 3`) and fail only the 3% bar; their red-noise
factor is 1.2-3.1 and their leftovers 3.1-16% of the dip. The other 4 have real leftovers even allowing for slow noise
(`oot_chi2_red` 3.1, 3.3, 4.1, 13.5) and stay failed under every rule tried here.

## The candidate rules (fixed before the null was looked at)

- **v9** (today): (a) or (b) as above.
- **R1**: (a), or `oot_chi2_red < 3` alone (the 3% bar dropped).
- **R2(c)**: (a), or `oot_chi2_red < 3` and leftovers under `c` of the dip, for c = 0.10, 0.15, 0.20, 0.25. A
  spotted star's wave (leftovers a third of the dip) still fails.

## How one is chosen (fixed before the null was looked at)

1. On the design half only: count planted fakes kept (passing every gate except the search-score and catalogue gates)
   and upside-down signals that pass every gate except the search score (the false-alarm line, same stars, same code).
2. Keep only the rules whose design-half false-alarm count is no higher than v9's.
3. Of those, take the one that keeps the most design fakes; on a tie, the stricter (smaller c; R1 counts as c = infinity).
4. Grade the chosen rule once on the sealed half (fakes kept and false alarms, both with Wilson 95% ranges, next to
   v9), then on fresh blind set A (Transit Trials TTS-0195) with a plan registered first. Nothing is changed after
   either grade; a problem found there is fixed in a later release on other stars.

Real and upside-down data go through the same code, cleaning and gates.

**Time box (fixed 5 Dec 2026 20:55 UTC, before the null was looked at).** The upside-down run vets every peak above
search score 8 on each star and takes about 30 seconds a star on 4 cores. The false-alarm line uses the stars finished
by 23:30 UTC, whatever they show (each worker goes through its stars in TIC order, so both halves get the same share).
