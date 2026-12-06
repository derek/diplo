Pre-declared 2026-12-06 ~02:10 AM PT, before any light curve is fitted:
Sample C: NASA TOI list (lccache.toi_table), TFOPWG disposition CP or KP ("planets") and FP ("false positives");
Stellar Distance > 150 pc; TOI Teff 4500-7500 K; period 0.5-20 d; TIC E(B-V) >= 0.15. Random 30 of each (seed 1206).
For each: DIPLO's own light curve (data.load), periodic.prep, fit_periodic at the TOI period/epoch/duration (one fit),
then stellar.density_match with the v10 star (dust ignored, deep_tests_v10) and with the v12 star (deep_tests_v12).
Report every star whose outcome changes, and pass/fail/unmeasured counts with 95% Wilson ranges. Nothing is tuned on it.
