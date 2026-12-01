# Roadmap

What is planned for DIPLO, release by release (proposed 30 Nov 2026; Derek decides the order from 0.3 on).

Two rules apply to every release after 0.1.0:

- **One science change per release.** If a number moves, there is only one change that could have moved it.
- **Every science change runs the deep scorecard, with nothing worse** (the Transit Trials "never get worse"
  rule). The scorecard is run in Transit Trials against the new DIPLO version.

Release candidates (x.y.z-rcN) release themselves when their checks pass. Every official version is tested on
Derek's Mac ([docs/RELEASE_TEST.md](docs/RELEASE_TEST.md)) and merged by Derek.

## 0.1.0: the same results as the Transit Trials toolkit

The version Transit Trials switches to ([checklist](https://github.com/derek/transit-trials/blob/main/docs/SWITCH_TO_DIPLO.md)).

- Copy the last two Transit Trials fixes (the dip-shape test with its fit-crash fix, and the single-dip cutoff).
- The deep scorecard on DIPLO matches the toolkit's, star for star.
- The case re-runs give the same verdict on 16 of 16 cases.
- Derek's Mac test, then Derek merges the release pull request. Transit Trials then pins `diplo==0.1.0`.

## 0.2: configs, rule files and neutral reports (no science change)

- **Neutral reports by default.** A report says what was measured and against which frozen cutoff: within the
  cutoff, outside it, or not measured. It gives no verdict.
- **Configs** (`--config`, [docs/CONFIG.md](docs/CONFIG.md)). One file describes a whole run: which steps run,
  which frozen cutoff files they use (by name, never numbers), which rules give a tier and which reports are
  written. DIPLO ships `quick` and `full`; configs are versioned and every result records the config's
  fingerprint. `--quick` and `--rules` are gone.
- **Rule files.** A config's `rules:` names a rule file that anyone can write. DIPLO ships no rules
  of its own. The Transit Trials tier ladder (Strong candidate, Vetted, Weak candidate, Unconfirmed signal,
  Ruled out) becomes Transit Trials' own file, `rules/gauntlet.yaml`, frozen there like a cutoff file, so a
  change to it needs no new DIPLO version but still gets the deep scorecard. Rules only read the measurements,
  and something not measured never counts as a pass, whatever a rule file says. No measurement changes, so
  Transit Trials keeps identical results with its own config, which names `rules/gauntlet.yaml`.
- **Pulsating-star fix: parked** (30 Nov 2026, Derek). Built and checked on 96 A/F stars, it did not lower the
  upside-down cutoff (the v7 flatness rule already holds those stars back) and found no more planted planets
  that pass every gate, so 0.2 ships without it. Code on branch `park/pulsation-prewhiten`, results in
  [docs/PULSATION.md](docs/PULSATION.md); revisit after the 0.3 flatness work.

Before 0.3, the false alarms on upside-down light curves are recounted with the 0.2 code, so the next three
fixes are measured against a fresh starting point.

## 0.3: flatness measurement review

How "Flat outside the dips" is measured. Two signs of trouble so far: an upside-down false alarm on
TIC 30270183, and a young-star search where it rejected 7 of 8 small planted fake planets that the search had
found. First in this list because it is the change most likely to be costing real planets.

The same release brings the giant-planet gate set (`giant_gates`) up to the v7 flatness rule, which it still
lacks: in the blind test TTS-0057, 6 of the 8 real planets the flatness check dropped were giant-sized (Transit
Trials PR #225; Derek agreed, 30 Nov 2026). `giant_gates_v1` still has the old `G1_oot`; the v7 rule (Transit
Trials PR #250) is ported as `giant_gates_v2` and scored on the deep scorecard and the giant-gate study (TTS-0054).
The 40 TTS-0057 stars are spent: they are not used to design or check it. After 0.3, a fresh blind test on new
stars, following the TTS-0057 pre-registered design, with a longer TRICERATOPS limit per star (2 stars took over
4 hours there) or a look at why it is that slow.

What 0.3 shipped (1 Dec 2026), each change scored on its own:
- `periodic_gates_v8`: the cleaning no longer deletes the middle of dips deeper than 20 times the scatter (it
  measured WASP-18 b at a third of its depth). Deep scorecard: 28 of 28 lines the same.
- `giant_gates_v2`: giant planets get the v7 flatness rule, unchanged. Held-back halves: Exoplanet Watch giants
  passing 10 -> 12 of 20, settled giant planets kept 13 -> 14 of 28, false positives let through 7 -> 7 of 34.
  Deep scorecard: 28 of 28 lines the same. The season test was checked and kept (as information only it would
  let 5 more false positives through for 1 planet).
- Not in 0.3: the two first signs above (TIC 30270183, the young-star fakes) were not traced to a measuring fault;
  the spin test fails some planets whose stars flicker weakly at the orbital period (HAT-P-18 b), which is a
  cutoff question (`rot_min_power`) for a later release; and DIPLO's own runs still judge every signal with
  `periodic_gates` (only Transit Trials routes giant-sized signals to `giant_gates`).
- Release: 0.3.0-rc1 passed every release check (1 Dec 2026); Derek released 0.3.0 without the Mac test.

## 0.4: hold-out "missing" fix

The hold-out test (refit with part of the data left out) called 20 of 135 real signals "missing"
(Transit Trials PR #272). The fix is already designed.

## 0.5: a second noise test for single dips

A second, independent check of whether a single dip stands out from the star's noise: search a patch of empty sky
next to each star as well, and set the cutoff at least as high as the highest dip found there
([docs/SINGLE_DIP_CONTROL.md](docs/SINGLE_DIP_CONTROL.md); draft `single_transit_gates_v5`). Built 1 Dec 2026, not
yet scored.

## 0.6: pulsating stars

Stars that pulsate (many A and F stars) push the single and periodic cutoffs up, seen in four Transit Trials hunts.
The first fix (pre-whitening, branch `park/pulsation-prewhiten`, [docs/PULSATION.md](docs/PULSATION.md)) did not
lower the cutoffs on 96 A/F stars, so it is being redesigned from a short look at that run's data first (Derek,
1 Dec 2026).

## 0.7: more light curves

Read NASA's 2-minute light curves and the QLP light curves, not only the TESS-SPOC full-frame ones. Six
Transit Trials cases currently come out "not measured: no data" because of this. It will change more results
than any other item here, so it goes in a release of its own.

## 0.8: Kepler and K2

Search Kepler and K2 data as well as TESS. Exomoon searches wait on this.

## Later: an optional GPU search (number given when it is scheduled)

The dip search tries every period, start time and dip length independently, which is the kind of work a graphics
card (GPU) does well; GPU versions of the same box search (such as cuvarbase) are often 10 to 100 times faster.
It would make very large runs practical, such as every star in a TESS full-frame sector. It would not speed up
the hourly hunts much: their time goes mostly to the vetting tests (0.2.1 sped those up), and at full-frame scale
getting the light curves becomes the next limit.

- Optional: an extra (`pip install diplo[gpu]`) plus a config setting that picks it; without a GPU, DIPLO uses
  today's search. Where the GPU comes from (for example Modal) stays outside DIPLO.
- A science change: it must find the same dips at the same strength, so it gets its own minor release, a check
  that it detects the same signals as the CPU search on a known sample, and the deep scorecard.
- Order (Derek, 1 Dec 2026): after 0.3 and not before the machine-learning second-opinion trial; first a match on a
  known sample, then one full-frame sector as a trial. A GPU costs roughly $1 to $3 an hour, so it is for a few big
  runs, not a permanent all-sky search.

## Alongside: a faster TRICERATOPS (step A as speed-only patch releases)

One TRICERATOPS score takes 45 to 90 minutes per candidate on 4 cores (measured 1 Dec 2026: Ember 166 s a run,
20 to 25 runs; three quarters of each run is drawing fake transit curves). The aim is a few minutes, so Transit
Trials can score every candidate that survives the quick checks, not only the last few. Plan and measurements:
[docs/FAST_TRICERATOPS.md](docs/FAST_TRICERATOPS.md).

- Step A, no result change: run the 25 runs side by side on separate machines (Modal, in Transit Trials), cache
  each star's setup, keep the compiled model. About 70 minutes down to about 5 of waiting; same cost.
- Step B, a science change in its own minor release: the slow part rewritten in JAX for a GPU, same one million
  draws and same 20 runs, first proven to match TRICERATOPS draw for draw on the processor, then on a GPU; deep
  scorecard and every case's FPP old vs new. Estimate 1 to 3 minutes and a few cents per candidate. Optional extra
  (`diplo[gpu]`); without a GPU, today's TRICERATOPS.
- Order: after 0.3. GPU trials within the Modal budget; anything beyond a few dollars is asked first.

## Later: ExoMiner++ as an optional extra

ExoMiner++ as an optional DIPLO extra (needs Docker; information only, a peer to TRICERATOPS; code currently in
Transit Trials PR #318; moves over in a later release).

## 1.0: after professional review

1.0 waits until DIPLO has been reviewed by professional astronomers, not only until its checks pass. Zenodo
is switched on for derek/diplo just before 1.0.

## Separate from the releases

- **Cloud runs and a report cache** (no science change): stars run on Modal by a separate project (Modal is
  not part of DIPLO), finished reports kept in a cache on `diplodic.us` (a Cloudflare Worker and R2) so the same star, version,
  config and data are never analysed twice ([docs/REPORT_CACHE.md](docs/REPORT_CACHE.md)). Cloudflare free tier, Modal credit plus up to $15 a month
  (Derek, 1 Dec 2026); nothing public without Derek's go-ahead.
