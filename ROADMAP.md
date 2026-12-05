# Roadmap

What is planned for DIPLO, release by release (first proposed 30 Nov 2026; order approved by Derek 1 Dec 2026;
reviewed 2 Dec 2026; 0.8 restless stars added 3 Dec 2026; 0.8 northern exposure times added and later releases moved down one, 3 Dec 2026; speed work added 4 Dec 2026). Derek decides the order.

## At a glance

| Release | What it changes | State (2 Dec 2026) |
| --- | --- | --- |
| 0.1 to 0.4 | Same results as the old toolkit; configs and rule files; flatness and clipping fixes; hold-out fix | Released (0.4.0 on 2 Dec; Transit Trials pins it) |
| 0.5 | A sky check for single dips | Built; deep scorecard running |
| 0.6 | The "mirror test" for pulsating stars | Released (0.6.0 on 4 Dec) |
| 0.7 | TRICERATOPS: a broken answer counts as not measured | Release candidate 0.7.0-rc1 (4 Dec); deep scorecard 28 of 28 the same |
| 0.8 | Correct TESS exposure times for the 2019-20 northern sky (switches on the diplo #62 table) | Built (diplo #66), waiting for 0.7 to release and the deep scorecard |
| 0.9 | Small dips on restless stars (cleaning or noise estimate) | Planned (new, 3 Dec; was 0.8) |
| 0.10 | Gaia black-hole search: orbit-size error fix, speed check, fresh sealed test | Planned (new, 3 Dec; was 0.9) |
| 0.11 | NASA 2-minute and QLP light curves | Planned |
| 0.12 | Kepler and K2 | Planned |
| Speed patches (new, 4 Dec) | Speed on the scorecard, mirror-test reuse, faster TRICERATOPS (step A) with shared saved archive answers, cheap-tests-first as an opt-in config | Planned in [four batches](#speed-work-new-4-dec-2026); none may move a result |
| Other patches alongside | Clearer outage messages, more published lists in the "already known" check | Planned; none may move a result |
| 1.0 | After review by professional astronomers | Waiting |

## The rules for every release

- **One science change per minor release.** If a number moves, there is only one change that could have moved it.
- **Every science change runs the deep scorecard, with nothing worse** (the Transit Trials "never get worse"
  rule). The scorecard is run in Transit Trials against the new DIPLO version, with the new frozen cutoff file.
- **A patch (x.y.Z) can never move a result.** Wording, install, speed and outage messages only, checked with
  Transit Trials' DIPLO case re-runs (pinned DIPLO against the new one, case by case).
- **Fix what recurs, watch what doesn't.** A weakness seen on one star goes under [On watch](#on-watch) with what
  would bring it onto the plan. It is scheduled when it shows up a second time, or sooner if it clearly costs
  real planets. Nothing is tuned to one star.

Every 0.x version, release candidate or official, releases itself when its checks pass (release bot, since 2 Dec
2026: [docs/RELEASING.md](docs/RELEASING.md)). An official version also needs the deep scorecard with nothing
worse and a passing nightly run on its release candidate. 1.0 is tested on Derek's Mac
([docs/RELEASE_TEST.md](docs/RELEASE_TEST.md)) and merged by Derek. Every release pull request runs Trackway, the
release benchmark ([docs/TRACKWAY.md](docs/TRACKWAY.md)); report only for now.

## Released

### 0.1.0: the same results as the Transit Trials toolkit

The version Transit Trials switched to
([checklist](https://github.com/derek/transit-trials/blob/main/docs/SWITCH_TO_DIPLO.md)): the deep scorecard
matched the old toolkit star for star, and the case re-runs gave the same verdict on 16 of 16 cases.

### 0.2: configs, rule files and neutral reports (no science change)

- **Neutral reports by default.** A report says what was measured and against which frozen cutoff: within the
  cutoff, outside it, or not measured. It gives no verdict.
- **Configs** (`--config`, [docs/CONFIG.md](docs/CONFIG.md)). One file describes a whole run: which steps run,
  which frozen cutoff files they use (by name, never numbers), which rules give a tier and which reports are
  written. Configs are versioned and every result records the config's fingerprint.
- **Rule files.** A config's `rules:` names a rule file that anyone can write. DIPLO ships no rules of its own;
  the Transit Trials tier ladder is Transit Trials' own frozen file, `rules/gauntlet.yaml`. Something not
  measured never counts as a pass, whatever a rule file says.
- 0.2.1 made the vetting tests faster without changing a result.

### 0.3: flatness and clipping (1 Dec 2026)

Each change scored on its own:
- `periodic_gates_v8`: the cleaning no longer deletes the middle of dips deeper than 20 times the scatter (it
  measured WASP-18 b at a third of its depth). Deep scorecard: 28 of 28 lines the same.
- `giant_gates_v2`: giant planets get the v7 flatness rule. Held-back halves: Exoplanet Watch giants passing
  10 -> 12 of 20, settled giant planets kept 13 -> 14 of 28, false positives let through 7 -> 7 of 34. Deep
  scorecard: 28 of 28 lines the same.
- Not traced to a measuring fault, so not changed: an upside-down false alarm on TIC 30270183, and a young-star
  search where flatness rejected 7 of 8 small planted fakes (both now [on watch](#on-watch)).

### 0.4: hold-out "missing" fix (2 Dec 2026)

The hold-out test (refit with part of the data left out) called real signals "missing" when it could not know
where their dips should fall. It now calls a dip missing only when the predicted dip time is known well enough
(`deep_tests_v9`). On the locked half (122 stars) real signals called missing went from 19 to 5, with the same
81 passes and no extra noise passes. Deep scorecard: 28 of 28 lines the same. Released 2 Dec 2026; Transit
Trials pins `diplo[leo]==0.4.0` (Transit Trials PR #355).

Release tooling fixed on the way (#39): release-please needs squash merges, and the nightly needed permission to
post its status.

## Next

### 0.5: a sky check for single dips

A second, independent check of whether a single dip stands out from the star's noise: search a patch of empty
sky next to each star as well, and set the cutoff at least as high as the highest dip found there. Derek chose
to run the sky check (gate S1) only for dips that pass every other check, which keeps it cheap. Design:
`docs/SINGLE_DIP_CONTROL.md` on the 0.5 branch; draft `single_transit_gates_v5`. Built 1 Dec 2026; deep
scorecard running, pull request after it.

### 0.6: pulsating stars, the "mirror test"

Stars that pulse in smooth waves push the detection cutoffs up (four Transit Trials hunts, plus TTS-0096 with
the current flatness rule). A smooth wave looks just as strong when the light curve is turned upside down, and a
real dip does not, so the new gate `G1_mirror` rejects a signal that is about as strong upside down. It is applied
to real and upside-down data alike. Design and results: [docs/MIRROR.md](docs/MIRROR.md); `periodic_gates_v9`,
configs `quick@4` and `full@4`. The first deep scorecard lost one young-star planet (TOI-451 c) to cleaning bumps
beside its dips; on young-star (notch-cleaned) light curves the test now skips the signal's own dips. Graded on
seven earlier searches (no planted planet lost, false alarms down in all three eclipsing-pair searches) and the deep
scorecard is 28 of 28 the same as 0.5 (3 Dec 2026).

What 0.6 does not fix: on a pulsating star the waves can also fail the "flat outside the dips" check and
LEO-Vetter (Tremor, TOI-4505.01). That needs the waves removed first (pre-whitening, parked on branch
`park/pulsation-prewhiten`, [docs/PULSATION.md](docs/PULSATION.md)); it is [on watch](#on-watch).

### 0.7: TRICERATOPS, a broken answer counts as not measured (new, 2 Dec 2026)

TRICERATOPS is the tool that estimates how likely a signal is to be a false alarm rather than a planet. When a fact
it needs about the star is missing (seen when the star's mass was missing), it does not stop: it hands back a
placeholder, the same score on every run with every possible explanation rated equally likely. Before 0.7, DIPLO
reported that placeholder as a real score (a false-alarm chance of 0.857 on Mimic, TOI-2265.01, and a placeholder
on Sidecar, TOI-2670.01). From 0.7, a placeholder answer counts as *not measured*, like any other missing value.
It has happened twice, which is why it got its own release.

- The change: TRICERATOPS is *not measured* when its inputs are incomplete (star mass or radius missing) or its
  answer is degenerate (every run identical, or every scenario equally likely). The same rule for every star; no
  cutoff is tuned.
- Why its own minor release: it can move a result (a candidate whose score was a broken one loses that score),
  so by the rules it is a science change, even though it only enforces an old rule. It is small, so it goes
  before the much larger data release.
- Checks: a test that fails on the Mimic-style answer first, the deep scorecard, and every Transit Trials case's
  FPP compared old against new.
- Built 3 Dec 2026 (`deep_tests_v10`, configs `quick@5`/`full@5`, [docs/TRICERATOPS_GUARD.md](docs/TRICERATOPS_GUARD.md)).
  The tool's own message ("Insufficient information to validate") was the missing piece: DIPLO's log check did
  not know it. Every stored Transit Trials score re-judged: 3 of 60 change, exactly the Mimic and Sidecar
  placeholders; nothing else moves.

### 0.8: correct exposure times for the 2019-20 northern sky (new, 3 Dec 2026)

DIPLO now uses the real exposure times of TESS's full-frame images: 30 minutes for sectors 1-26, 10 minutes for
sectors 27-55 and 200 seconds after. Before, sectors 14-26 (the 2019-20 northern sky) were treated as 10 minutes,
which skewed the transit fit (the star-density and shape tests) and the exposure time given to TRICERATOPS for
northern stars. The change is in a new cutoff file, `deep_tests_v11`, used by `quick@6` and `full@6`; older configs
keep the old times, so older results reproduce exactly. Derek, 3 Dec 2026: its own release, right after 0.7.

**Built (3-4 Dec 2026):** `deep_tests_v11` carries the table (30 min up to sector 26, 10 min up to 55, 200 s after)
and is named by `quick@6` / `full@6` (`quick@5` / `full@5` are 0.7 and keep the old times, so older results reproduce
exactly). Only the transit fit (star-density and shape tests) and the exposure time handed to TRICERATOPS can move,
and only for stars with data in sectors 14-26. No cutoff is changed.

### 0.9: small dips on restless stars (new, 3 Dec 2026; was 0.8)

On stars whose light wanders by itself (spots, pulsations, eclipses) the search misses small dips that would be
easy on a quiet star. Seen three times in Transit Trials: young stars (TTS-0077, TTS-0087: small fakes 0 of 60),
Limbo (TOI-173.01: the cleaning erased half of an 8-hour dip; it was on watch) and the NASA leftovers batches
(fakes sized to be clearly visible, 7-30 times the noise, found 17 of 42 on leftover stars against 19 of 20 on
quiet red dwarfs; Transit Trials `docs/nasa_leftovers_fakes/README.md`). Most misses never reach the peak list,
and the missed stars carry more slow wander on the hours scale of a transit than the found ones. Derek chose on
3 Dec to keep the leftovers batches paused until this is fixed.

- **Measure before choosing.** A benchmark of noise-sized fake planets (Transit Trials `tools/snr_fakes.py`) on
  restless stars that no one has looked at: NASA leftovers pool rows never claimed by a batch, split once into a
  design half and a sealed grading half, plus the quiet red-dwarf control. The 66 stars of leftovers batches 1-4
  and the TTS-0057 blind-test stars are not used to design the change.
- **Then one change, chosen on the design half.** The two candidates: (a) judge a dip against the noise measured
  on its own time scale (hours), not the 15-minute scatter, in the search score; or (b) clean each star with a
  window set by how fast its own light wanders. Only one goes into this release; the other waits.
- **Same rules as every release.** Switched on through a new frozen cutoff file and config version; upside-down
  data cleaned and scored exactly like the real data; deep scorecard with nothing worse; the young-star and
  must-pass lines watched in particular; the grading half's found fraction reported with its 95% range.
- **Success** (to be confirmed by Derek before grading): noise-sized fakes on the grading half found at a rate
  whose 95% range overlaps the red-dwarf control's, with no rise in upside-down survivors. Then the leftovers
  batches resume.

### 0.10: Gaia black-hole search, orbit-size error fix (new, 3 Dec 2026; was 0.9)

Derek, 3 Dec 2026: high priority, after the restless-star fix (0.9 since 3 Dec; was 0.8). Blind test BH-DR4 (Transit Trials, 3 Dec)
showed that the Gaia DR4 black-hole search (Search 4; code today in Transit Trials, `discovery-gaia-dr4/dayone/`,
not in DIPLO) gets a Gaia orbit's size error wrong. DR4 publishes about 98% of orbits with the size
(`semi_major_axis`) and its own error; the search converts them to Thiele-Innes numbers as if their errors were
independent and rebuilds the size error from those. For near-circular orbits it comes out 10 to 25 times too big,
so real short-period candidates fail the precision and mass-floor gates. The error only makes the search miss
things; no published result is wrong because of it. The companion ("wobble") search already uses Gaia's own error
and is not affected.

- The change: use the published size and its error. On its own this would also let some impostors past, so it
  ships with the speed check (Gaia's radial velocities agree with the wobble) replacing the blunt
  parallax-precision cut where speeds exist, as a new pre-registration (v2); the frozen v1 stays as it is.
- Checks: a test that fails on the old error first; the known-answer test (Gaia BH1-BH3 pass, known impostors
  fail); v1 and v2 both scored on a fresh sealed set drawn by a separate thread, which the person tuning never
  sees (Transit Trials docs/BLIND_TESTS.md); new survivors are leads until that test backs the fix.
- It brings the Gaia search into DIPLO, so it is its own minor release. Plan, trade-offs and an untested draft:
  project files `blind-test/BH-DR4-results/IMPROVE.md`, `improve_code/draft_fix_not_run/`.

### 0.11: more light curves

Read NASA's 2-minute light curves and the QLP light curves, not only the TESS-SPOC full-frame ones. Six Transit
Trials cases currently come out "not measured: no data" because of this. It will change more results than any
other item here, so it goes in a release of its own. (Was 0.7 until 2 Dec 2026, 0.8, 0.9 and then 0.10 on 3 Dec 2026.)

### 0.12: Kepler and K2

Search Kepler and K2 data as well as TESS. Exomoon searches wait on this. (Was 0.8 until 2 Dec 2026, 0.9, 0.10 and then 0.11 on 3 Dec 2026.)

## Patches alongside (no result may move)

These go out as x.y.Z patches between the minor releases, each checked with the DIPLO case re-runs.

- **Faster TRICERATOPS, step A:** now part of [speed batch 2](#speed-work-new-4-dec-2026) below.
- **Say "archive down" when an archive is down.** The nightly and the TRICERATOPS step have reported a bare
  `IndexError: list index out of range` when the Gaia archive did not answer. The result was already *not
  measured*; the message should name the outage so nobody chases a bug. Add it to
  [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).
- **Correct exposure times for the 2019-20 northern sky** (found 3 Dec 2026 while rechecking Ember, Transit
  Trials TTS-0164; Derek: "Patch"). DIPLO has treated TESS sectors 14-26 full-frame data as 10-minute exposures;
  they were 30-minute (10-minute began with sector 27). This wrong time goes into the transit fit (star-density and
  shape tests) and into TRICERATOPS. The patch adds the corrected table but keeps the old times for every existing
  cutoff file and config, so no result moves. Switching it on (a deep_tests file with `ffi_exposure_seconds`, and
  new config versions) moves results for northern stars, so it is a science change of its own, with the deep
  scorecard. Derek (3 Dec 2026): its own release, right after 0.7: that is [0.8](#08-correct-exposure-times-for-the-2019-20-northern-sky-new-3-dec-2026).
- **More published lists in the "already known" check** (`known.py`, information only). The check missed the
  DTARPS-S candidate tables (Melton et al. 2024, AJ 167, 202 and 203), which SIMBAD, ADS, VizieR and VSX do not
  index by star, and three Transit Trials cases are in them (Goliath, Carousel, Mask). Ship a copy of those
  tables, with their source, as an extra known list. It never changes a tier, so it is a patch. Transit Trials'
  literature look-up needs the same fix on its side.

## Speed work (new, 4 Dec 2026)

Derek, 4 Dec 2026: science comes first, but DIPLO should keep getting faster, and the aim is a very efficient
pipeline. Six ideas, folded into the plan above. **No speed change may move a result**: each is a patch (x.y.Z)
checked with the DIPLO case re-runs, or, where it touches the scorecard itself, with the deep scorecard showing
every line the same. The science releases (0.8 to 0.12) stay one change each; speed rides beside them as patches,
batched so each batch is one pull request series and one check.

Order, and why:

| Batch | Ships as | What goes in | Why here |
| --- | --- | --- | --- |
| 1. Measure and parallelise | CI work, no release | **Speed on the scorecard** (idea 6): seconds per star and per step recorded beside the science numbers on every deep scorecard, on top of Trackway; a slowdown past a set size is flagged, report only at first (Derek decides when it may block). **More parallel scorecard pieces** (idea 5): the deep scorecard split into more jobs on GitHub Actions (free for public repositories), so the 3-hour wait before each release shrinks | First, because every later speed-up is then measured and every later release waits less |
| 2. TRICERATOPS | First patch after 0.7 (0.7.1) | **Faster TRICERATOPS, step A** (idea 1): the 20 to 25 runs side by side, star setup cached, compiled model kept; about 70 minutes down to about 5. **TRICERATOPS offline fix** (idea 4): its own archive calls go through the saved data, so release checks stop needing the network and Ember's full-star exception ([#70](https://github.com/derek/diplo/pull/70)) can go. **Mirror-test reuse** (idea 2): the upside-down copy of each light curve is built once and reused, taking back the 38% per-star slowdown 0.6 added | The biggest win, and the three touch the same TRICERATOPS and light-curve code, so one batch. Goes out right after 0.7 so 0.8 and later are already fast to check |
| 3. Cache and cheap-first | The patch after 0.8 (0.8.1) | **Shared saved archive answers** (idea 4, rest): star setups and archive answers saved once and shared by hunts, release checks and scorecards. **Cheap tests first** (idea 3): the quick tests run first and a star that fails one never reaches the slow tests. This is an *opt-in* config (`stop_early`), not the default, because a stopped star has no result for the later tests; the default keeps every test so the verdicts table stays complete. It is checked that the final tier for every scorecard star is the same either way | Needs batch 1's numbers to show what is worth caching. Waits for 0.8 so its deep scorecard is not run on two changes at once |
| 4. Later | After batch 3, as the numbers say | The GPU step B stays under [Later](#later-no-number-until-scheduled); scheduled only if batch 2's measured times show TRICERATOPS is still the slowest step | A science change, so its own minor release |

How this sits with the releases:

- 0.8 (exposure times), 0.9 (restless stars), 0.10 (Gaia black holes), 0.11 and 0.12 are unchanged and stay one
  science change each. Their pull requests do not carry speed changes.
- 0.9's benchmark of noise-sized fakes and 0.11's much larger data set are exactly the runs that gain from batches
  1 to 3, which is why those come first.
- Because TRICERATOPS now runs side by side in GitHub Actions (Modal never worked here), the old Modal plan in
  [docs/FAST_TRICERATOPS.md](docs/FAST_TRICERATOPS.md) is replaced by GitHub Actions jobs; the numbers there
  still hold.
- Every patch records its before-and-after seconds per star in Trackway, so each claim of "faster" has a number.

## On watch (seen once; not scheduled)

Each line says what would put it on the plan. "Seen again" means on a different star.

| Weakness | Seen on | What would schedule it |
| --- | --- | --- |
| Pulsations fail the flatness check and LEO-Vetter on a real signal | Tremor, TOI-4505.01 | Seen again, or 0.6 grading shows the mirror test leaves pulsators costing planted planets. Then the parked pre-whitening becomes its own release. |
| Dips that arrive early or late (TTVs) break the tests that stack all dips together | Stutter, TOI-1434.01 | Seen again. Then a per-dip timing step, so stacked tests use each dip's own time. |
| The spin test reads a giant planet's period as the star's spin | HAT-P-18 b | Seen again. Then a new `rot_min_power` cutoff file. |
| Flatness rejects small planted fakes on young stars; one upside-down flatness false alarm | Young-star search; TIC 30270183 | A second sign that traces to a measuring fault (0.3 found none). |

## Later (no number until scheduled)

- **Faster TRICERATOPS, step B** (only if batch 2 leaves it the slowest step). The slow part rewritten in JAX for a GPU, proven to match TRICERATOPS draw for
  draw first; 1 to 3 minutes and a few cents a candidate. A science change in its own minor release, optional
  extra (`diplo[gpu]`). GPU trials stay within the Modal budget; anything beyond a few dollars is asked first.
- **An optional GPU search.** The dip search on a graphics card, often 10 to 100 times faster, for very large
  runs such as a whole TESS sector; it would not speed up the hourly hunts much. Optional extra plus a config
  setting; a science change with its own minor release. Derek's order (1 Dec): after the machine-learning
  second-opinion trial, which is parked, so this waits too.
- **ExoMiner++ as an optional extra** (needs Docker; information only, beside TRICERATOPS). Parked.
- **A fresh blind test on new stars**, following the TTS-0057 design (the 40 TTS-0057 stars are spent). Due since
  0.3; run in Transit Trials, best after 0.6 so it tests the current gates.

## 1.0: after professional review

1.0 waits until DIPLO has been reviewed by professional astronomers, not only until its checks pass. Zenodo is
switched on for derek/diplo just before 1.0.

## Separate from the releases

- **Cloud runs and a report cache** (no science change): stars run on Modal by a separate project (Modal is not
  part of DIPLO), finished reports kept in a cache on `diplodic.us` (a Cloudflare Worker and R2) so the same star,
  version, config and data are never analysed twice ([docs/REPORT_CACHE.md](docs/REPORT_CACHE.md)). Cloudflare
  free tier, Modal credit plus up to $15 a month (Derek, 1 Dec 2026); nothing public without Derek's go-ahead.
- **Trackway and Strata**: the release benchmark and its history page
  ([docs/TRACKWAY.md](docs/TRACKWAY.md)); report only until Derek decides it may block a release.
