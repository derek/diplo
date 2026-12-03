# TRICERATOPS: a placeholder answer is not measured (DIPLO 0.7)

**In short:** when TRICERATOPS is missing the star's own numbers it does not stop; it hands back a placeholder
false-positive score. From `deep_tests_v10` (configs `quick@5` and `full@5`) DIPLO reports that as *not measured*,
never as a score. Re-judged on every TRICERATOPS score stored in Transit Trials (60), it changes exactly the three
placeholder answers (Mimic and Sidecar), which had already been set aside by hand, and nothing else.

Think of a Lighthouse audit that cannot load the page and still prints a score of 50: the number looks like a
measurement but is just the default. The fix is to show "error" instead of a score.

## What happened

TRICERATOPS (Giacalone et al. 2021) needs the target star's mass, radius, temperature and parallax. When one is
blank in the TESS catalogue, its `calc_probs` prints "Insufficient information to validate", skips the loop that
scores each scenario, and still works out the probabilities from scores that are all zero. Every scenario comes out
equally likely, so every run gives the same numbers:

| Case | Star | Scenarios | FPP | NFPP | Runs |
| --- | --- | --- | --- | --- | --- |
| Mimic, TTC-0038 | TOI-2265.01 | 21, each 1 in 21 | 0.857 (= 18/21) | 0.286 (= 6/21) | 20, all identical |
| Sidecar, TTC-0037 | TOI-2670.01 | 15, each 1 in 15 | 0.80 (= 12/15) | 0 | 20, all identical |

DIPLO's log check knew the tool's outage messages but not this one, so the placeholder was reported as an FPP. That
breaks the rule that a missing value is never a measurement. It happened twice, so it was scheduled (ROADMAP 0.7).

## The rule (`calibration/deep_tests_v10.yaml`, `triceratops.degenerate`)

The score is *not measured* when any of these holds. The same rule for every star; there is no cutoff to tune.

1. **Missing inputs** (`require_star: [mass, rad, Teff, plx]`): the target's row in the tool's own star table has
   one of them blank, not finite, or (mass, radius) not positive. Checked before the runs, so no hour is spent.
2. **The tool says so**: its log contains "Insufficient information to validate".
3. **Every scenario equally likely** (`uniform_scenarios`): all scenario probabilities equal to floating-point
   precision (`rel_tol` 1e-9).
4. **Every run identical** (`identical_runs`): two or more runs gave exactly the same probability for every
   scenario. Each run draws fresh random samples, so real runs always differ. One exception: when a single scenario
   takes all of the probability and every other one rounds to exactly 0, random sampling cannot show in the answer,
   so identical runs prove nothing there and the score is kept.

Nothing else changes: `validate_below`, `nfpp_below`, `n_runs` and the pixel-exclusion rule are v9's. The guard can
only turn a score into *not measured*; it can never create a pass. `deep_tests_v9` and older (configs `quick@4`,
`full@4` and earlier) give exactly their old results.

## Checks

- `tests/test_triceratops_guard.py`: each rule fails once on purpose, including the two stored placeholder answers
  (Mimic, Sidecar) and a fake tool that behaves like TRICERATOPS 1.1 with a blank mass; the old cutoff file still
  reports the placeholder (the bug), a complete star keeps its score, and v10 changes nothing but the guard.
- `scripts/triceratops_guard_replay.py <transit-trials checkout>`: every stored score re-judged old against new
  (3 Dec 2026, Transit Trials main e21b926): 60 stored results; 3 change, all `info -> unmeasured`, the Mimic and
  Sidecar placeholders (one Mimic file, two Sidecar files); 31 info, 14 fail, 4 pass and 8 already-unmeasured
  results unchanged. Of the 14 stored multi-run scores that were real, none had identical runs. The replay cannot
  test rule 1 (stored records do not keep the tool's star table) and judges rule 3 on the five scenarios a record
  keeps.
- The Transit Trials deep scorecard does not run TRICERATOPS, so it cannot move; it still runs on the pull request
  as the release rules require.

## What it does not do

It does not supply a missing mass. Sidecar's supplementary run (`deep_mass_supplementary.json`) gave the same
placeholder even with a mass given to DIPLO, because TRICERATOPS reads its own copy of the TESS catalogue. Feeding
the tool a measured mass (for example from Gaia) would make those stars measurable; that would change scores, so
it would be a separate science change.
