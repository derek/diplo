# A faster TRICERATOPS (plan, 1 Dec 2026)

**Result first:** one TRICERATOPS score takes over an hour per candidate today, and three quarters of each run is
spent drawing fake transit curves on the processor. That part can be split across machines now without touching
the science, and moved to a graphics card (GPU) later as a science change. The aim is a score in a few minutes, so
it can run on every candidate that survives the quick checks instead of only a few at the end. The quick checks
stay: they catch things TRICERATOPS does not look at.

Update 4 Dec 2026: step A is now speed batch 2 in [ROADMAP.md](../ROADMAP.md#speed-work-new-4-dec-2026), and runs side by side on GitHub Actions instead of Modal (Modal never worked). Built so far (DIPLO 0.7.1, 5 Dec 2026): the runs side by side **on one machine** (one process per core; 4 runs on 4
cores took 301 s instead of 423 s on an Ember-sized light curve, about 1.4 times faster, because a quarter of each
run used only one core) and the **star setup saved** in the cache (setup took 190 s live; replayed in under a
second, and offline). Also built: **runs spread over helper machines** (`tools/transit/fanout.py`, workflow
`triceratops-helpers.yml`). With `DIPLO_TRICERATOPS_FANOUT=github` and `DIPLO_TRICERATOPS_HELPERS=4`, the
TRICERATOPS step starts 4 helper machines on GitHub Actions, hands each a share of the runs (star, sectors, dip depth,
apertures, neighbours left out and the light-curve points: about 14 KB) and does its own share meanwhile. Each helper
sets the star up itself and reports a fingerprint of the star table and the set of field stars it ran on; answers
with a different fingerprint are thrown away, and any run not delivered within 30 minutes is run on the main machine,
so this can cost time but never change a result. Checked on Ember from a fresh machine (live setup): fingerprint
matched and both runs were used. The Ember release check uses it. Without the setting nothing changes: DIPLO stays
plain Python that runs anywhere, and GitHub is only one way to get helpers.

