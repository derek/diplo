# The star's size is corrected for dust (deep_tests_v12)

**In short:** DIPLO works out a star's size from how bright it looks and how far away it is. Dust between us and a
far star makes it look fainter than it is, and DIPLO ignored that dust. So far stars came out too small, their
density too high, and real planets around them failed the star-density test. From `deep_tests_v12` (configs
`quick@7` and `full@7`) the brightness is first corrected with the dust estimate the TESS Input Catalog (TIC)
already gives for every star, and the star's density error is taken as a ratio. On 28 dusty NASA-confirmed planets
run through the real density test, 28 pass (was 21; none lost). On 22 dusty NASA false positives the density test
now catches 4 (was 6).

Think of judging a lamp's wattage by how bright it looks across the room: fine in clear air, too low through fog.
The fix is to estimate the fog first.

(`deep_tests_v11` is the exposure-time change of diplo #66, on hold, which Transit Trials docs already name.
This file builds on v10 and does not include it.)

## What happened

Two Transit Trials hourly hunts (TTS-0198 on 5 Dec, TTS-0204 on 6 Dec 2026) gave four stars at 560-890 pc a
dip that passed the pixel and LEO-Vetter tests, and each one failed `stellar.density_match` (3.3 to 5.4 sigma).
DIPLO's own information row `stellar.gaia_radius` had already flagged every one: our radius was 30-47% below
Gaia DR3's FLAME radius and the TIC's. Seen twice, so it was scheduled (ROADMAP, "Fix what recurs").

| Star (TIC) | Distance | TIC E(B-V) | Radius v10 | Radius v12 | Gaia FLAME | TIC |
| --- | --- | --- | --- | --- | --- | --- |
| 339045240 | 564 pc | 0.52 | 0.77 | 1.48 +- 0.22 | 1.30 | 1.46 |
| 114150604 | 887 pc | 0.34 | 1.04 | 1.59 +- 0.15 | 1.49 | 1.54 |
| 54788537 | 876 pc | 0.36 | 0.96 | 1.51 +- 0.16 | 1.54 | 1.49 |
| 210523180 | 729 pc | 0.43 | 0.91 | 1.58 +- 0.18 | 1.62 | 1.62 |

(solar radii.) These four stars motivated the change (`motivated_by` in the file). Their density tests have not
been re-run under v12, and they are not evidence for it; none of the numbers below was chosen from them.

## The rule (`calibration/deep_tests_v12.yaml`)

- **`star_dust`.** Dust in the Gaia G band `A_G = 2.740 x E(B-V)` (Casagrande & VandenBerg 2018) and in 2MASS Ks
  `A_Ks = 0.306 x E(B-V)` (Yuan, Liu & Xiang 2013). E(B-V) is the TIC's own `ebv` column, the value the TIC used
  to correct its temperature, so the temperature and brightness DIPLO uses stay consistent. Its error is the TIC's
  `e_ebv` plus 20% of E(B-V) for the dust map itself (`sys_frac`, a round number set before any result), drawn in
  the size's Monte Carlo in its own random stream: a star with no dust gets exactly the old answer.
- **No E(B-V) in the TIC.** Within 150 pc dust is ignored, as before (the method line says so). Beyond 150 pc a size
  from the G band is *not measured*, never a size that is too small; a red dwarf's size from Ks is kept, because Ks
  feels about a ninth of the dust G does (the method line says it was not corrected). A star that is not measured
  leaves LEO-Vetter and the Gaia heavy-companion check on the TIC's own radius and mass, as they already did.
