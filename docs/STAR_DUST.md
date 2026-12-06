# The star's size is corrected for dust (deep_tests_v12)

**In short:** DIPLO works out a star's size from how bright it looks and how far away it is. Dust between us and a
far star makes it look fainter than it is, and DIPLO ignored that dust. So far stars came out too small, their
density too high, and real planets around them failed the star-density test. From `deep_tests_v12` (configs
`quick@7` and `full@7`) the brightness is first corrected with the dust estimate the TESS Input Catalog (TIC)
gives for the star, used only when a second estimate (the star's own Gaia colour, or Gaia's own dust estimate when
the TIC's temperature came from that colour) agrees with it, and the star's density error is taken as a ratio. At
the head commit, on 28 dusty NASA-confirmed planets run through the real density test: 24 pass (was 20), 4 not
measured (2 of them passed before), none fail (was 8). On 20 dusty NASA false positives the density test alone
catches 3 (was 6), and 9 are not measured (was 4). Sample D (below, pending) checks the false-positive side on
stars not used before.

Think of judging a lamp's wattage by how bright it looks across the room: fine in clear air, too low through fog.
The fix is to estimate the fog first, and to check the estimate against the lamp's colour.

(`deep_tests_v11` is the exposure-time change of diplo #66, on hold, which Transit Trials docs already name.
This file builds on v10 and does not include it.)

## What happened

Two Transit Trials hourly hunts (TTS-0198 on 5 Dec, TTS-0204 on 6 Dec 2026) gave four stars at 560-890 pc a
dip that passed the pixel and LEO-Vetter tests, and each one failed `stellar.density_match` (3.3 to 5.4 sigma).
DIPLO's own information row `stellar.gaia_radius` had already flagged every one: our radius was 30-47% below
Gaia DR3's FLAME radius and the TIC's. Seen twice, so it was scheduled (ROADMAP, "Fix what recurs").

| Star (TIC) | Distance | TIC E(B-V) | E(B-V) from its colour | Radius v10 | Radius v12 | Gaia FLAME | TIC |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 339045240 | 564 pc | 0.52 | 0.51 +- 0.05 | 0.77 | 1.48 +- 0.22 | 1.30 | 1.46 |
| 114150604 | 887 pc | 0.34 | 0.32 +- 0.04 | 1.04 | 1.59 +- 0.15 | 1.49 | 1.54 |
| 54788537 | 876 pc | 0.36 | 0.35 +- 0.05 | 0.96 | 1.51 +- 0.16 | 1.54 | 1.49 |
| 210523180 | 729 pc | 0.43 | 0.44 +- 0.04 | 0.91 | 1.58 +- 0.18 | 1.62 | 1.62 |

(solar radii.) These four stars motivated the change (`motivated_by` in the file). Their density tests have not
been re-run under v12, and they are not evidence for it; none of the numbers below was chosen from them.

## The rule (`calibration/deep_tests_v12.yaml`)

The file has three parts. They were built and judged together because each one closes a hole the others open;
sample C below shows what each part does on its own.

1. **`star_dust`: correct for dust.** Dust in the Gaia G band `A_G = 2.740 x E(B-V)` (Casagrande & VandenBerg
   2018) and in 2MASS Ks `A_Ks = 0.306 x E(B-V)` (Yuan, Liu & Xiang 2013), with E(B-V) the TIC's own `ebv`. Its
   error is the TIC's `e_ebv` plus 20% of E(B-V) for the dust map itself (`sys_frac`, a round number set before any
   result), drawn in its own random stream, so a star with no dust gets exactly the old answer.
