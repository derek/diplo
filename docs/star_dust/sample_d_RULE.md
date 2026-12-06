Pre-declared 2026-12-06 ~7:10 AM PT (after the fourth Fable review), at commit 93aef1d's rule, before any star of it is
fitted. Fresh check of the shipped deep_tests_v12 (dust + second-estimate check + ratio error).

Sample D: NASA TOI list (lccache.toi_table), TFOPWG disposition CP or KP ("planets") and FP ("false positives");
Stellar Distance > 150 pc; TOI Teff 4500-7500 K; period 0.5-20 d; TIC E(B-V) >= 0.15 - the sample C query - but ALL
such stars, minus every TIC in samples A, B and C. No random draw. The four sample C false positives whose fits were
stopped (never judged) are fitted here too and reported apart as group c_stopped.
For each: the same single fit as sample C (scripts/star_dust_sample_c_fit.py), then stellar.density_match three ways
(v10; v12 dust only; v12 as shipped) with scripts/star_dust_sample_c_judge.py, after adding the TIC TeffFlag and Gaia
GSP-Phot columns (scripts/star_dust_review3_refresh_c.py).
Report: pass / fail / not measured counts per group with 95% Wilson ranges, every star whose outcome changes, and
not-measured as its own count (never a pass). Nothing in deep_tests_v12 is changed on this result: if it shows the
rule is worse than v10 on balance, that is reported to Derek, not tuned away.
