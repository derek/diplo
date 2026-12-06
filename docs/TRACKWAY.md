# Trackway: the release benchmark

Trackway runs the same fixed set of stars on every DIPLO release and records two things: **what DIPLO found**
(science) and **how long each step took** (speed). It compares each release with the one before it, in the same
run, on GitHub machines of the same type working at the same time. Paleontologists work out how fast a dinosaur walked from its trackway; this is the
same idea, with each release leaving its own set of tracks on the same ground.

**Strata** is the history: one layer per release, newest on top, with charts and a picker to compare any two
releases. It is on the DIPLO website at https://derek.github.io/diplo/strata/ (built by `.github/workflows/pages.yml`
after every Trackway run). The data lives on the
[`trackway-results`](https://github.com/derek/diplo/tree/trackway-results) branch: one `results/<version>.json` per
release, plus `STRATA.md`, the same table readable on GitHub. Strata also shows the delivery (DORA) numbers: how fast a change
reaches PyPI and how often a release is blocked ([DORA.md](DORA.md)).

If you know Lighthouse CI, it works the same way:

| Lighthouse CI | Trackway |
|---|---|
| A fixed list of URLs | A fixed list of stars, [benchmarks/set_v1.yaml](../benchmarks/set_v1.yaml), frozen |
| Scores (performance, SEO...) | Science numbers: planets found, false alarms let through, planted fakes found |
| Timings (LCP, TBT...) | Seconds per step: download, search, upside-down search, vetting (checking each search signal), quick tests, each deep test, report |
| Network throttling | No network at all: every machine runs on the same saved snapshot of the archive data, with the network off (since Trackway 6, [Saved data](#saved-data-trackway-6)); the lookup steps (download, Gaia, Kepler, NASA lists) are still left out of the speed budgets |
| Several runs, median | The stars are shared between 4 GitHub machines; each machine runs every version on its share, taking turns, so both sides of every star are timed on the same machine; the median change star by star is reported (since Trackway 4) |
| Benchmark index (machine speed) | Each machine times a small fixed task after every star; Strata adjusts seconds to a reference machine to compare runs made on different days (since Trackway 3) |
| Budgets in lighthouserc | The budgets below |
| Comparison with the base branch | Comparison with the previous release |

## What is in the set (version 2, frozen 5 Dec 2026; Trackway 5)

Set v1 scored the maximum on every release from 0.1.0 to 0.7.0, so it could only catch a big regression. Derek
(5 Dec 2026): "a benchmark shouldn't always be at its max". Set v2 ([benchmarks/set_v2.yaml](../benchmarks/set_v2.yaml),
[plan](https://claude.ai/artifact/KN8yGyvBwtJwW7A7XwDXjt)) has 100 runs and is expected to score below the maximum:

| Group | Runs | Tests | What |
|---|---:|---|---|
| A | 4 | all but TRICERATOPS | set v1's confirmed planets |
| B | 4 | all but TRICERATOPS | confirmed planets DIPLO does not keep today (known_answers.csv "known_miss") |
| C | 6 | all but TRICERATOPS | planets around young, spotted stars (Transit Trials hard_known_planets.csv) |
| D | 6 | blind search + quick | long orbits, 20 to 100 days (answer key design half) |
| E | 8 | all but TRICERATOPS | known false positives: set v1's 2 + 6 by kind (answer key design half) |
| F | 40 | search + quick | upside-down quiet stars |
| G | 32 | search + quick | fakes in a ladder of strengths, 6 to 16 times the noise, on set v1's 8 quiet hosts |

Stars come only from lists the project already used, drawn by a fixed seed before anyone ran DIPLO on them; never
from a hold-out half, an active fresh scorecard or the blind test. Nobody picks, drops or designs a fix by looking at
these stars' results. A planned group H (fakes on restless stars) waits until 0.9 ships, because its stars are still
in 0.9's design work.

**Cheaper comparisons.** A released version's science does not change, so once it has a Trackway 5 result, the
next release run reuses that result and the old version repeats only the 8-run `speed_subset`, side by side on the
same machines (same-machine noise about 1%). The stars are shared by 8 machines.

## What was in set version 1 (frozen 1 Dec 2026; Trackway 1 to 4)

- **6 known answers**, each tested at its known period with that release's own `quick` config (search, quick tests and
  deep tests, without TRICERATOPS): 4 confirmed planets that should pass every test, and 2 signals that should
  fail at least one (TIC 278139343, the project's hand-checked false positive, and WASP-18 b, a giant with a
  secondary eclipse).
- **8 quiet stars searched upside down.** A dip in an upside-down light curve can't be a planet, so any signal
  that passes every quick test is a false alarm.
- **8 fake planets** planted in the same 8 stars' real light curves (2 to 6 Earth radii, 1.4 to 23 days). Search and
  quick tests only, because the deep tests look at the TESS images, where a planted dip doesn't exist.

Every star was already used by the Transit Trials deep scorecard or DIPLO's nightly known-answer check, so
Trackway adds no new stars that could be tuned on. **Nobody designs a fix by looking at these stars' results.**
The list is frozen: changing it means adding `set_v2.yaml` with the reason at the top, and Strata then starts a
new line.

TRICERATOPS is left out. It takes 45 to 90 minutes per candidate, and the nightly check already times it on a confirmed planet (TOI-270 c; Ember until 6 Dec 2026)
every night.

## Versions of Trackway

Trackway itself has a version number (`TRACKWAY_VERSION` in `scripts/trackway.py`), like a Lighthouse version:
a newer Lighthouse can score the same page differently, and so can a newer Trackway.

- **Bump it** whenever the same DIPLO could get a different result: the star set, which steps are timed and how,
  how a science number is counted, or how seconds are adjusted. Wording, charts and the web page don't bump it.
  Each bump gets a line in `TRACKWAY_CHANGES` and in the table below.
- **Every result records it** (`trackway` in the result file; files from before versioning are Trackway 1), and
  results are kept per version on the `trackway-results` branch (`results/trackway-N/`; Trackway 1 files are
  straight in `results/`).
- **Strata only puts like with like side by side.** The charts, cards and the compare picker use the newest
  Trackway version; results from older versions are listed apart, under "Older benchmark", with what changed.
  A comparison across versions is flagged *benchmark changed*.
- **After a bump, past releases are measured again** on the new version (Actions, *trackway*, *Run workflow* on
  main, `before` = the releases, *also run this branch* off), so the new history starts complete. Old results
  are kept as they were measured.

| Trackway | Date | What changed |
|---|---|---|
| 1 | 1 Dec 2026 | First version: benchmark set v1, 6 science numbers, seconds per DIPLO step. |
| 2 | 1 Dec 2026 | Vetting (checking each search signal, real and upside-down) is timed as its own step. Before, DIPLO counted it inside "search_null" together with the upside-down search, which hid the 0.2.1 speed-up. |
| 3 | 1 Dec 2026 | Machine-speed index, like Lighthouse's benchmark index. GitHub machines of the same type differed by up to 65% in speed (the search step, identical code in every release, took 331 s on one machine and 549 s on another), more than most speed changes. Each machine now times a small fixed task (about 1.4 s, numpy only, pinned version) before the first star and after every star; the index is the reference time (1.35 s) divided by the median of those times, and every speed number is multiplied by it. |
| 4 | 2 Dec 2026 | The stars are shared between machines instead of the versions: each of 4 machines runs every version on its share of the stars, taking turns star by star. Trackway 3's run showed GitHub hands out two kinds of machine, and the speed index only narrowed their 40% gap to 14%. Now a release comparison needs no adjusting: every star of both versions ran on the same machine, and the table adds the median change star by star. The index stays for Strata, which compares runs from different days. |
| 5 | 5 Dec 2026 | Benchmark set v2, harder on purpose: 100 runs, planets DIPLO misses today, long orbits, 8 false positives, 40 upside-down stars and a 32-fake size ladder. The previous release repeats only a speed subset; its science comes from its saved result. |
| 6 | 6 Dec 2026 | Runs on a saved data snapshot with the network off ([Saved data](#saved-data-trackway-6)): the pixel step no longer includes TESScut downloads, and an archive hiccup can no longer make a test "not measured". A star that asks for data the snapshot lacks is "data missing" and fails the gate loudly. |

## Saved data (Trackway 6)

Derek, 6 Dec 2026: Trackway "should use local data". Until Trackway 5 every machine downloaded from MAST, TESScut and
Gaia while it was being timed, so a slow archive showed up as a slow pixel step, and a look-up that failed that day
showed up as a test "not measured". Neither had anything to do with DIPLO. Now:

- **One snapshot, network off.** A Trackway run downloads a saved snapshot of the archive data (light curves, TESScut
  images, star and Gaia look-ups, NASA's lists) from GitHub, unpacks it into the archive cache (`LCCACHE_ROOT`,
  `LCCACHE_BULK`) and runs every star with the network off, like the offline release checks. Every machine gets the
  whole snapshot, and both versions in a run use the same one, so their seconds are comparable.
- **Missing data fails loudly.** The network is "off" through a stand-in proxy (`scripts/offline_proxy.py`) that
  refuses every request and writes it down. A star that asks for anything is **data missing**, never a quiet
  "not measured": the gate fails with `data missing: ...`, the comment on the release pull request says so, and a
  refresh run on the same branch starts by itself (it fetches live, measures again and saves a new snapshot). Each
  machine's artifact has `offline-requests.jsonl`, the list of what was asked.
- **Where a snapshot comes from.** A run with `data` = `refresh` fetches live and saves the snapshot: each machine
  saves its part (`trackway-data-part-I-of-N`), and when every machine finished, a `trackway-data-ready-set2`
  marker. Before timing anything, a refresh also fetches what any version's deep tests could ask for on the known
  planets (TESScut cutouts and Gaia cones at every size in the shipped cutoff files), so a new version that lets a
  star through to the pixel tests still finds its data. A run on main on the 1st of each month refreshes it (its results are not kept), so a snapshot is never
  older than about a month. A run that finds no complete snapshot younger than 35 days fetches live and saves one.
  Artifacts are kept 90 days; nothing outside GitHub is needed.
- **Old copies are not re-fetched.** The archive cache re-asks NASA's lists after a day and TESS's sector lists
  after 30 days. Unpacking runs `trackway.py freshen`, which dates every file now and moves the saved look-up times
  forward (the newest becomes now), so a snapshot from last week is used as it is, not re-downloaded.
- **Results say which data they used** (`data` in the result file: `live`, or the snapshot's run id and date). The
  previous release reuses its saved science and runs only the speed subset only when its saved result used the same
  snapshot; otherwise it runs in full. A comparison of results from different snapshots is flagged (report only).
- **Not covered:** a program that ignores the proxy settings would still reach the internet; DIPLO's downloads all go
  through `requests`, which follows them. Tested 6 Dec 2026 on the release check's saved data for TIC 278139343:
  0 requests offline, the same measurements; after ageing that data by 40 days, unpacked as is it asked MAST, ExoFOP
  and the NASA archive 12 times, and freshened it asked nothing.

## The numbers

Science (each against the previous release):

| Number | Better when |
|---|---|
| known planets found again at their period (of 4) | higher |
| known planets with every test within its cutoff (of 4) | higher |
| known false positives with a test outside its cutoff (of 2) | higher |
| upside-down signals that pass every quick test | lower |
| planted fakes found (of 8) | higher |
| planted fakes found with every quick test within its cutoff (of 8) | higher |

The table also lists the stars whose results changed at all. A patch release (0.2.1) must not change any.
Since 0.8.1 each changed star carries a plain reason: *a look-up came back empty in one run (archive outage)* (Trackway
fetches from the archives, so a TESS image or Gaia look-up that failed once leaves a test without a value), *different
processors* (each result now records its processor model: on 0.7.2, two upside-down stars' signal lists followed the
GitHub machine's processor, not the DIPLO version) or *numbers moved*. Only the last points at DIPLO itself.

Speed: the median seconds per star (without archive lookups), and the total seconds for each step across all stars,
adjusted to the reference machine with the machine-speed index (since Trackway 3, below). The raw seconds and each
calibration time stay in the result file.

There is no single 0-100 score. A blended number would let a speed-up hide a lost planet, so the science numbers
stay separate.

## Budgets (science and median speed block, steps report)

**Since 5 Dec 2026 (Derek: "Go") the science numbers block a release.** The workflow sets a `trackway` status on the release pull request's commit (pending while it runs, failure if a science number is worse, a star was not measured or a version did not finish), and the release bot waits for it to be `success` before it merges any 0.x release or release candidate (`scripts/release_bot.py`). Since the same day, a median time per star more than 20% slower blocks too (Derek's choice after the noise check: the same code run twice on the same machines differs by about 1%, run 47468974036). A single step over its budget is still only reported. With set v2, a science line of 10 or more stars blocks only when the new number falls outside the 95% range of the previous one: one star moving is reported as "within noise" (Derek approved, 5 Dec 2026). Smaller lines keep the strict rule. To get past a failure, fix the cause and let the run repeat, or Derek merges by hand.

- **Science:** any number worse than the previous release is flagged. For a patch release, any changed star is
  flagged.
- **Speed:** the median time per star more than 20% slower, or any step more than 50% slower in total (steps
  under 30 seconds in total are ignored as noise), is flagged.
- **Not measured:** an archive outage, a crash or a missing value is *not measured*, never a pass. A comparison with
  any star not measured can't approve a release; run it again.

Derek decided on 1 Dec 2026 to start with Trackway as report only: for the first few releases it only reports, so
we learn how much timings normally vary between GitHub machines. After that, a red result will block release
candidates. Until then it does not hold any release: since 2 Dec 2026, official 0.x releases merge by themselves
too ([RELEASING.md](RELEASING.md)), so the table is posted on the release pull request for the record.

## Reading the numbers honestly (5 Dec 2026)

- **95% ranges.** Strata shows a 95% range (Wilson) under the newest numbers: with 4 known planets, 4 of 4 is only
  known to be 51% to 100%. One star changing is inside the range.
- **Known gaps.** "Planets within 2/4" is not half a score: two checks (GJ 357 b's radius, pi Men c's host check)
  could not be measured in any version. Strata names them.
- **Speed noise.** Run the workflow by hand with `noise_check` on: this branch runs twice, taking turns, and the table
  ends with how far two identical runs differ. A speed change smaller than that is noise, and the speed budget should
  sit above it before speed is ever allowed to block.

## When it runs and what it costs

- **Every release pull request:** release-please.yml starts it on the release branch. It compares the
  previous release (built from its git tag) with the release being made, posts the before/after table as a comment
  on the pull request, and saves the result in Strata. It never holds the release.
- **By hand:** Actions, *trackway*, *Run workflow*, on any branch. Leave `before` empty to compare with the newest
  release, or list versions (`0.1.0 0.2.0 0.2.1`) to measure several. A branch that is not a release is saved as
  `version+gSHA`, which Strata leaves out.
- **Cost:** derek/diplo is public, so standard GitHub runners cost nothing. Measured on GitHub (1 Dec 2026): a known
  planet with the deep tests takes 200 to 1,000 seconds (pi Men is the slowest), a search-only star about 2 minutes,
  so one version takes about 1.75 hours on one machine. The stars are shared between 4 machines (each running every
  version on its share), so a release run of 2 versions takes about 1 hour, and measuring 4 versions about 2 hours.
  Partial results are saved after every star (`out/partial/`), so a run stopped by the time limit still leaves its
  numbers.
- **Science releases** (0.3, 0.4, ...) still run the full deep scorecard in Transit Trials as well
  (`deep-scorecard-branch.yml`, about 5.5 hours). Trackway is the quick check for every release, and it doesn't
  replace that.

## Running it yourself

```
# one environment per version
uv venv -p 3.13 old && VIRTUAL_ENV=old uv pip install "diplo[leo]==0.2.0" && old/bin/diplo-setup
uv venv -p 3.13 new && VIRTUAL_ENV=new uv pip install ".[leo]" && new/bin/diplo-setup
pip install pyyaml packaging
python3 scripts/trackway.py run --python 0.2.0=old/bin/python --python new=new/bin/python --out out
# or share the stars between machines: run --shard 0/2 on one and --shard 1/2 on the other, then
# python3 scripts/trackway.py merge a/0.2.0.json b/0.2.0.json --out out/0.2.0.json (same for each version)
python3 scripts/trackway.py compare out/0.2.0.json out/new.json --markdown
python3 scripts/trackway.py strata out/*.json --out STRATA.md
```

`--only 2` runs just the first two stars, as a smoke test. It never counts as a result.
