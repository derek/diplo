# DIPLO 0.8: a looser size bar in the flatness check (design, 5 Dec 2026)

**Status:** built (periodic_gates_v10, configs quick@6 / full@6; the giant gate list is unchanged). The design and selection rule below
were written before any upside-down (null) result was looked at; results and the choice are at the end.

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

Design half (final rows): 146 planted, 124 found. Flatness was the first failure for 36 of 124 (29%; the roadmap's
22-31% from the hunts). 31 of those 36 pass the red-noise version (`oot_chi2_red < 3`) and fail only the 3% bar; their
red-noise factor is 1.2-3.2 and their leftovers 3.1-16% of the dip. The other 5 have real leftovers even allowing for
slow noise and stay failed under every rule tried here. (A first look at 142 rows during the run gave 30 and 26; the
numbers above are from the finished rows.)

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

## Result (5 Dec 2026)

All 524 stars finished inside the time box (0 errors; 300 fakes, each once; 524 stars upside down, each once; 3,448
upside-down peaks; no fake used a default star size). Raw rows: project folder `diplo-0.8/flatness-replay/`
(`out/fakes_*.jsonl`, `out/null_*.jsonl`; SHA-256 of the sorted per-file hashes `7f41b83d...`). The counts are
re-made by `scripts/flatness_select.py`.

Design half (146 planted fakes, 252 stars upside down, 1,703 peaks). "Kept" = passes every gate except the search
score and the catalogue gates; "upside-down" = upside-down signals that pass every gate except the search score.

| Rule | Fakes kept | Upside-down signals (stars) |
| --- | --- | --- |
| v9 (3% bar) | 47 (32%) | 36 (34) |
| R2(0.10) | 68 (47%) | 36 (34) |
| R2(0.15) | 74 | 38 (36) |
| R2(0.20) | 76 | 61 (54) |
| R2(0.25) | 76 | 88 (67) |
| R1 (no bar) | 76 | 120 (82) |

By the rule fixed beforehand, only R2(0.10) adds no upside-down signal, so it is chosen: **periodic_gates_v10 =
v9 with rel_cut 0.10**. Dropping the bar altogether keeps 8 more fakes but triples the upside-down signals: on these fakes the bar does
real work against slow-noise false alarms, and 3% was tighter than it needed to be. Real planets have not shown a gain.

**Sealed half, graded once after the choice** (154 planted, 272 stars, 1,745 peaks):

| | v9 | v10 |
| --- | --- | --- |
| Fakes kept | 46 of 154 (30%; 95% range 23-38%) | 67 of 154 (44%; 36-51%) |
| Fakes rescued / lost | | 21 / 0 (dips 4.2-13 hours, 2.7-8.9 Earth radii) |
| Upside-down signals of 1,745 peaks (stars) | 50 (43); 2.9%, range 2.2-3.8% | 52 (44); 3.0%, range 2.3-3.9% |
| Fakes kept and above the frozen search cutoff | 45 | 65 (20 of the 21 rescued) |

The cost, in full: of the 2 extra upside-down signals on the sealed half, one (search score 26.3, an 18.6-hour dip)
is above the frozen search cutoff (14.86), so in a real hunt it would pass the cheap gates as a false alarm and go on to
the deep tests; v9 already let 2 such signals through on this half, v10 lets 3 (on the design half, none either way).
Fakes kept went up by 21 with none lost. Fresh blind set A (Transit Trials TTS-0195) grades real planets and false
positives next.

**Not fixed here.** On both halves about 15 found fakes still fail flatness first with real leftovers even allowing
for slow noise (red-noise number above 3). Those are a cleaning question (the running-median window around long
dips), not the size bar, and are left for a later release designed on other stars.

## Fresh blind set A (Transit Trials TTS-0195), graded once, 5 Dec 2026 23:45 UTC

Plan registered before the run (Transit Trials PR 498, `searches/TTS-0195/plans/plan_0.8.0.md`). 140 settled TOIs (80
planets, 60 false positives), the TOI period given, cheap-gate call only, one measurement per star judged by both
releases' gate files. ESA's Gaia archive answered HTTP 503 during the run; DIPLO used the Heidelberg copy (same DR3).

| | 0.7.1 | 0.8 |
| --- | --- | --- |
| Planets kept (all 80) | 40 | 40 |
| Planets kept on big stars (32) / long transits (8) | 18 / 2 | 18 / 2 |
| Planets kept on ordinary stars (15, control) | 8 | 8 |
| False positives kept (60) | 6 | 6 |
| False positives ruled out / not settled | 46 / 8 | 44 / 10 |

**No measured gain on real planets** (pass mark 1 missed: 0 newly kept, 0 lost). No ordinary planet lost and false
positives kept unchanged (marks 2 and 3 met). The only stars that moved are 4 false positives that no longer fail
flatness: 2 are still ruled out by another cheap gate, 2 are now *not settled* because the mirror test could not be
measured for them (it never is for about 1 in 7 of this set's stars, in both releases). So on real stars the looser
bar has, so far, only let false positives a step further. Per the plan, Derek decides whether 0.8 ships.

## Deep scorecard and Derek's decision (6 Dec 2026)

The deep scorecard on the first version of this PR (which also had a giant_gates_v3 with the same change) had one line
worse: `small_fps_caught` 38 -> 37 (one more settled small false positive passes the quality gates). Three were better:
`small_planets_kept` 52 -> 54, `deep_long_toi_pass` 25 -> 27, `deep_young_pass` 4 -> 6. All four moves are inside their
95% ranges. Derek accepted the trade-off (6 Dec 2026, 01:25 UTC).

The Fable review then pointed out that the giant gate list had never been measured with the looser bar (it has no
mirror test, and the replay judged every signal with the periodic list). giant_gates_v3 was dropped: giant-sized dips
keep v2's 3% bar in 0.8. The deep scorecard re-runs on this version.

**Still owed:** test bench B (false positives that pass the cheap gates, through the slow tests) was meant to ship with
0.8 and was not built; the "which stars flipped" report (test bench C) also does not exist yet. Note on independence:
the same thread designed and graded; the sealed counts and the design counts come from the same files, split by TIC
parity in `scripts/flatness_select.py`.

## Order of work and what is still on trust (6 Dec 2026, after the second Fable review)

File times on the run machine (UTC, 5 Dec): fakes finished 20:29; the last upside-down rows 23:21:24; the counting
script was written and first run on the design half at 23:22:49 (its table and the mechanical choice above came out
of that one command); the sealed half was first counted in the next command, a minute or two later. The design and
sealed rows sit in the same files and were made and counted by the same thread, so "sealed" rests on that order, not
on a separate keeper. A grade by another thread on stars outside the 524, with its pass mark written first, would
remove that doubt.

`scripts/flatness_select.py` now checks that there are 300 fakes and 524 stars, each once, with no error rows, and that
its copy of the rule agrees with the stored v9 outcome and with `gates.evaluate` under v10 on every row (3,696 rows).
It prints the upside-down signals above the search cutoff (sealed: 2 -> 3) and fakes rescued and lost (21 / 0).
Not done: the extra false alarms (the 3 sealed upside-down signals above the cutoff, the scorecard's newly passing
small false positive) have not been run through the deep tests (test bench B).