2. **`star_dust.colour_check`: use the catalogue's dust only when a second estimate agrees** (added after the second
   Fable review; second estimate fixed after the third). If the two disagree by more than 3 combined error bars, or
   no second estimate can be made, the TIC's value is not used: beyond 150 pc a size from the G band is then *not
   measured*; within 150 pc dust is ignored, as before (the method line says the TIC value was not trusted). A TIC
   value listed without an error takes the second estimate's error, never zero. The second estimate depends on where
   the TIC temperature came from (TIC column `TeffFlag`):
   - **Temperature from a spectrum** (`spect`): the star's Gaia BP-RP colour against the dust-free colour of a star
     at that temperature (Pecaut & Mamajek 2013 table, version 2022.04.16): `E(B-V) = (BP-RP - dust-free BP-RP) /
     1.339` (`R_BP - R_RP`, Casagrande & VandenBerg 2018), error from 150 K and 0.04 mag of star-to-star spread.
   - **Temperature from the colour** (anything else, mostly `dered`): the TIC made that temperature from the same
     colour after removing its own E(B-V), so the colour would hand the TIC's value straight back and could never
     disagree (the third Fable review's blocking point). These stars are checked against Gaia DR3's own reddening
     from GSP-Phot (`ebpminrp_gspphot / 1.339`), which fits the Gaia BP/RP spectrum and parallax without the TIC.
     Its published intervals are far too narrow, so its error is a floor of 0.04 (about 0.1 mag in A_G; Andrae et
     al. 2023 report it reads too much dust in nearly dust-free stars) plus the same 20%. No GSP-Phot value: not
     trusted.

   The case that prompted the check: TOI-4507 at 178 pc (temperature from a spectrum), listed with E(B-V) 0.51,
   whose colour says 0.01 +- 0.05; the correction had made this correctly sized star twice too big.
3. **`density_match.star_log`: the star's density error as a ratio** (added after the first Fable review). The dust
   estimate can make a far star's density uncertain by tens of percent; with a plain +- error, three error bars then
   reached zero and no density, however low, could fail (at E(B-V) 0.5 every low density passed). The star's side
   of the test is now judged on log10 density with the spread of the same draws. This part applies to every star
   under v12. For a typical star (density known to about 15%) the window moves slightly: a little stricter below
   the star's density, a little looser above.

- **No E(B-V) in the TIC.** Within 150 pc dust is ignored, as before (the method line says so). Beyond 150 pc a
  G-band size is not measured; a red dwarf's size from Ks is kept, because Ks feels about a ninth of the dust G does
  (the method line says it was not corrected). A star that is not measured leaves LEO-Vetter and the Gaia
  heavy-companion check on the TIC's own radius and mass, as they already did (`pipeline._mass`, `vetters.leo`).
- The corrected size and mass feed every deep test that reads the star: density match, LEO-Vetter, the Gaia
  companion mass, and the information-only second opinions. Every other v10 setting is kept, and
  `quick@6`/`full@6` and older give exactly their old results (a test pins the released 0.8.0 numbers).

Which densities a dip may read and still pass, for a made-up star of true density 0.50 solar:

| TIC E(B-V) | Fit densities that pass, as multiples of the star's (tried 0.02 to 5) |
| --- | --- |
| 0.1 | 1 only (0.5 and 2 fail) |
| 0.3 | 0.5 to 2 |
| 0.5 | 0.3 to 3 |

So on a very dusty star the test still rules out a far mismatch but is looser, because the star's size really is
less certain there.

## Checks on stars that did not prompt it

All on professionally settled stars: NASA Exoplanet Archive confirmed planets and the TESS team's (TFOPWG)
dispositions. Ranges are 95% (Wilson for counts, bootstrap for medians). The rules for samples B and C were written
before their stars were measured (`docs/star_dust/sample_*_RULE.md`). Every star is listed in `docs/star_dust/`.
All tables below are from the code at commit 01cc5d0 (the colour check and the ratio error both in); the per-star
files were rewritten from those runs. **These tables are from before the third review's fix (the GSP-Phot check):
they describe the colour check only and are kept as the record. The rule that ships is measured in the section
"After the third Fable review" below; quote those numbers.**

**A. Star size, 200 random confirmed hosts beyond 150 pc** (4500-7500 K; 192 measured, the other 8 lack a TIC
mass or temperature under both files; the colour check rejects none of them). `scripts/star_dust_check.py`,
`scripts/star_dust_resize.py`, `sample_a_sizes.csv`.

| Hosts | Stars | Median ours / published, v10 -> v12 | Within 10% | Within 3 sigma (median error bar) |
| --- | --- | --- | --- | --- |
| All | 192 | 0.966 (0.95-0.98) -> 1.033 (1.02-1.05) | 110 -> 124 (50-64% -> 58-71%) | 171 -> 183 (4.3% -> 5.4%) |
| E(B-V) below 0.05 | 107 | 0.978 -> 1.021 | 74 -> 74 | 101 -> 101 |
| E(B-V) 0.05-0.15 | 71 | 0.960 -> 1.052 | 35 -> 40 | 64 -> 68 |
| E(B-V) 0.15-0.2 | 7 | 0.815 -> 0.995 | 0 -> 6 | 4 -> 7 |
| E(B-V) 0.2 and up | 6 | 0.769 -> 1.130 | 0 -> 3 | 1 -> 6 |

**B. Star size, every other confirmed host with E(B-V) 0.2 or more** (same query, not in A; 45 measured under
v10), because A had only six stars as dusty as the four that prompted the change. `sample_b_sizes.csv`. The colour
check rejects one: TOI-4507 (v10 size 1.04, published 1.04), now not measured.

| Hosts | Stars | Median ours / published, v10 -> v12 | Within 10% | Within 3 sigma (median error bar) |
| --- | --- | --- | --- | --- |
| E(B-V) 0.2-0.3 | 25 | 0.787 (0.75-0.86) -> 1.062 (1.00-1.19) | 4 -> 14 | 11 -> 25 (4% -> 8%) |
| E(B-V) 0.3 and up | 19 | 0.634 (0.61-0.70) -> 1.056 (1.00-1.13) | 0 -> 11 | 3 -> 19 (4% -> 12%) |
| All measured both ways | 44 | 0.725 (0.71-0.77) -> 1.059 (1.03-1.11) | 4 (4-21%) -> 25 (42-70%) | 14 -> 44 |

**C. The real density test, one transit fit per star, judged three ways** (TOI list; beyond 150 pc, 4500-7500 K,
period 0.5-20 days, E(B-V) 0.15 or more; 30 random of each group; plus TOI-4507.01 and TOI-2537.01, which the
second review named). Each star's fit was made once and its density profile saved, then judged as: **A** v10
(dust ignored, plain error), **B** v12's star with the plain error (dust only), **C** v12 as shipped.
`scripts/star_dust_sample_c_select.py`, `_fit.py`, `_judge.py`; `sample_c_density.csv`.

| Group | Measured | Pass A -> B -> C | Fail (caught) A -> B -> C | Not measured |
| --- | --- | --- | --- | --- |
| Confirmed or known planets (CP, KP) | 28 of 30 | 20 -> 28 -> 28 (53-85% -> 88-100%) | 8 -> 0 -> 0 | 0 |
| False positives (FP) | 20 of 26 | 10 -> 13 -> 12 | 6 (15-52%) -> 3 -> 4 (8-42%) | 4 |

The rest had no light curve in the archive (two planets, six false positives), or their fit had not finished when
the run was stopped (four false positives, listed with no result). Every change:

- **Planets, fail -> pass (8, all from the dust step):** TOI-4530.01, 2580.01, 2152.01, 5796.01, 2245.01, 6979.01,
  2818.01, 4379.01. None pass -> fail. The ratio error changes no planet.
- **False positives:** TOI-2004.01 and TOI-3165.01 fail -> pass. For TOI-2004.01 the v10 size was wrong (1.97 against
  the TIC's 2.46), so it had been caught for a wrong reason. TOI-3165.01 is a real mismatch: the dip reads 0.42 of
  the corrected star's density, and it passes only because the dust makes the star's density less certain. TOI-2816.01
  goes fail -> pass -> fail: the dust step lets it through and the ratio error catches it again.
- **The two named stars:** TOI-4507.01 goes pass -> not measured (the colour check refuses the TIC's dust; it can't
  be a pass with a wrong size, and it is no longer ruled out by one). TOI-2537.01 fails in all three (a long-period
  planet with few transits; this change does not touch why).

Other tests (pixels, odd/even, LEO-Vetter) still judge every false positive; this table is the density test alone.

## After the third Fable review: the colour check was not independent

The third review (commit 82148d7) found that for most stars the colour check compared the TIC's dust with itself:
the TIC works out a temperature from the Gaia colour after removing its own E(B-V), so reading the dust back off
that colour at that temperature returns the same value. Splitting samples A and B by the TIC's `TeffFlag` confirms
it (`scripts/star_dust_review3_split.py`): for the 137 stars whose temperature came from the colour (`dered`) the
check's disagreement had an rms of 0.25 error bars and 82% agreed within 0.4; for the 99 with a spectroscopic
temperature, 0.79 and 44%. So those 137 stars were checked against nothing. Fix: they are now checked against Gaia
DR3 GSP-Phot (rule 2 above); spectroscopic-temperature stars keep the colour check. Disclosure: the 0.04 floor is a
round number, but it was set after looking at how GSP-Phot and the TIC agree on samples A and B (median gap
-0.01, robust spread 0.03 at E(B-V) under 0.1 and 0.08-0.12 at 0.2 or more), so the figures below are not blind.

Everything below re-measured from the same cached TIC and Gaia rows (`scripts/star_dust_review3_recheck.py`,
`docs/star_dust/review3_sizes.csv`; sample C: `scripts/star_dust_review3_refresh_c.py` adds the two new columns to
each saved star record, then `scripts/star_dust_sample_c_judge.py`, `docs/star_dust/sample_c_density_review3.csv`):

| | v10 | v12, colour check only | v12 now |
| --- | --- | --- | --- |
| A: 192 hosts beyond 150 pc, size within 10% of published | 110 | 124 | 120 |
| A: size not measured | 0 | 0 | 5 |
| B: 45 hosts with E(B-V) 0.2 or more, size within 10% | 5 | 25 | 20 |
| B: size not measured | 0 | 1 | 7 |
| C: 28 dusty confirmed planets, density test passes | 20 | 28 | 24 (69-94%), 4 not measured, 0 fail |
| C: 20 measured dusty false positives, density test fails | 6 | 4 | 3 (5-36%), 9 not measured |
| Wrong dust caught: TIC E(B-V) raised by 0.3 on the 137 colour-temperature stars | - | almost none (the check can't disagree) | 97 refused, 8 no GSP-Phot (not measured), 32 let through |

What it costs: every new loss is a size or density test that is now *not measured*, never a wrong answer. 11 of
the 237 hosts lose their size: 8 because Gaia publishes no GSP-Phot reddening for them, 3 because the two estimates
disagree and the TIC value gave the published size, so GSP-Phot is probably the one that is wrong: TOI-892 and
HATS-55 (GSP-Phot about 0.02 where the TIC says 0.34 and 0.22) and WISPIT 1 (the other way round: TIC 0.07, GSP-Phot
0.46). In sample C the same thing happens to 2 planets and 3 false positives;
one false-positive catch (TOI-1023.01) becomes not measured. Still clearly better than v10 on sizes, and no
planet fails.

Not done yet, queued: a fresh sample drawn with a new seed and judged once (the samples above have now shaped every
part of the rule); the four false positives whose sample C fits were stopped; the four scorecard lines that went
up, star by star; a 3D dust map comparison.

## What this says, plainly

- **Real planets:** on dusty stars the density test stopped throwing them away: 8 of 28 failed before, none now;
  24 pass and 4 are not measured (2 of those 4 passed under v10: TOI-1923.01 and TOI-4329.01). That comes from the
  dust correction itself; the not-measured ones come from the second-estimate check.
- **False positives:** the density test alone catches 3 of 20 dusty ones instead of 6, and 9 are not measured
  instead of 4 (so 5 lose a density test, one of them a catch, TOI-1023.01). That is the cost, and the main doubt.
  Sample D runs 91 dusty false positives not used before, plus the 4 sample C fits that were stopped.
- **Doubt, queued:** on heavily dusty stars the sizes ran about 6% large under the colour-only check (sample B
  median 1.059, range 1.03-1.11; 18 of 44 more than 10% large, 1 more than 10% small). A 6% bigger star reads 17% less dense, which
  makes the test slightly kinder to a diluted eclipsing pair. The old sizes were 27% small on the same stars, so the
  error is much smaller, but it has a direction. Comparing with a 3D dust map is the follow-up.
- **What the deep scorecard can and cannot see:** its stars are mostly bright and near, so few have much dust, and
  its false-positive lines do not all reach the slow tests (ROADMAP test bench B is still owed). Sample C is the
  direct check on dusty stars; the scorecard is the check that nothing else moved, including what the ratio error
  does to ordinary stars.
- **Registration.** The registry row is in this pull request so the shipped configs load and the tests run; it is
  final only when the deep scorecard passes, and its fingerprint is checked again just before merge.

Tests: `tests/test_star_dust.py` (old path pinned to the released 0.8.0 numbers; a made-up dusty star gets its size
back; missing or untrusted E(B-V) near and far; the colour check refuses a TOI-4507-like star; a star whose TIC
temperature came from the colour is checked against GSP-Phot, red without it; low and high
mismatches fail on dusty and clean stars, go-red, and the low case is shown red without the ratio error).