**0.7.2 (5 Dec 2026): helpers use the main machine's setup, and runs outlive a lost machine.** On the first nightly
with helpers, only 2 of 4 helper answers were used: all four finished without error, but two had built a star setup
whose fingerprint differed from the main machine's (helper run 47559146300; at that time Heidelberg's Gaia copy
answered HTTP 400 and every helper used ESA's). Three setups of Ember built one after another on one machine gave the
same fingerprint, so the difference is between machines or archive answers, not random. Either way, it is removed at
the source: with `DIPLO_STORE=github` (tools/transit/ghstore.py) the main machine saves its own setup, after
`calc_depths`, on the repository's `diplo-store` branch and names it by its SHA-256 in what it hands the helpers;
a helper uses that exact file (checked against the name), so its fingerprint is the main machine's by construction.
If the file cannot be saved or read, the helper sets the star up itself as before and the fingerprint check still
applies. The record now says how many answers were refused and why (`refused`, `setups`). The same store keeps each
finished run (the checkpoint of [#100](https://github.com/derek/diplo/pull/100)): a re-run on a new machine, after
GitHub took the old one away, reads the runs already finished and does only the rest. `diplo-store` is an orphan
branch (no code), written through GitHub's contents API with the job's own token (`contents: write`); commits made
that way start no workflows. Off unless `DIPLO_STORE=github` is set: plain Python on any machine is unchanged.

## What TRICERATOPS does, in short

TRICERATOPS asks "how likely is it that this dip is a planet on this star, rather than something else?" For each
explanation (a planet on the target, an eclipsing pair of stars, a planet or eclipsing pair on a nearby or
background star, and so on, about 10 to 14 of them) it draws one million random versions (sizes, tilts, orbits),
draws the dip each version would make, and scores how well each matches the real light curve. DIPLO repeats the
whole calculation 20 times and judges the average, plus 5 more runs with every neighbour star left in when the
pixel test excluded one (`deep_tests_v8`: `n_runs: 20`, `raw_runs: 5`, `parallel: true`).

In Lighthouse terms: one audit, re-run 25 times to average out run-to-run noise, each run a million simulated
page loads.

## Where the time goes (measured 1 Dec 2026)

Ember (TIC 38699429), its own light curve (sectors 67 to 69), 830 points near the dip at 200-second exposures,
DIPLO 0.2.1 settings, TRICERATOPS 1.1.0, a 4-core cloud machine, one run under Python's profiler:

| Step | Time | Notes |
| --- | --- | --- |
| Star setup (nearby stars from Gaia, TIC, pixel positions) | 280 s first time, 15 s when the archives answer quickly | Once per star, not per run. All network. |
| Light from each nearby star | 0.02 s | |
| One run (`calc_probs`) | 166 s | Repeated 20 to 25 times |
| ... of which drawing fake transit curves (pytransit `evaluate_pv`) | 125 s (75%) | Already uses all 4 cores |
| ... of which the rest (random draws, star tables, first-time compiling) | about 40 s (25%) | Compiling is about 5 to 10 s, once per process |

Time per explanation in that run: eclipsing pair on the target or a neighbour 63 s, planet on the target or a
neighbour 41 s, background eclipsing pair 21 s, the other seven 2 to 10 s each.

Earlier records give the same picture: Ember 20 runs on 27 Nov took 2,384 s in all (about 100 s a run, 600-second
exposures); Goliath (TIC 93622019) 20 runs on 28 Nov took 5,120 s (256 s a run; its 2.1-day orbit means far more of
the million versions cross the star and need a dip drawn).

So one full score is about **45 to 90 minutes on 4 cores**, nearly all of it arithmetic, not waiting on archives.
The old guess that the slow part is the TRILEGAL star-population service is out of date: TRICERATOPS 1.1 uses Gaia
for background stars, fetched once per star during setup.

A single explanation timed alone (planet on the target, 830 points, 20 sub-steps per exposure) evaluated about
19,000 transiting versions, 320 million model points, in 1.2 s of model time: about **4 ns per model point on 4
cores**.

## The speed-ups, cheapest first

### Step A: no change to any result (orchestration and caching)

1. **Run the 25 runs side by side on separate machines** (Modal, code in Transit Trials `cloud/modal/`). Each run is
   independent. Wall time per candidate goes from about 70 minutes to about 5 (setup plus one run); the processor
   time and cost stay the same. Locally this gains nothing, because one run already fills every core.
2. **Cache the star setup** per star and DIPLO version (it is pure archive look-ups), so re-scoring a star skips it.
3. **Keep the compiled transit model** between runs (numba cache), saving 5 to 10 s per fresh machine.

The runs are random draws and are not seeded today, so no two runs ever give the same number. Splitting them
across machines changes nothing in the calculation; it is checked with the DIPLO case re-runs (each mean inside the
old run-to-run range) rather than the deep scorecard. Rough cost on Modal, from published prices not yet checked
against a bill: about 5 core-hours per candidate, $0.15 to $0.30.

### Step B: a GPU version (a science change: its own minor release)

Drawing a million fake dips is the kind of work a GPU does well: the same formula for many independent inputs.
The plan:

1. **Rewrite the slow part in JAX** (the transit model, the eclipsing-pair model and the scoring), batched over all
   versions and all 25 runs at once, with the **same one million draws per explanation and the same 20 runs**.
   TRICERATOPS is MIT-licensed, so its formulas can be carried over with credit.
2. **Prove it matches before anything else:** run it on the processor in full (double) precision and feed it the
   *identical* random draws TRICERATOPS used. Every explanation's score must agree to about one part in a million.
   This is a much stronger check than comparing averages, because the randomness is taken out.
3. **Then on a GPU.** Cheap GPUs are fast only in single precision. Single precision is likely fine for the dip
   shapes (dips are 0.01% to 3%; single precision resolves about 0.00001%), with the scores added up in double
   precision, but that is the main science risk and is tested, not assumed: same draws, GPU vs processor.
4. **Release** as an optional extra (`pip install diplo[gpu]`) and a config setting; without a GPU DIPLO keeps
   today's TRICERATOPS. Before release: the deep scorecard against the current TRICERATOPS, and every Transit Trials
   case's FPP and NFPP compared old vs new, each mean inside the old run-to-run range.

**Estimate (not measured):** one run is about 30 billion model points. A mid-range GPU in single precision should
do a model point in roughly 0.02 to 0.1 ns, so 25 runs would take about 15 seconds to 1.5 minutes of GPU time, plus
the other 25% of the work once that is batched too. A full score of **about 1 to 3 minutes per candidate** looks
reachable, with the star setup (15 s when cached archives answer) done on an ordinary machine first. At roughly
$0.60 to $1.10 per GPU-hour (published Modal prices, not checked) that is a few cents per candidate. GPUs with fast
double precision (A100, H100) cost $2 to $4 an hour and would only be used if single precision fails the match.

### Not planned: fewer draws or fewer runs

Fewer draws, fewer runs or fewer sub-steps per exposure would also be faster, but they make the score noisier. They
are science changes and are not part of this plan unless Derek asks.

## What it would change for Transit Trials

Today TRICERATOPS runs last, only on candidates that pass every other test, and it is the slowest step. At a few
minutes and a few cents per candidate it can run on every candidate that survives the quick checks, so more leads
get a false-positive number sooner. That ordering change is Transit Trials' own decision, made in its rules, after
the GPU version is released.

## Order and budget

- After DIPLO 0.3 is released. 0.3's branch is not touched.
- Step A first (no science change). Step B as its own minor release, one science change, deep scorecard.
- GPU test spend: Modal credit plus up to $15 a month (Derek, 1 Dec 2026). The match tests in step B.2 need no GPU;
  the first GPU trial should cost under $1, and anything beyond a few dollars is asked first.
- Modal code stays in Transit Trials `cloud/modal/`, not in DIPLO.

## How these numbers were measured

A script ran one `calc_probs` exactly as `vetters.triceratops` does with `deep_tests_v8` settings (final-fit
period, mid-time and depth from the Ember case, one exposure length with its own noise, `parallel=True`), with each
explanation timed and Python's profiler on. Ember's case record of 27 Nov used 600-second exposures; this run picked
the 200-second ones (more points near the dip with the current light curves), so its FPP is not comparable and is
not reported; only the timing is used here.
