# The star's size is corrected for dust (deep_tests_v12)

**In short:** DIPLO works out a star's size from how bright it looks and how far away it is. Dust between us and a
far star makes it look fainter than it is, and DIPLO ignored that dust. So far stars came out too small, their
density came out too high, and real planets around them could fail the star-density test. From `deep_tests_v12`
(configs `quick@7` and `full@7`) the brightness is first corrected with the dust estimate the TESS Input Catalog
(TIC) already gives for every star. On 192 confirmed planets' host stars beyond 150 pc, the size now lands within
10% of the published one for 124 stars, up from 110; on the 13 dustiest, for 9, up from 0.

Think of judging a lamp's wattage by how bright it looks across the room: fine in clear air, too low through fog.
The fix is to estimate the fog first.

## What happened

Two Transit Trials hourly hunts (TTS-0198 on 5 Dec, TTS-0204 on 6 Dec 2026) gave four stars at 560-890 pc a
dip that passed the pixel and LEO-Vetter tests, and each one failed `stellar.density_match` (3.3 to 5.4 sigma).
DIPLO's own information row `stellar.gaia_radius` had already flagged every one: our radius was 30-47% below
Gaia DR3's FLAME radius and the TIC's. With the TIC's size, each dip's density fits the star. Seen twice, so it was
scheduled (ROADMAP, "Fix what recurs").

| Star (TIC) | Distance | TIC E(B-V) | Radius v10 | Radius v11 | Gaia FLAME | TIC |
| --- | --- | --- | --- | --- | --- | --- |
| 339045240 | 564 pc | 0.52 | 0.77 | 1.48 +- 0.22 | 1.30 | 1.46 |
| 114150604 | 887 pc | 0.34 | 1.04 | 1.59 +- 0.15 | 1.49 | 1.54 |
| 54788537 | 876 pc | 0.36 | 0.96 | 1.51 +- 0.16 | 1.54 | 1.49 |
| 210523180 | 729 pc | 0.43 | 0.91 | 1.58 +- 0.18 | 1.62 | 1.62 |

(solar radii; v10 and v11 from `transit.star.measure` with each file's settings.) These four stars motivated the
change (`motivated_by` in the file); none of the numbers below was chosen from them.

## The rule (`calibration/deep_tests_v12.yaml`, `star_dust`)

- The dust in the Gaia G band is `A_G = 2.740 x E(B-V)` (Casagrande & VandenBerg 2018) and in the 2MASS Ks band
  `A_Ks = 0.306 x E(B-V)` (Yuan, Liu & Xiang 2013). E(B-V) is the TIC's own `ebv` column, the value the TIC used
  to correct its temperature, so the temperature and the brightness DIPLO uses stay consistent.
- Its error is the TIC's `e_ebv` plus 20% of E(B-V) for the dust map itself (`sys_frac`, a round number set before
  any result was computed), drawn in the size's Monte Carlo, in its own random stream: a star with no dust gets
  exactly the old answer.
- A star beyond 150 pc with no E(B-V) in the TIC: a size from the G band is *not measured* (never a size that is
  too small); a red dwarf's size from Ks is kept, because Ks feels about a ninth of the dust G does, and the
  method line says so.
- The corrected size and mass are used by every deep test that reads the star: the density match, LEO-Vetter,
  the Gaia companion mass, and the information-only second opinions. Nothing else changes: every v10 setting is
  kept, and `quick@6`/`full@6` and older give exactly their old results.

## Check on confirmed planets (not our own candidates)

`scripts/star_dust_check.py`: 200 confirmed planets' host stars from the NASA Exoplanet Archive (TIC id known,
beyond 150 pc, 4500-7500 K, published radius with an error; random sample, seed 20261206). 192 were measured both
ways (the other 8 lack a number DIPLO needs, such as the TIC mass or temperature, under both files alike). Every star is in
[star_dust_check.csv](star_dust_check.csv). Ranges are 95% Wilson intervals.

| Hosts | Stars | Median ours / published, v10 -> v11 | Within 10%, v10 -> v11 | Within 3 sigma, v10 -> v11 |
| --- | --- | --- | --- | --- |
| All | 192 | 0.966 -> 1.031 | 110 -> 124 (57% -> 65%; 50-64% -> 58-71%) | 171 -> 181 (84-93% -> 90-97%) |
| E(B-V) below 0.05 | 107 | 0.978 -> 1.021 | 74 -> 74 | 101 -> 101 |
| E(B-V) 0.05-0.15 | 71 | 0.960 -> 1.052 | 35 -> 40 | 64 -> 66 |
| E(B-V) 0.15 and up | 13 | 0.795 -> 1.038 | 0 -> 9 (0-23% -> 42-87%) | 5 -> 13 |

What this says, plainly:

- On dusty stars the gain is clear (0 of 13 within 10% before, 9 after; the ranges do not overlap).
- On the whole sample, the within-10% and within-3-sigma counts rise, but their 95% ranges overlap, so that part
  is not called an improvement on its own.
- **A doubt, queued to watch:** on lightly reddened stars the new sizes run 2-5% *large* (median 1.021 and 1.052),
  where the old ones ran 2-4% small. The TIC's E(B-V) may be slightly high for nearer stars. It is smaller than
  the typical error of a star's size, and it moves the density test in the safe direction for planets, but a
  size that is too big also makes a star look less dense, which could let a diluted eclipsing pair with a long
  dip fit. The deep scorecard's false-positive lines are the check on that.
- **The cost:** the dust estimate has its own error, so on very dusty stars the star's density is less certain
  (TIC 339045240: 0.34 +- 0.16 solar, was 2.47 +- 0.36), and the density test can rule out less there. That is
  honest: the old, tighter number was wrong.

Tests: `tests/test_star_dust.py` (old files unchanged, a made-up dusty star gets its size back, missing E(B-V) is
not measured, and the density test still fails a far mismatch: go-red).