- **`density_match.star_log`.** The star's side of the density test is judged on log10 density, with the spread of
  the same Monte Carlo draws. The dust estimate can make a far star's density uncertain by tens of percent; with a
  plain +- error, three error bars then reach zero and no density, however low, could fail (found by the Fable
  review of diplo #131: at E(B-V) 0.5 every low density passed). As a ratio the error never reaches zero. For a
  star whose density is known to a few percent the two forms give nearly the same answer.
- The corrected size and mass feed every deep test that reads the star: density match, LEO-Vetter, the Gaia
  companion mass, and the information-only second opinions. Every other v10 setting is kept, and
  `quick@6`/`full@6` and older give exactly their old results.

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
dispositions. Ranges are 95% (Wilson for counts, bootstrap for medians). Rules for samples B and C were written
before their stars were measured (`docs/star_dust/sample_*_RULE.md`). Every star is listed in `docs/star_dust/`.

**A. Star size, 200 random confirmed hosts beyond 150 pc** (4500-7500 K; 192 measured, the other 8 lack a TIC
mass or temperature under both files). `scripts/star_dust_check.py`, `sample_a_sizes.csv`.

| Hosts | Stars | Median ours / published, v10 -> v12 | Within 10% | Within 3 sigma |
| --- | --- | --- | --- | --- |
| All | 192 | 0.966 -> 1.031 | 110 -> 124 (50-64% -> 58-71%) | 171 -> 181 (84-93% -> 90-97%) |
| E(B-V) below 0.05 | 107 | 0.978 -> 1.021 | 74 -> 74 | 101 -> 101 |
| E(B-V) 0.05-0.15 | 71 | 0.960 -> 1.052 | 35 -> 40 | 64 -> 66 |
| E(B-V) 0.15-0.2 | 7 | 0.815 -> 0.995 | 0 -> 6 | 4 -> 7 |
| E(B-V) 0.2 and up | 6 | 0.769 -> 1.130 | 0 -> 3 | 1 -> 6 |

**B. Star size, every other confirmed host with E(B-V) 0.2 or more** (same query, not in A; 45 of 50 measured),
because A had only six stars as dusty as the four that prompted the change. `sample_b_sizes.csv`.

| Hosts | Stars | Median ours / published, v10 -> v12 | Within 10% | Within 3 sigma (median error bar) |
| --- | --- | --- | --- | --- |
| E(B-V) 0.2-0.3 | 25 | 0.787 (0.75-0.86) -> 1.062 (1.00-1.19) | 4 -> 14 | 11 -> 25 (4% -> 8%) |
| E(B-V) 0.3 and up | 20 | 0.636 (0.61-0.70) -> 1.072 (1.02-1.13) | 1 -> 12 | 4 -> 19 (4% -> 12%) |
| All | 45 | 0.727 (0.71-0.77) -> 1.062 (1.04-1.11) | 5 (4-24%) -> 26 (43-71%) | 15 -> 44 |

**C. The real density test, one transit fit per star, old star against new** (TOI list; beyond 150 pc,
4500-7500 K, period 0.5-20 days, E(B-V) 0.15 or more; 30 random of each group). `scripts/star_dust_sample_c_*.py`,
`sample_c_density.csv`.

| Group | Measured | Pass, v10 -> v12 | Fail, v10 -> v12 | Not measured |
| --- | --- | --- | --- | --- |
| Confirmed or known planets (CP, KP) | 28 of 30 | 21 (57-87%) -> 28 (88-100%) | 7 -> 0 | 0 -> 0 |
| False positives (FP) | 22 of 29 | 11 -> 13 | 6 (13-48%) -> 4 (7-39%) | 5 -> 5 |

The rest had no light curve in the archive (one false positive's fit did not finish). Every change: seven planets
fail -> pass (TOI-4530.01, 2580.01, 2152.01, 2818.01, 2245.01, 4379.01, 6979.01; in each the v12 radius is within
7% of the TIC's), no planet pass -> fail; two false positives fail -> pass (TOI-3165.01, 2004.01). In both of
those the v10 radius was the wrong one (0.74 and 1.97 against the TIC's 1.13 and 2.46), so the density test had
caught them for a wrong reason. Other tests (pixels, odd/even, LEO-Vetter) still judge them; this table is the
density test alone.

## What this says, plainly

- **Real planets:** on dusty stars the density test stopped throwing them away: 7 of 28 failed before, none now.
- **False positives:** the density test alone catches 4 of 22 dusty ones instead of 6. That is the cost, and it is
  where the deep scorecard and the other tests must hold the line.
- **Doubt, queued:** on heavily dusty stars the new sizes run about 6% large (sample B median 1.062, range
  1.04-1.11; 18 of 45 more than 10% large, 1 more than 10% small). A 6% bigger star reads 17% less dense, which
  makes the test slightly kinder to a diluted eclipsing pair. The old sizes were 27% small on the same stars, so the
  error is much smaller, but it has a direction. A later fix could check the TIC's E(B-V) against a 3D dust map
  (for example Gaia's own A_G) before trusting it.
- **What the deep scorecard can and cannot see:** its stars are mostly bright and near, so few have much dust, and
  its false-positive lines do not all reach the slow tests (ROADMAP test bench B is still owed). Sample C above is
  the direct check on dusty stars; the scorecard is the check that nothing else moved.

Tests: `tests/test_star_dust.py` (old files unchanged; a made-up dusty star gets its size back; missing E(B-V) near
and far; low and high mismatches fail on dusty and clean stars, go-red; the ratio error keeps a low density failing
at E(B-V) 0.1, 0.3 and 0.5; a star that is not measured still leaves the companion check a mass).
