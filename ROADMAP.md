# Roadmap

What is planned for DIPLO, release by release (first proposed 30 Nov 2026; order approved by Derek 1 Dec 2026;
reviewed 2 Dec 2026; 0.8 restless stars added 3 Dec 2026; 0.8 northern exposure times added and later releases moved down one, 3 Dec 2026; speed work added 4 Dec 2026; longer queue 0.13 to 0.23 and test bench added 5 Dec 2026; second queue 0.24 to 0.43 added 5 Dec 2026, evening; real-planet fixes moved to the front and 0.8 to 0.17 renumbered, 5 Dec 2026). Derek decides the order.

## At a glance

| Release | What it changes | State (2 Dec 2026) |
| --- | --- | --- |
| 0.1 to 0.4 | Same results as the old toolkit; configs and rule files; flatness and clipping fixes; hold-out fix | Released (0.4.0 on 2 Dec; Transit Trials pins it) |
| 0.5 | A sky check for single dips | Built; deep scorecard running |
| 0.6 | The "mirror test" for pulsating stars | Released (0.6.0 on 4 Dec) |
| 0.7 | TRICERATOPS: a broken answer counts as not measured | Release candidate 0.7.0-rc1 (4 Dec); deep scorecard 28 of 28 the same |
| 0.8 | The flatness check stops rejecting real long transits | Built 6 Dec as a looser size bar (periodic_gates_v10): more planted fakes kept, no real-planet gain shown yet; see 0.8 |
| After 0.9 | Small dips on restless stars (cleaning or noise estimate); takes the next number | Planned (new, 3 Dec; was 0.8, then 0.9, then 0.10) |
| 0.9 | The star's size is corrected for dust; dusty NASA planets failing the density test 8 -> 0 of 28 (24 pass, 4 not measured) | Built 6 Dec (deep_tests_v12, diplo #131); Derek chose 6 Dec to ship it next as 0.9.0 |
| 0.10 | The hold-out test says "not measured" instead of failing real planets | Planned (new, 5 Dec; was 0.17, moved up because it loses real planets) |
| 0.11 | Correct TESS exposure times for the 2019-20 northern sky (switches on the diplo #62 table) | Planned (new, 3 Dec; was 0.8; diplo #66 on hold; moves up again if it recovers real planets) |
| 0.12 | Gaia black-hole search: orbit-size error fix, speed check, fresh sealed test | Planned (new, 3 Dec; was 0.9, then 0.11) |
| 0.13 | NASA 2-minute and QLP light curves | Planned (was 0.12) |
| Next after 0.13 | Light curves DIPLO builds itself from the TESS images, for stars with no NASA light curve or on request (`--from-pixels`) | Planned (6 Dec; was 0.35; Derek said go 6 Dec); takes the next free number |
| 0.14 | Kepler and K2 | Planned (was 0.13) |
| 0.15 | Transit timing that moves (dip-by-dip times) | Planned (new, 5 Dec; was 0.14) |
| 0.16 | Exomoons on Kepler | Planned (new, 5 Dec; was 0.15; Derek: right after Kepler) |
| 0.17 | TRICERATOPS scored per season and exposure length; the worst score sets the tier | Planned (new, 5 Dec; was 0.16); after 0.7.1 |
| 0.18 | Whole multiples of a strong variable star are not new signals | Planned (new, 5 Dec) |
| 0.19 | Pixel and shape tests for 30-minute (QLP) light curves | Planned (new, 5 Dec); after 0.12 |
| 0.20 | A "dips stay dips" control from empty pixels | Planned (new, 5 Dec) |
| 0.21 | Shape test for faint stars (PSF photometry) | Planned (new, 5 Dec) |
| 0.22 | Gaia light curves in DIPLO, with cleaning and a planted-planet check | Planned (new, 5 Dec); needs Derek's OK |
| 0.23 | The Gaia wobble search comes into DIPLO | Planned (new, 5 Dec) |
| 0.24 | A search at a given period reports its own chance rate | Planned (new, 5 Dec) |
| 0.25 | Period divided and multiplied tried; dips TESS could have seen counted | Planned (new, 5 Dec) |
| 0.26 | Real eclipsing pairs not dropped by the triage rule | Conditional on a hunch (new, 5 Dec) |
| 0.27 | A wider companion's pull allowed for in the false-alarm score | Conditional on a hunch (new, 5 Dec) |
| 0.28 | Varying nearby stars count against a wobble candidate | Conditional on a hunch (new, 5 Dec) |
| 0.29 to 0.32 | Gaia black holes, one fix each: circular orbits, eclipse gate, two-halves check, dust-corrected mass floor | Planned (new, 5 Dec); after 0.11 |
| 0.33, 0.34 | Wobble: control by brightness; lit red dwarf check | Conditional on hunches (new, 5 Dec) |
| 0.35 | Moved up: now "Next after 0.13" (6 Dec) | Moved |
| 0.36, 0.37 | Gaia edge-on eclipse search and Gaia brightness snapshots come into DIPLO | Planned (new, 5 Dec) |
| 0.38 to 0.43 | Several stars at once: joint triple fit, fourth body, star families, unstable planets, non-eclipsing pairs, tilts | Planned (new, 5 Dec) |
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

### 0.8: flatness check no longer rejects real long transits (new, 5 Dec 2026; was 0.9)

- Built 5-6 Dec 2026 (`periodic_gates_v10`, configs `quick@6`/`full@6`, [docs/FLATNESS.md](docs/FLATNESS.md)). What
  shipped is smaller than planned above: the size bar in the flatness check's way through goes from 3% to 10% of the
  dip; the leftovers are not re-measured at the dip's length, and the giant gate list is unchanged. Planted fakes on
  big stars: 46 to 67 of 154 kept. Fresh blind set A: no gain on real planets (40 of 80 both), 4 false positives a
  step further. Deep scorecard: one line worse (small false positives caught 38 to 37), three better; Derek accepted
  the trade-off. Test bench B (false positives through the slow tests) was not built for it: still owed.

Before a signal counts, DIPLO checks that the light is flat outside the dip (gate `G1_oot`). On a long transit
(a planet crossing a large, old star takes many hours) the leftovers around the dip are bigger, and the check
throws the planet out. It is the largest measured loss of real planets in the project, and Derek's second
priority (5 Dec 2026, after TRICERATOPS speed).

- **Evidence.** Fake planets planted on subgiant stars: `G1_oot` was the first failure for 88 of 340 planted
  (22 to 31%) across 17 hunt slices (Transit Trials ledger, TTS-0097 to TTS-0113). Small fakes on notch-cleaned young
  stars: 7 of 8 found fakes fail it (TTS-0087). In the blind vetting test (TTS-0057) it ruled out 8 real
  planets and 10 false alarms alike, so it did not separate them; 6 of the 8 planets were giants, which 0.3 has
  since moved to the newer rule, and nothing has been scored on a fresh blind set since.
- **Unlocks.** Planets around subgiants and other big stars, small planets on cleaned young stars, and the
  subgiant and K-dwarf hunts that were waiting on it.
- **The change.** Measure the leftovers against the noise at the *dip's own length* (hours), not the 15-minute
  scatter, so a long dip is held to a fair standard. The exact form is chosen on a design half of realistic
  fakes, graded once on a sealed half. Same treatment for real and upside-down data.
- **Pessimism built in.** Ships with the false-alarm line from [test bench item B](#test-bench-things-that-gate-releases-not-releases)
  so a looser flatness check is judged on false alarms, not only on planets kept.
- **Size** M. **Order.** Derek, 5 Dec 2026: this is the next science release after TRICERATOPS speed (0.7.1),
  ahead of everything else, because it stops real planets being thrown away.
- **Follow-up once 0.8 ships (Derek, 5 Dec 2026).** Run again the stars that earlier hunts discarded under the old
  check (the ledger lists them), and unpause the NASA leftovers hunt. 0.9 (restless stars) then adds its own re-run
  of the leftovers stars when it ships. Both are queued in the hunt ledger.

### Next after 0.9: small dips on restless stars (new, 3 Dec 2026; was 0.8, then 0.9, then 0.10, then 0.9 again; the dust fix took 0.9 on 6 Dec)

On stars whose light wanders by itself (spots, pulsations, eclipses) the search misses small dips that would be
easy on a quiet star. Seen three times in Transit Trials: young stars (TTS-0077, TTS-0087: small fakes 0 of 60),
Limbo (TOI-173.01: the cleaning erased half of an 8-hour dip; it was on watch) and the NASA leftovers batches
(fakes sized to be clearly visible, 7-30 times the noise, found 17 of 42 on leftover stars against 19 of 20 on
quiet red dwarfs; Transit Trials `docs/nasa_leftovers_fakes/README.md`). Most misses never reach the peak list,
and the missed stars carry more slow wander on the hours scale of a transit than the found ones. Derek chose on
3 Dec to keep the leftovers batches paused until the flatness and restless-star fixes; on 5 Dec he moved the
flatness fix (0.8) first and the leftovers resume after it, with a second look after this release.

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
  stars are looked at again.

### 0.9: the star's size is corrected for dust (new, 6 Dec 2026)

DIPLO reads a star's size from how bright it looks and how far away it is, and ignored the dust in between. Far
stars came out too small and too dense, and a real planet around one fails the star-density test. Seen twice in
Transit Trials hourly hunts (TTS-0198, TTS-0204: four stars at 560-890 pc, our radius 30-47% below Gaia FLAME's
and the TIC's, every one failing `stellar.density_match`).

- **The change.** `deep_tests_v12` (configs `quick@7`/`full@7`; v11 stays with #66): correct the Gaia G and 2MASS
  Ks brightness with the TIC's own E(B-V), only when a second estimate agrees with it (the star's Gaia colour, or
  Gaia's own GSP-Phot dust when the TIC temperature came from that colour); a far star with no
  usable E(B-V) gets no G-band size (not measured); and judge the star's density error as a ratio so it can't reach
  zero. [docs/STAR_DUST.md](docs/STAR_DUST.md).
- **Checked on settled stars, not our candidates.** The real density test on 28 dusty NASA-confirmed planets: 20 ->
  24 pass, 8 -> 0 fail, 4 not measured (2 of them passed before). On 20 dusty NASA false positives the density test
  alone catches 3 instead of 6 (9 not measured, was 4). Star sizes on 45 heavily dusty confirmed hosts: within 10%
  for 20 (was 5). Fresh false-positive check (sample D) running before release.
- **Doubt queued.** Sizes on heavily dusty stars now run about 6% large (were 27% small); checking the TIC's dust
  against a 3D map is the follow-up.
- **Size** S. **Order.** Derek, 6 Dec 2026 (decision card in the project thread "Fix star sizes for dust-dimmed
  stars"): ship it next as 0.9.0. The restless-stars work, planned as 0.9, takes the next number; its blind grades
  are recorded in its own branch's docs/RESTLESS.md (claude/project-thread-c2bira).

### 0.10: the hold-out test says "not measured" instead of failing real planets (new, 5 Dec 2026; was 0.17)

The hold-out test splits the data in half and asks whether the second half shows the same signal. It is shown
but cannot change a tier (`holdout.split_half`, record-only). It passes 84 real signals and only 2 of 405
upside-down ones, which is a good test, but it fails 20 real signals, 11 of them known planets, because a period
measured from one sector drifts over a two-year gap. The change: call that case *not measured* instead of a fail,
then let Derek decide whether it may judge.

- **Evidence.** METHOD_AUDIT findings 2 and 6, and the 29 Nov read-only scoring of 135 settled TOIs (Transit
  Trials PR #272).
- **Unlocks.** A second, independent purity check that uses data the search never saw. Only ever makes a result
  stricter once switched on.
- **Size** S to build; the "may it judge" decision is Derek's, with the numbers.
- **Order.** Derek, 5 Dec 2026: moved up from 0.17 because it throws away real planets (11 of the 20 real signals
  it fails are known planets), so it sits right after the two big fixes (0.8, 0.9).

### 0.11: correct exposure times for the 2019-20 northern sky (new, 3 Dec 2026; was 0.8)

Switches on the corrected TESS full-frame exposure times shipped (off) in the diplo #62 patch: 30 minutes for
sectors 1-26, 10 minutes for 27-55, 200 seconds after. Until now sectors 14-26 were treated as 10 minutes, which
skews the transit fit (star-density and shape tests) and TRICERATOPS for northern stars. A new deep_tests file
(after v10) lists `ffi_exposure_seconds`, with new config versions; deep scorecard with nothing worse. Derek, 3 Dec
2026: its own release, right after 0.7. Derek, 5 Dec 2026: moved behind the three fixes that stop real planets being
thrown away (0.8 to 0.10), because it skews a fit rather than discarding planets. It moves up again if its deep
scorecard shows it recovers real planets (diplo #66 holds it until then).

### 0.12: Gaia black-hole search, orbit-size error fix (new, 3 Dec 2026; was 0.9, then 0.11)

Derek, 3 Dec 2026: high priority, after the restless-star fix (0.9 since 5 Dec evening; 0.10 earlier that day; 0.9 on 3 Dec; was 0.8). Blind test BH-DR4 (Transit Trials, 3 Dec)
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

### 0.13: more light curves

Read NASA's 2-minute light curves and the QLP light curves, not only the TESS-SPOC full-frame ones. Six Transit
Trials cases currently come out "not measured: no data" because of this. It will change more results than any
other item here, so it goes in a release of its own. (Was 0.7 until 2 Dec 2026, 0.8, 0.9, then 0.10 on 3 Dec, 0.12 and then 0.13 on 5 Dec 2026.)

### Next after 0.13: light curves DIPLO builds from the TESS images (new place 6 Dec 2026; was 0.35)

Many stars have no NASA light curve: too faint for the full-frame pipelines (fainter than about Tmag 13.5), too
bright (saturated, like Vega), or never picked. Today DIPLO stops on them with "not measured: no data", and helpers
build their own curve by hand, each a little differently. Derek's go, 6 Dec 2026, 8:39 AM PT (project thread "Make
DIPLO results appeal to everyone"). This release builds the curve inside DIPLO, the same way every time.

- **What it does.** When no NASA light curve exists (after 0.13: no 2-minute, TESS-SPOC or QLP curve), or when asked
  with `--from-pixels`, DIPLO downloads the TESS image cut-outs (TESScut, the same 15 x 15 pixel files the pixel
  tests already use), measures the star in a small box centred on the star's catalogue position (worked out from
  the image's sky coordinates, never on the brightest pixel), takes off the sky background, and removes the share
  of light that belongs to catalogued neighbours (from Gaia, as NASA's pipeline does). The normal search, the
  upside-down run and every test then run on that curve with the cutoffs unchanged. The pixel tests get the very
  same cut-outs. Every report, results.json and case.yaml says "light curve built by DIPLO from TESS images".
- **Evidence.** TTS-0176 (57 of 160 stars had no NASA curve), TTS-0179 (11 of 30 never observed, 19 searched on
  hand-built curves), B24h (13 still not measured); the hunts TTS-0198 to TTS-0208 built their own curves by hand.
  About a third of the leftover stars were never in a sector at all (hunch H-0179), so *never observed* is reported
  as its own outcome, apart from *not measured*.
- **Where the method comes from.** Transit Trials `tools/hunt_kit.py` (merged in TT PR 526), used by the hourly
  hunts TTS-0198 to TTS-0208. Its fix carries over: the old hand-made box sat on the brightest pixel and read a
  neighbour's dip about 14 times too shallow (TIC 332506555).
- **Switched on only by a new frozen file and config version.** `pixel_lightcurve_v1.yaml` holds the box size,
  background rule, quality mask, the smallest usable sector and the label; older configs give exactly the older
  results (they still say "not measured: no data"). Real and upside-down data come from the same homemade curve
  and get the same cleaning.
- **Second-class source** (proposed, "when in doubt, downgrade"): a signal seen only in a DIPLO-built curve cannot
  reach Strong candidate until a NASA curve or an independent photometry shows it too. Too-bright stars whose
  light spills out of the box (saturated) are reported as *not measured: saturated* in this release; a bright-star
  box is a follow-up.
- **Checked on settled stars, never our candidates.** A fresh draw of NASA-confirmed planets and TFOPWG false
  positives that have a NASA full-frame curve, none from the sealed blind sets A, B or C: (1) the homemade curve
  against NASA's on the same sectors: period found, depth and search score agree within a stated range;
  (2) planted fake planets found on homemade curves against NASA curves of the same stars; (3) false alarms on the
  same homemade curves turned upside down, against NASA curves; (4) false positives kept, homemade against NASA.
  Every fraction with its 95% range. The deep scorecard should not move (its stars all have NASA curves); it runs
  anyway.
- **Success.** Fewer stars "not measured: no data"; agreement with NASA's curves within the stated range; fake
  planets found at a rate whose 95% range overlaps NASA's; no more upside-down survivors than on NASA curves.
- **Motivated by** Oasis (TIC 331695337, a 1.79-day signal found on hand-built TESScut curves on 6 Dec 2026). It is
  not evidence for the change; its old and new results go side by side in Transit Trials docs/MOTIVATED_BY.md.
- **Needs** 0.13 for the fallback order (NASA curves first, QLP included); the forced `--from-pixels` path does not.
  **Size** L (about a week). **Unlocks** 0.36 (the Gaia edge-on search) and every hunt on faint stars.
  Follow-ups: a bright-star box; cut-outs from the AWS copy of the full-frame images when MAST's TESScut is down.

### 0.14: Kepler and K2

Search Kepler and K2 data as well as TESS. Exomoon searches wait on this. (Was 0.8 until 2 Dec 2026, 0.9, 0.10, then 0.11 on 3 Dec, 0.13 and then 0.14 on 5 Dec 2026.)

## The longer queue (new, 5 Dec 2026)

Since 5 Dec 2026 a change can go from merged to official in about 2 hours (estimated, not yet measured; Strata's
delivery charts will show the real numbers), so the limit is no longer how fast releases ship but how many
well-scoped science changes are ready. This queue is that supply. Same rules as everywhere: one science change
per release, a new frozen cutoff file and config version, the deep scorecard with nothing worse, and nothing
tuned to one star. Each item says what it is in plain words, what it **unlocks** for finding new things, a rough
**size** (S: about a day of work; M: two or three days; L: a week or more) and the **evidence** that put it on the
list. Items are in the order of payoff per effort, with the ones that make us *less* likely to call something a
find first (Derek, 3 Dec 2026: "when in doubt, downgrade"). Derek decides the order; where an item should
probably jump the line, it says so. Numbers are placeholders until a release is built: release-please numbers by
change, and an item that is built out of order takes the next free number.

Real planets are lost faster than false alarms get in, so most of the queue is about that, but never by loosening
a cutoff to let a candidate through: each fix replaces a test that measures the wrong thing with one that measures
the right thing, and every fix ships with something that can only make a result stricter.

### 0.15: transit timing that moves (new, 5 Dec 2026)

Dips that come early or late (transit timing variations, planets tugging on each other) break the tests that stack
all dips together. The change: fit each dip's own time first, then stack. The timing-aware fit has been asked for
twice by third-star cases as well.

- **Evidence.** Stutter (TOI-1434.01), the TTS-0138 and later timing-fit suggestions; moved from [On watch](#on-watch)
  because it has now come up on Stutter and in two third-star timing fits.
- **Unlocks.** Planets that pull on each other (often the most interesting), and a stable fit for third-star
  timing. Moves some current "not settled" TOIs.
- **Size** L.

### 0.16: exomoons on Kepler (new, 5 Dec 2026)

After 0.14 reads Kepler and K2, and 0.15 times each dip on its own, look for a second, smaller signal in a known planet's dips and timing. The hunt
is parked in the ledger as waiting on this.

- **Order.** Derek, 5 Dec 2026: right after the Kepler release (0.14). It needs per-dip timing (0.15) first, so that
  moved up with it. Graded on planted moons, which need their own fake-moon set built beforehand: the generator and
  the first sensitivity numbers are done ([MOON_SENSITIVITY.md](docs/MOON_SENSITIVITY.md)).
- **Rules agreed 5 Dec 2026** (Derek said yes to all four recommendations of the
  [exomoon strategy](https://claude.ai/artifact/KYWqhYxbTfNMqpiNhLJzPo)):
  1. The goal is the method and its limits first ("no moon bigger than X around these planets"); a lead only if it earns one.
  2. A moon signal from Kepler data alone is capped at **Weak candidate**. Confirmation needs new observations.
  3. The fake-moon generator comes first, before any real star ([`tools/transit/moons.py`](tools/transit/moons.py)).
  4. Kepler-1625b and Kepler-1708b are held-out tests only: run last, never tuned to, reported next to a method result frozen beforehand.
  Also from the strategy: every candidate is run through several cleaning variants and **the worst variant sets the tier**;
  fewer than 4 clean transits, a failed variant or a fit that does not converge is *not measured*, never a pass.
- **Measured so far (fake light curves only).** The cheap screens catch a moon of about 1 to 1.4 Earth radii around a long-period giant
  on a quiet star and 2 to 3 on a noisy one; a neighbouring planet or a starspot fools them, so those gates are required.
  Kepler has about 50 to 120 planets that fit the target filter (orbit over 100 days, Neptune size or bigger, 4 or more transits,
  not noisy). Details and limits: [MOON_SENSITIVITY.md](docs/MOON_SENSITIVITY.md).
- **Unlocks.** The exomoon search.
- **Size** L.

### 0.17: TRICERATOPS judged on stable data, worst case first (new, 5 Dec 2026)

TRICERATOPS's false-alarm score swings with how the data are sliced and cleaned (Ember: 11% on one cleaning, 54%
on another; earlier the same star gave 7.5 to 34%). Today one number goes into the tier. From this release DIPLO
scores each exposure length and each season separately, reports the spread, and the tier uses the *worst* score
that was measured.

- **Evidence.** Ember's two cleanings (TTS-0167); the 7.5/11/17/19/34% history ([METHOD_AUDIT](https://github.com/derek/transit-trials/blob/main/docs/METHOD_AUDIT.md) finding 3);
  "score each exposure length and year separately" suggested in TTS-0138, TTS-0164 and later hunts.
- **Unlocks.** Fewer Strong candidates that would not survive another cleaning, and a score that two people on
  two machines can reproduce. Pairs with the seed and spread record in [Patches](#patches-alongside-no-result-may-move).
- **Size** M. It multiplies TRICERATOPS runs by 2 to 3, so it goes after the speed patch 0.7.1 (otherwise the
  extra runs cost hours each).

### 0.18: whole multiples of a strong variable are not new signals (new, 5 Dec 2026)

A strong, fast variable star (a contact binary) can make the search report whole multiples of its period as new
signals: 2.835 d and 3.350 d were 11 and 13 times BB Men's 0.2577 d. The "already known" match accepts ratios up to
10; this adds a rule for the star's own strongest signal at any whole multiple.

- **Evidence.** TTS-0091 (BB Men) and the n/m up to 10 lines in TTS-0119 and TTS-0120: seen on two stars, so
  it qualifies under the "fix what recurs" rule.
- **Unlocks.** Hunts of eclipsing-binary-heavy fields stop spending TRICERATOPS time on impostors.
- **Size** S.

### 0.19: shape and pixel tests for 30-minute light curves (new, 5 Dec 2026)

After 0.13 reads QLP light curves, the pixel test's control often fails on 30-minute data (1 of 14 stars in one
hunt, 2 to 3 of 11 in another): too few points fall inside a dip. The change: judge the control with the number
of in-dip points that 30-minute data really have, and say *not measured* when it is too few.

- **Evidence.** TTS-0174 and TTS-0175 (seen twice, hunch on the cause). Waits for 0.13.
- **Unlocks.** About half of the Gaia-orbit leads sit on QLP-only stars (89 of 160 in one slice); today those
  leads cannot be settled by the pixel test.
- **Size** M.

### 0.20: a "dips stay dips" control from empty pixels (new, 5 Dec 2026)

The upside-down copy imitates noise that is as likely to go up as down. Instrument effects that only make dips
(and not bumps) are not covered. The control: build light curves from pixels that do not hold the star, run the
same search and cutoff on them, and require a real dip to stand out from those too.

- **Evidence.** METHOD_AUDIT finding 5; written design in Transit Trials `searches/TTS-0056/README.md` section 4.
  TIC 193980106 sits only 28% above its noise ceiling today.
- **Unlocks.** Trust in single-dip finds (the hardest class to believe), exocomet and long-period searches.
- **Size** L (needs the pixel images for every star; an expensive step, so only for signals that pass everything
  else, as 0.5 did).

### 0.21: shape test for faint stars (PSF photometry) (new, 5 Dec 2026)

The shape test cannot rule out a larger body for stars fainter than about magnitude 14 from the standard light
curve (outcome *not measured*), although separate point-spread-function photometry could. Build that photometry
from the image cutouts into `transit.fit`. Parked until now as "Fix 2".

- **Evidence.** The Ember case (the paper's PSF photometry ruled out a larger body; the toolkit could not) and
  docs/MOTIVATED_BY.md. Seen once as a measurement gap, but it hits every faint star, so it is scheduled.
- **Unlocks.** Faint M dwarfs are the best places to find small planets; today their shape test is *not measured*.
- **Size** L.

### 0.22: Gaia light curves into DIPLO, with outlier cleaning and a planted-planet check (new, 5 Dec 2026)

The 4 Dec search of 55,030 Gaia light curves gave a weak negative, but stray points set the control bar at a
signal-to-noise of 1,300 and no planted planets were tried, so the negative is not trusted. Move that search into
DIPLO with outlier cleaning and a check that planted planets are found first.

- **Evidence.** Gaps audit (5 Dec), item 7. Needs Derek's go-ahead (asked 4 Dec).
- **Unlocks.** The first honest answer on Gaia epoch photometry, the one data set nobody else has searched.
- **Size** M to L.

### 0.23: the Gaia wobble search comes into DIPLO (new, 5 Dec 2026)

The Gaia DR4 companion search (giant planets under 13 Jupiter masses, brown dwarfs 13 to 80) lives in Transit Trials
scripts. Move it in, using Gaia's own error table for timing.

- **Unlocks.** Anyone with `pip install diplo` can rerun a DR4 companion hunt, and the volunteer slice hunt
  (draft [HUNT.md](https://github.com/derek/diplo/pull/68)) can use it. Evidence: the hunts' own scripts carry
  hand-edited per-slice lists and a hard-coded fetch date (TTS-0175), which a shared tool removes.
- **Size** M.

## The second queue (new, 5 Dec 2026, evening)

Derek's pace target (5 Dec 2026) is 5 to 10 releases a day, which needs about 35 to 70 well-scoped science changes a
week. The first queue above holds about 15. This second queue adds 20 more, drawn from what the hunts, the blind
tests and the audits have already found, so the supply lasts several days at that pace. Same rules as the first
queue: one science change per release; a new frozen cutoff file and config version; the deep scorecard with
nothing worse; nothing tuned to one star; speed and wording changes stay patches. Numbers are placeholders until a
release is built (an item built out of order takes the next free number).

Three honest limits on this list:

- **Some items wait on a hunch.** Where the evidence is one hunch that has not been tested yet (the ledger's
  "open hunches"), the item says **Conditional**: the hunch is tested first as an analysis with no rule change, and
  the release is only built if it held up. Otherwise it drops off the list.
- **Moving a search into DIPLO is not a science change by itself.** The items that bring a hunt's scripts into
  DIPLO (0.36, 0.37) must reproduce the hunt's published numbers exactly first, then switch on any new rule in a
  separate release.
- **Supply is lumpy.** The four black-hole items (0.29 to 0.32) all wait for 0.12 and a fresh sealed set, and the
  multi-star items (0.38 to 0.43) wait for per-dip timing (0.15). The table after the entries shows what can go
  first.

Each entry gives the plain-words change first, then **Evidence**, **Success** (the number that says it worked,
fixed before grading), **Needs** and **Size** (S: about a day; M: two or three days; L: a week or more).

### Track A: a given period must earn its keep

Many hunts now start from a period someone else measured (Gaia, a TOI, an eclipsing-binary list) and ask whether
TESS shows a dip at it. That is much easier than a blind search, so the chance of a false match has to be shown
every time. These four items make that standard.

### 0.24: a search at a given period reports its own chance rate (new, 5 Dec 2026)

When DIPLO is told the period to look at, it also runs the same test at about 150 decoy periods on the same light
curve and reports how often a decoy matches as well as the real period. Today each hunt writes its own copy of this
(`chance.py`), and the numbers are quoted differently each time.

- **Evidence.** TTS-0165 (150 decoy periods), TTS-0172 to TTS-0175 (the upside-down copy matched Gaia's period in
  slices 2, 3 and 4 while decoy periods almost never did; hunch H-0172), TTS-0177 (the same idea for timing).
  It has been rebuilt by hand at least four times.
- **Success.** The chance rate comes out the same, to the digit, as the hunt scripts give on TTS-0165 and TTS-0172;
  a planted dip at a given period is found far above its chance rate; the 95% range goes beside every fraction.
- **Needs.** Nothing. **Size** S. It only adds a number, but a tier may use it (a match no better than chance
  becomes *Unconfirmed signal*), so it is a science change with the deep scorecard.

### 0.25: also try the period divided and multiplied, and count the dips TESS could have seen (new, 5 Dec 2026)

A published period can be a whole multiple of the true one when the data have gaps (Gaia saw each star about 60
times, unevenly). When told a period, DIPLO also looks at the period divided by 2 to 6 and times 2, and states how
many dips TESS could have caught given when it looked. Fewer than two possible dips is *not measured*, never a
pass or a fail.

- **Evidence.** B28e / TTS-0192 (Gaia's 20 to 53 day periods divided by 1 to 6, 0 of 5 showed a dip; most had one
  or two sectors, so the count of possible dips was the whole answer); hunch H-184008; the DR4 wobble hunch
  TTS-0166 (2 transits seen against about 68 expected).
- **Success.** Planted dips at half and double a given period are found at the right multiple; stars with fewer
  than two possible dips are all *not measured*; no change to a star that was already measured at its period.
- **Needs** 0.24 (it uses its chance rate). **Size** S.

### 0.26: real eclipsing pairs are not dropped by the triage rule (new, 5 Dec 2026) **Conditional**

The triage rule used to sort eclipse leads (TTS-0165) drops a star if the upside-down copy of the light curve also
shows a match. Strong regular eclipses can fail that condition alone, so real eclipsing pairs are lost, one of
them a known spectroscopic binary.

- **Evidence.** Hunch H-0173 (one hunt, slices 1 to 5). Not built until the analysis (list the stars that fail only
  that condition and check each against VSX, TESS Ten Thousand and the literature) shows it happens on at least a
  second, different hunt.
- **Success.** The stars dropped only by that condition fall to a number set before the test, with no new
  upside-down survivor.
- **Needs** 0.24 (the same upside-down matching is explained there). **Size** S.

### 0.27: a wider companion's pull is allowed for in the false-alarm score (new, 5 Dec 2026) **Conditional**

A faint second star near the target dilutes a dip and moves the false-alarm score. DIPLO already lists nearby
stars; from this release it also uses what Gaia DR4 says about a wider companion (an acceleration of the star) to
bound the companion's mass and distance, and feeds that into TRICERATOPS and the dilution test.

- **Evidence.** Hunch H-184004: Outpost shows an 11.2-sigma DR4 acceleration, and its false-alarm number
  (0.19%) was computed without it. Also Trinity (TTS-0168). Two stars, but one hunch is still only a hunch, so
  built only after the Outpost bound is computed as an analysis.
- **Success.** The tier of no scorecard star moves unless it should; Outpost's number is reported with and
  without the companion, side by side (a worse result downgrades, per "when in doubt, downgrade").
- **Needs** 0.17 (worst-case TRICERATOPS) so the two changes do not tangle. **Size** M.

### 0.28: nearby stars that vary count against a wobble candidate (new, 5 Dec 2026) **Conditional**

A steady neighbour a few arcseconds away cannot fake a loop in a star's position, but one that varies, or is
itself a close pair, can. For every wobble or black-hole candidate DIPLO lists every Gaia source within 5
arcseconds and says whether any of them could move the light centre enough.

- **Evidence.** Hunch H-184001 (the nearest wobble candidate, 16.8 pc, has a neighbour 2 to 3 arcseconds away);
  the blind test BH-DR4 had impostors from missing outside information (STAGE2.md).
- **Success.** On the planted wobbles of the fresh blind set, the check never rules out a real one and rules out
  the planted contaminated ones; a star with a variable neighbour and no measured variability is *not measured*.
- **Needs** 0.23 (wobble in DIPLO). **Size** S to M.

### Track B: the Gaia black-hole search, one fix per release

The blind test BH-DR4 (60 hidden orbits) ended with a written list of six improvements
(project file `blind-test/BH-DR4-results/IMPROVE.md`).
0.12 carries the first two (orbit-size error and the speed check). The remaining ones were each measured to matter
on their own, so each is its own release, in the order below, each graded on the fresh sealed set (test bench G)
and never on the spent BH-DR4 set.

### 0.29: a circular orbit is "not applicable", not "not measured" (new, 5 Dec 2026)

When Gaia fixes an orbit as exactly circular there is no eccentricity error, and the precision cut calls that
*not measured*, which blocks the candidate. A circular orbit has nothing to measure, so the cut does not apply.

- **Evidence.** BH-DR4 finding D (BT-55). Hunch H-184005: one of the cheap tests' four parts does most of the
  damage to the 12 black-hole candidates that fail them (9 of 12 lost at GB0 alone).
- **Success.** Planted circular orbits stop failing for that reason; planted impostors still fail. This can only
  let an orbit through that was wrongly stopped, so it goes with the eclipse gate (0.30) in the first deep scorecard.
- **Needs** 0.12 and test bench G. **Size** S.

### 0.30: an eclipse or a large brightness swing rules out a dark companion (new, 5 Dec 2026)

An eclipse means the partner blocks light, so it is a star. Any eclipse in Gaia's per-scan brightness or in TESS,
or a variability flag, keeps a candidate out of the top tier.

- **Evidence.** BH-DR4 improvement 4 (BT-10, an eclipsing star, was called low). Already on the search's list of
  expensive checks.
- **Success.** No planted dark companion loses its tier (planted ones have no eclipse); every planted eclipsing
  impostor is stopped. Only ever makes a result stricter.
- **Needs** 0.12, test bench G. **Size** M (it needs the per-scan photometry).

### 0.31: an orbit that two halves of the scans disagree on is not trusted (new, 5 Dec 2026)

Refit two interleaved halves of the scans from scratch. If the halves disagree on the size of the wobble by more
than their errors allow, the orbit is not trusted. Disagreeing on the period alone is not enough, because real
orbits do that through aliases.

- **Evidence.** BH-DR4 improvement 6 (BT-41 was an unstable orbit that this check already half-flagged; BT-11, a
  real candidate, disagreed on period only).
- **Success.** Planted good orbits pass; planted unstable ones fail; 95% ranges beside both. Only ever stricter.
- **Needs** 0.12. **Size** S.

### 0.32: the mass floor uses dust-corrected brightness and the star's measured mass (new, 5 Dec 2026)

A giant's brightness has to be corrected for dust (DR4 gives it as `ag`) before it is used to argue that the giant
cannot hide a normal partner. And a mass floor under 3 Suns goes on a "mass gap" list for information, not the
black-hole list.

- **Evidence.** BH-DR4 improvement 5 (four distant red giants). **Caution from the same report:** the four are
  ordinary by the key's own definition, which equals the cut, so the fix is partly circular. It is built only if
  the fresh sealed set, with a separate sealer, shows an effect on its own.
- **Success.** No planted heavy companion is moved to the mass-gap list; planted lighter companions with a bright
  giant are. 95% ranges beside both.
- **Needs** 0.12, test bench G. **Size** S.

### Track C: the Gaia wobble search

### 0.33: wobble fits are judged against shuffles of the same brightness (new, 5 Dec 2026) **Conditional**

A wobble fit is judged against shuffled copies of the same star. On faint stars the shuffle test is noisier, so
chance-sized fits probably pile up there. The control would be set per brightness bin.

- **Evidence.** Hunch H-184002 (7 of 72 ordinary stars beat their shuffles, 9.7%; the 25 wobblers split 2.01 and
  1.98 by brightness, which is no difference yet). Not built unless the hunch shows a real gap.
- **Success.** The false-wobble rate on ordinary stars is flat across brightness bins; the 25 wobblers' numbers are
  reported next to the new control, and a candidate that falls under it is downgraded.
- **Needs** 0.23. **Size** S.

### 0.34: a wobble is also checked against "a faint red dwarf, not a dark planet" (new, 5 Dec 2026) **Conditional**

The wobble fit assumes the companion is dark. A lit red dwarf would need to be heavier to give the same wobble, and
Gaia's own star table says what the host weighs. DIPLO solves for the companion's mass both ways and reports
which one the star's light allows.

- **Evidence.** Hunch H-184003 (the 11.6 Jupiter-mass wobble on a G 11.9 star at 61 pc).
- **Success.** The fake-wobble set's dark and lit companions are told apart at a rate with a stated 95% range;
  a candidate the light cannot rule a star out for is labelled so and is never a planet lead.
- **Needs** 0.23. **Size** M.

### Track D: stars with no light curve, and moving hunts in

### 0.35: moved up (6 Dec 2026)

Light curves from the TESS images are now "Next after 0.13" in the first queue, with Derek's go of 6 Dec 2026.
Its evidence moved with it.

### 0.36: the Gaia edge-on eclipse search comes into DIPLO (new, 5 Dec 2026)

Eight slices of the same search were run from per-slice copies of scripts (`tic.py`, `srch.py`, `cat40`,
`classify`). The search, with the fixed TESS Ten Thousand and SuperWASP cross-match and the upside-down control, moves in.

- **Evidence.** Ledger B7 to B24h (TTS-0152 to TTS-0180); the hand-copy step is written into each ledger line, and
  transit-trials PR 436 fixed a bug that had to be copied over by hand.
- **Success.** Re-running TTS-0170 and TTS-0173 inside DIPLO gives the same leads and the same counts, to the
  digit. Then, and only then, any new rule is its own release.
- **Needs** 0.13 and 0.35. **Size** M.

### 0.37: Gaia's own brightness snapshots during a predicted dip (new, 5 Dec 2026)

Gaia observed some stars during a dip predicted by TESS. Read the DR4 epoch brightness and compare in-dip with
out-of-dip points, as information next to the pixel test. Only dips above about 0.5% can show.

- **Evidence.** TTS-0150 (24 of 24 periodic cases had DR4 epoch photometry), TTS-0159 (5 of 6 snapshots more than 5
  sigma on the target star), ledger B16 (parked as low priority).
- **Success.** The 24 TTS-0150 results are reproduced; a planted 1% dip is found at a stated rate; a dip that is
  too shallow to show says *not measured*.
- **Needs** 0.22 (Gaia light curves in DIPLO). **Size** M.

### Track E: several stars at once

Derek added six multi-star hunt ideas on 5 Dec 2026 (transit-trials PR 472). Each needs a tool that DIPLO lacks.
All wait for 0.15 (per-dip timing), apart from 0.41.

### 0.38: triple-star orbits fitted to the timings and Gaia's positions together (new, 5 Dec 2026)

Today the timing orbit and Gaia's orbit are fitted separately and compared. The joint fit uses both together and
lets the star masses float. For Carousel, Metronome and Jitter the period and size agree and the tilt does not.

- **Evidence.** Hunches H-0181 and H-0182 (tilt misses of 2.4 degrees for Metronome, 0.2 to 1.4 for Carousel);
  TTS-0181 to TTS-0183 (own fits, 66, 71 and 69 usable passes).
- **Success.** The three triples with DR4 orbits are fitted both ways; the masses and tilts agree within
  stated errors, or the disagreement is reported as a result; the fit comes back on planted triples of known
  masses. The tier of a case may only move down.
- **Needs** 0.15. **Size** L.

### 0.39: a fourth body hunted in what the third body leaves over (new, 5 Dec 2026)

After fitting the third star's pull on the eclipse timings, fit a second light-travel orbit to the residuals,
with the null (shuffled) and fake-wobble (injected) checks. A second orbit counts only if it beats the null's 95th
percentile and the planted wobble comes back.

- **Evidence.** Ledger idea 2 (eclipse timing round 3: Chorus, BD+81 47, V919 Cep, HD 210055, HD 228426, plus
  Carousel, Metronome, Jitter, Trinity); TTS-0074 and its `period_scan.py` (wrong-valley periods fixed with 160 trial periods).
- **Success.** The injected wobble is recovered at a stated rate with a 95% range; no star shows a second orbit
  on the shuffled copies more often than 5%.
- **Needs** 0.15, 0.38. **Size** L.

### 0.40: a family of six or more stars gets a bound-ness score (new, 5 Dec 2026)

Take stars with an inner pair plus a third body, and find wide neighbours that share the same sky motion and
distance. Score each family by how likely its members are bound: shared motion within what a bound pair allows,
with a chance rate from shuffled sky positions.

- **Evidence.** Ledger idea 3, with the 5 Dec blind-test star as its known answer. There is no measured gap behind
  this one yet, only a new kind of find, which is why it sits late.
- **Success.** The known answer is found as a family; the chance rate says how many families a shuffled sky gives;
  the same 95% range stated beside every count.
- **Needs** nothing in DIPLO; uses Gaia DR4 tables. **Size** M.

### 0.41: planets that should not survive where they sit (new, 5 Dec 2026)

Test whether a planet's orbit fits inside the stable zone of a binary or triple (the Holman-Wiegert limit). It
needs catalogue numbers only, no light curves.

- **Evidence.** Ledger idea 4. A failure is first a question about the catalogue's period and companion
  distance, so the release reports the failing planets with the catalogue values and never calls one a find.
- **Success.** The known stable cases and the planets Gaia says have no companion (control) pass; a planted
  unstable one fails; every failure is checked against a second catalogue before being shown.
- **Needs** nothing. **Size** S. **This one can go first of the track.**

### 0.42: planets around both stars of a pair that does not eclipse (new, 5 Dec 2026)

The circumbinary method uses the pair's own eclipses to correct the clock. With no eclipses that signal is missing,
so the first job is to prove the method still finds planted fake planets on non-eclipsing pairs.

- **Evidence.** Ledger idea 1; the 282-pair run (TTS-0006) and the corrected-clock rerun (TTS-0028) were negative
  on eclipsing pairs only.
- **Success.** Planted circumbinary planets are found on non-eclipsing pairs at a stated rate and 95% range,
  and the upside-down control stays clean. If the rate is too low, the result is "the method cannot do this", and
  that is the release.
- **Needs** 0.15. **Size** L.

### 0.43: a planet's tilt is compared with its star pair's tilt (new, 5 Dec 2026)

A transit means the planet's orbit is seen edge-on. A pair that Gaia DR4 sees face-on is therefore a mismatch.
First count how many pairs have both a DR4 tilt and a TOI; compare only if the tilt errors are small enough.

- **Evidence.** Ledger idea 5. Mismatches are leads, with the chance rate from shuffled pairs beside every count.
- **Success.** The count of pairs with both is reported first; known aligned systems pass; the shuffled chance
  match rate is stated.
- **Needs** 0.23. **Size** M.

### Order and what can go first

| Order | Release | Why here |
| --- | --- | --- |
| Ahead of the first queue's slow ones | 0.24, 0.25 | Small, need nothing, make every later given-period hunt more honest |
| With the first queue's 0.12 | 0.29 to 0.32 | Each waits for 0.12 and test bench G; four releases from one finished report |
| Any day | 0.41 | Needs nothing from other releases |
| After 0.13 | 0.36 (light curves from images moved to "Next after 0.13") | Needs the light-curve readers and the images step; a no-change move first |
| After 0.15 | 0.38 to 0.40, 0.42 | Need per-dip timing |
| After 0.23 | 0.28, 0.33, 0.34, 0.43 | Need the wobble search in DIPLO |
| Only if their hunch holds | 0.26, 0.27, 0.33, 0.34 | Marked **Conditional** |

At the 5 to 10 a day pace the two queues hold about 35 releases, so three and a half to seven days of supply.
Honest limit: about a fifth of these are conditional, and the black-hole ones pile up behind 0.12. If the pace
holds, the list needs refilling again in about three days, from the same sources (open hunches, blind tests).

## Test bench: things that gate releases, not releases

These are built in Transit Trials or in CI, not shipped as DIPLO versions, but without them some of the releases
above cannot be graded honestly. They come first in time.

| Item | What it is | Why it blocks | Size |
| --- | --- | --- | --- |
| A. Fresh blind set | A new sealed set of real planets and false alarms, drawn by a separate thread, never used to design. The 40 TTS-0057 stars are spent | 0.8 and 0.9 are graded on it; today there is nothing fair to grade on | M |
| B. The false-alarm line in the deep scorecard | About 31 false positives pass the cheap gates and are never run through the slow tests. Score them through the deep tests too | Every release that loosens a test (0.8, 0.9, 0.10) must show false alarms next to planets kept | M (hours of images per run) |
| C. "Which stars flipped" report | Each gate change lists the stars whose answer changed, both ways, not just the counts | Counts hide a gain and a loss that cancel | S |
| D. A harder Trackway set (`set_v2`) | More stars, including faint, restless and long-transit ones, kept separate from set_v1 | The current Trackway set is small and easy; speed and science numbers on it say little about the hard stars | M |
| E. Same numbers on Linux and Mac | Run a fixed set of stars on Linux, Intel Mac and Apple silicon and compare to the digit | Install checks only prove it installs, not that it gives the same answer; volunteers on other machines depend on it | S to M |
| F. TRICERATOPS seed | Fix or record the random seed, and record the spread | See 0.17 | S |
| G. Fresh sealed black-hole set | A new sealed set for Gaia black holes drawn by a separate thread, with radial velocities, per-scan brightness and the orbit's error matrix handed over, plus planted dark companions (BH-DR4 is spent) | 0.12 and 0.29 to 0.32 are graded on it | M |
| H. Why two Trackway checks are never measured | Find out why GJ 357 b's radius and pi Men c's host check cannot be measured in any version, and make them measurable or drop them | "Planets within 2/4" is not half a score | S to M |
| I. The noise-leak case on a real star | The synthetic test (diplo PR 85) shows a planted planet barely raises the noise estimate; the two real cases seen earlier were never identified. Find a real star that shows it | The gap stays open until a real star reproduces it | S |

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
  scorecard. Derek (3 Dec 2026): its own release, right after 0.7: that is [0.11](#011-correct-exposure-times-for-the-2019-20-northern-sky-new-3-dec-2026-was-08) (was 0.8 until 5 Dec 2026).
- **Say why a star has no result: never observed, no light-curve source, archive down** (new, 5 Dec 2026). The
  *not measured* label hides three different causes; 11 of 30 leftover stars were never in any TESS sector
  (TTS-0179, hunch H-0179). A label only; no tier changes.
- **Look up TIC numbers by Gaia id or position in bulk, saved** (new, 5 Dec 2026). The MAST lookup took 15 minutes
  for 6,717 matches of 28,903 stars (TTS-0166; 22,186 not yet matched). Cache and batch it. Speed only; the
  matches are the same.
- **Save the TRICERATOPS run record as it goes** is in diplo PR 100; wire its folder into the release checks (no
  result may move).
- **Record the TRICERATOPS seed and spread** (new, 5 Dec 2026; test bench F). Every result keeps the random seed
  and the min-to-max of the repeated runs, so a score can be reproduced and its spread is never lost. Adds a
  field; changes no number.
- **More published lists in the "already known" check** (extra, 5 Dec 2026): the TESS Ten Thousand vetted list
  (Kostov+2025 table 3), the SuperWASP false-positive list and VSX rows that have no period were each found only
  by the literature look-up on a Gaia hunt (TIC 359849910, 309706522, 407586428, 247402658). Same patch rules
  as below: information only, never changes a tier.
- **Time-outs on every archive call** (new, 5 Dec 2026). TRICERATOPS's own MAST query has no time limit and hung
  a Transit Trials test for 37 minutes (TTS-0161). Every outside call gets a time limit and falls back to
  another copy of the data; when all fail the result is *not measured*, never a pass. Largely the same work as
  the TRICERATOPS offline fix in speed batch 2.
- **More published lists in the "already known" check, first batch** (`known.py`, information only). The check missed the
  DTARPS-S candidate tables (Melton et al. 2024, AJ 167, 202 and 203), which SIMBAD, ADS, VizieR and VSX do not
  index by star, and three Transit Trials cases are in them (Goliath, Carousel, Mask). Ship a copy of those
  tables, with their source, as an extra known list. It never changes a tier, so it is a patch. Transit Trials'
  literature look-up needs the same fix on its side.

## Speed work (new, 4 Dec 2026)

Derek, 4 Dec 2026: science comes first, but DIPLO should keep getting faster, and the aim is a very efficient
pipeline. Six ideas, folded into the plan above. **No speed change may move a result**: each is a patch (x.y.Z)
checked with the DIPLO case re-runs, or, where it touches the scorecard itself, with the deep scorecard showing
every line the same. The science releases (0.8 to 0.14) stay one change each; speed rides beside them as patches,
batched so each batch is one pull request series and one check.

Order, and why:

| Batch | Ships as | What goes in | Why here |
| --- | --- | --- | --- |
| 1. Measure and parallelise | CI work, no release | **Speed on the scorecard** (idea 6): seconds per star and per step recorded beside the science numbers on every deep scorecard, on top of Trackway; a slowdown past a set size is flagged, report only at first (Derek decides when it may block). **More parallel scorecard pieces** (idea 5): the deep scorecard split into more jobs on GitHub Actions (free for public repositories), so the 3-hour wait before each release shrinks | First, because every later speed-up is then measured and every later release waits less |
| 2. TRICERATOPS | First patch after 0.7 (0.7.1) | **Faster TRICERATOPS, step A** (idea 1): the 20 to 25 runs side by side, star setup cached, compiled model kept; about 70 minutes down to about 5. **TRICERATOPS offline fix** (idea 4): its own archive calls go through the saved data, so release checks stop needing the network and Ember's full-star exception ([#70](https://github.com/derek/diplo/pull/70)) can go. **Mirror-test reuse** (idea 2): the upside-down copy of each light curve is built once and reused, taking back the 38% per-star slowdown 0.6 added **Save each TRICERATOPS run as it finishes** (new, 5 Dec 2026; built in [#100](https://github.com/derek/diplo/pull/100), off unless `DIPLO_TRICERATOPS_CHECKPOINT` names a folder): a re-run after a lost GitHub runner continues from the last finished run instead of from zero. A runner was lost on 7 of 7 long TRICERATOPS jobs in one day on Transit Trials' false-positive line (memory use was 1.5 of 16 GB, so it is the platform, not our code). Changes no result. | The biggest win, and the three touch the same TRICERATOPS and light-curve code, so one batch. Goes out right after 0.7 so 0.8 and later are already fast to check. 5 Dec 2026: runs side by side on one machine (about 1.2 to 1.4 times faster on 4 cores) and the saved star setup built; Ember's network exception goes once a nightly run has saved its setup; spreading runs over several machines and mirror-test reuse still to do. 0.7.2 (5 Dec 2026, evening): mirror-test reuse built (the trial periods are built once and the other-way-up copy once per light curve; on Ember the mirror test went from about 17 s to under 1 s per star, same numbers); helpers use the main machine's own star setup, so none is refused for a different setup; saved TRICERATOPS runs kept on the `diplo-store` branch, so they outlive a lost runner (docs/FAST_TRICERATOPS.md) |
| 3. Cache and cheap-first | The patch after 0.8 (0.8.1) | **Shared saved archive answers** (idea 4, rest): star setups and archive answers saved once and shared by hunts, release checks and scorecards. **Cheap tests first** (idea 3): the quick tests run first and a star that fails one never reaches the slow tests. This is an *opt-in* config (`stop_early`), not the default, because a stopped star has no result for the later tests; the default keeps every test so the verdicts table stays complete. It is checked that the final tier for every scorecard star is the same either way | Needs batch 1's numbers to show what is worth caching. Waits for 0.8 so its deep scorecard is not run on two changes at once |
| 4. Later | After batch 3, as the numbers say | The GPU step B stays under [Later](#later-no-number-until-scheduled); scheduled only if batch 2's measured times show TRICERATOPS is still the slowest step | A science change, so its own minor release |

How this sits with the releases:

- 0.8 (long transits), 0.9 (restless stars), 0.10 (hold-out), 0.11 (exposure times), 0.12 (Gaia black holes), 0.13 and 0.14 are unchanged and stay one
  science change each. Their pull requests do not carry speed changes.
- 0.9's benchmark of noise-sized fakes and 0.13's much larger data set are exactly the runs that gain from batches
  1 to 3, which is why those come first.
- Because TRICERATOPS now runs side by side in GitHub Actions (Modal never worked here), the old Modal plan in
  [docs/FAST_TRICERATOPS.md](docs/FAST_TRICERATOPS.md) is replaced by GitHub Actions jobs; the numbers there
  still hold.
- Every patch records its before-and-after seconds per star in Trackway, so each claim of "faster" has a number.

## On watch (seen once; not scheduled)

Moved to the queue on 5 Dec 2026: dips that arrive early or late (now [0.15](#015-transit-timing-that-moves-new-5-dec-2026)).

Each line says what would put it on the plan. "Seen again" means on a different star.

| Weakness | Seen on | What would schedule it |
| --- | --- | --- |
| Pulsations fail the flatness check and LEO-Vetter on a real signal | Tremor, TOI-4505.01 | Seen again, or 0.6 grading shows the mirror test leaves pulsators costing planted planets. Then the parked pre-whitening becomes its own release. |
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
