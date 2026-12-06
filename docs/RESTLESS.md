# DIPLO 0.9: small dips on restless stars (design, 5-6 Dec 2026)

**Status:** design written down; nothing measured yet. Everything in this file down to "Results" was written before
any planted-fake or upside-down result on the stars below was looked at (5 Dec 2026, about 8:40 PM Pacific). Results
and the choice are added at the end; nothing above them is changed after that.

## The problem, in plain words

On stars whose light wanders by itself (spots, pulsations, flicker), the search misses small dips that it finds
easily on a quiet star. Seen three times in Transit Trials: young stars (TTS-0077, TTS-0087: small fakes 0 of 60),
Limbo (TOI-173.01: the cleaning erased half of an 8-hour dip) and the NASA leftovers batches (fakes sized to stand 7-30
times above the noise: 17 of 42 found on leftover stars, 19 of 20 on quiet red dwarfs; Transit Trials
`docs/nasa_leftovers_fakes/README.md`). Most misses never reach the list of peaks, and the missed stars carry more slow
wander on the hours-long scale of a transit (1.48 times what white noise gives, against 1.26 for found ones).

Two things in today's search can cause that, and each candidate fix below aims at one:

1. **The cleaning leaves the hours-long wander in.** The running median is about a day long (8 x the reference dip
   length), so it cannot follow changes over a few hours. DIPLO already has a cleaning that can (the "notch" cleaning:
   a local curve fitted to the hours around each point, with a gap left around the point so a dip is not fitted
   away), but it is only switched on when it lowers the **15-minute** scatter by a fifth. On a faint star the
   15-minute scatter is mostly white noise, which no cleaning lowers, so the notch cleaning is almost never chosen
   there even when it would remove most of the wander that hides a dip.
2. **The search score uses the 15-minute scatter.** Every trial box is scored as if the noise were white. On a
   restless star, long boxes then pick up wander everywhere, the score spectrum gets bumpy, and a real dip stands
   out less.

## The candidate fixes (fixed before any result)

Only one goes into 0.9 (ROADMAP: "only one goes into this release; the other waits").

- **B1(r): choose the cleaning on the dip's own time scale.** Same two cleanings as today; the notch cleaning is
  chosen when it leaves less than `r` of the running median's scatter **measured in bins as long as the reference
  dip** (`ref_duration`, the star's typical dip length at a 10-day orbit) instead of in 15-minute bins. `r` = 0.8
  (today's ratio) and `r` = 0.9 are tried. Quiet stars: both cleanings leave about the same scatter at every time
  scale, so they keep the running median and do not change. The choice is made without any signal masked and on the
  flipped light curve for the upside-down run, as today.
- **A1: score each box against the noise at its own length.** For each trial dip length, the red-noise factor (the
  scatter of the cleaned light curve averaged over that length, divided by what white noise would give; never below
  1) is measured once per observing season (once for the whole data in the all-data score), and each box's score is
  divided by its square. Quiet stars: factors near 1, small changes. The mirror test's re-scoring uses the same
  arithmetic, so the two stay equal by construction.

Both are switched on only by a new cutoff file (`periodic_gates_v11`, a `cleaning:` or `search:` entry, through the
environment as `keep_deep_dips` is today) and new configs (`quick@7` / `full@7`); every older file gives exactly its
old results. Real and upside-down data go through the same code.

## The stars (fixed before any result)

- **Restless bench:** NASA leftovers pool rows 1601-2800 (Transit Trials pool in the project folder,
  `hourly-searches/nasa-leftovers/`), claimed for this benchmark on 6 Dec 2026 04:14 and 04:16 UTC (`claims.csv`,
  session `diplo-0.9.0-restless-benchmark`) and screened with the leftovers star rules (`tools/nasa_leftovers.py
  screen`: star radius known, at most 1.5 Suns, strongest NASA signal at most 6 Earth radii). 123 stars. None of
  them has been searched by any hunt; batches 1-4 (rows 1-1600) and the TTS-0057 blind-test stars are not used.
- **Quiet control:** the 39 red dwarfs of Transit Trials `docs/nasa_leftovers_fakes/data/control_tics.txt`.
- **Split:** even TIC = design half, odd TIC = sealed half, for both groups. The sealed half is run once, after the
  choice.

## What is measured (fixed before any result)

`scripts/restless_replay.py`, the same for every variant (today = v10, B1(0.8), B1(0.9), A1):

- **Fakes:** noise-sized fake planets (Transit Trials `tools/snr_fakes.py` rule: dip 7-30 times the 15-minute noise
  of today's cleaned light curve, log-uniform; period 0.5 to 30 days within what the search can try; impact
  parameter 0-0.9; sized from the TIC radius and mass). The fake's numbers are drawn once with a fixed seed and the
  same fake is searched under every variant. 3 fakes per bench star, 2 per control star, per half.
- **Upside-down:** each star, no fake, flipped, searched and every peak above score 8 vetted (as the hunts do).
- **Found** = a peak within 1% of the planted period (or half or twice it) whose score is above the search cutoff
  that the variant's own upside-down run sets for that half: the frozen floor (12.0 per-season, 14.86 all-data), or
  the highest upside-down signal that passes every other gate where that is higher (`pipeline.null_cutoffs`).
  **Kept** = found and passing every other gate except the catalogue gates.
- **False-alarm line:** upside-down signals that pass every gate except the search score (as in 0.8), and the number
  above the frozen floor.
- Each star's wander (6-hour, Transit Trials TTS-0195 `wander.py` definition) and red-noise factor at the dip's
  length are recorded, so results can be shown by how restless the star is.

## How one is chosen (fixed before any result)

On the design half only:

1. Drop a variant whose upside-down false-alarm line (bench + control) is higher than today's by more than the
   95% range allows (Wilson ranges of the two counts out of the same number of peaks must overlap), or that finds
   fewer control fakes than today.
2. Of the rest, take the one that keeps the most bench fakes. A variant must keep at least 5 more than today (about
   the spread seen between repeated runs on these numbers of fakes); otherwise nothing ships and 0.9 is reported as
   "no fix found", with the numbers.
3. On a tie (within 2 fakes), B1 before A1 (it leaves quiet stars untouched by design and also reaches the vetting
   tests), and the higher `r` before the lower (fewer stars change).

Then, once each and with nothing changed after: the sealed half (fakes found and kept, false-alarm line, control,
all with Wilson 95% ranges next to today), Transit Trials fresh blind set A (plan registered first), and the deep
scorecard (nothing worse). **Success**, as the roadmap proposes (Derek confirms before the sealed grade): on the sealed
half, the bench found fraction's 95% range overlaps the quiet control's, with no rise in upside-down signals.

**What blind set A can and cannot see.** Set A judges each TOI's own period (the search score gate is left out), so
a change to the search score alone (A1) cannot move it; B1 also changes the cleaning the vetting tests use, so it can.
The set A plan says which was chosen and what that means for its pass marks.

**Time box.** Design half: the runs finished by 6 Dec 2026 02:00 Pacific are the design result; each worker goes
through its stars in TIC order so every variant gets the same stars.

## Results

### Design half (6 Dec 2026, 05:59 UTC; GitHub Actions run 47608338550 on branch claude/project-thread-c2bira)

All rows finished well inside the time box: 177 bench fakes on 59 stars and 24 control fakes on 12 red dwarfs, none
skipped, none not measured; 71 stars upside down under every variant, none not measured. Raw rows: project folder
`diplo-0.9/restless/out/` (SHA-256 of the sorted per-file hashes `ca1fb9fb...`); counts re-made by
`scripts/restless_select.py out design`. "Found" = above the search cutoff (no upside-down signal passed every other gate
above the frozen floor, so the cutoff is the floor, 12.0 / 14.86, for every variant). "Kept" = found and passing every
gate except the search score and catalogue gates. Wilson 95% ranges in brackets.

| Variant | Bench found (of 177) | Bench kept | Control found (of 24) | Control kept | Upside-down signals (of peaks) | Bench kept: new / lost vs today |
| --- | --- | --- | --- | --- | --- | --- |
| v10 (today) | 98 (48-62%) | 63 (29-43%) | 21 (69-96%) | 16 | 3 of 253 (0.4-3.4%) | |
| B1(0.8) | 104 (51-66%) | 66 (31-45%) | 21 | 16 | 4 of 257 (0.6-3.9%) | 3 / 0 |
| **B1(0.9)** | **108 (54-68%)** | **71 (33-47%)** | 21 | 16 | 4 of 264 (0.6-3.8%) | **8 / 0** |
| A1 | 101 (50-64%) | 64 (29-43%) | 21 | 16 | 4 of 270 (0.6-3.7%) | 2 / 1 |

No upside-down signal of any variant passed every other gate above the frozen floor. The notch cleaning was used on 3
of the matched bench fakes today, 21 with B1(0.8) and 39 with B1(0.9); never on a control star.

**Choice, by the rule above:** step 1 drops nothing (every variant's upside-down range overlaps today's, control
found 21 = 21); step 2: B1(0.9) keeps the most bench fakes, 8 more than today (at least 5 needed), none lost.
**0.9 = B1(0.9): the cleaning is chosen at the dip's own time scale, ratio 0.9.** A1 (score against noise at each box's
length) gained 1 net and waits; its code is taken out of 0.9 (it stays in commit 57a6c59).

What it does not fix: the bench is still well below the quiet control (found 54-68% against 69-96%: the ranges almost
touch but do not overlap on the design half). Among found bench fakes that fail a cheap test, the first failure is
mostly `G1_seasons` (20 under every variant: one observing season shows the dip too weakly) and `G1_single` (7-10);
those are later work, not this release. Search time per fake is unchanged (median 5 s on these machines).

### Sealed half

Started once, 6 Dec 2026 about 06:20 UTC (GitHub Actions, `scripts/restless_run.txt` = `sealed v10 B1_0.9`): today's
code and the chosen variant only, the same script, seed and gates. Its numbers are not looked at until the pass mark
is fixed (Derek, decision asked 6 Dec 2026 about 06:10 UTC).

**Sealed-half result (graded once, 6 Dec 2026 07:15 UTC; run 47616406533; raw rows `diplo-0.9/restless/out-sealed/`,
hash `080c3a3f...`; `REPLAY_VARIANTS='v10 B1_0.9' scripts/restless_select.py out-sealed sealed`): B1(0.9) FAILS.**

| | Bench found (of 192) | Bench kept | Control found (of 56) | Control kept | Upside-down signals (of peaks) | Search cutoff (all-data) |
| --- | --- | --- | --- | --- | --- | --- |
| v10 (today) | 84 (37-51%) | 58 (24-37%) | 45 (68-89%) | 36 | 6 of 380 (0.7-3.4%), none above the floor | 14.86 |
| B1(0.9) | 25 (9-19%) | 13 (4-11%) | 21 (26-51%) | 21 | 11 of 402 (1.5-4.8%), 1 above the floor | 66.7 |

Bench kept: 3 newly kept, 48 no longer kept. One upside-down signal under B1(0.9) passed every other gate with an
all-data score of 66.7, which raises that half's search cutoff and takes most fakes below it; even without that one
star, upside-down signals nearly double (6 -> 11). The notch cleaning was chosen on 5 control fakes' stars (0 today).

## Outcome (6 Dec 2026)

B1(0.9) failed both once-only grades: the sealed half above, and Transit Trials fresh blind set A (restless-star planets
kept 12 -> 9 of 25; `searches/TTS-0195/runs/0.9.0/GRADE.md`). The blind set showed why: the choice is measured with the
star's real dips still in the light curve, so on a star with deep dips the running median "looks" noisier and the
notch cleaning is chosen, which then partly fits the dips away (one planet's signal-to-noise 328 -> 5.8). The design
half's fakes (7-30 times the noise) were never deep enough to show it, and its upside-down run, by chance, held no star
like the sealed half's. **0.9 does not ship as built**; `periodic_gates_v11` is not registered. Derek decides the next
step. Lessons for any retry: plant fakes across the whole depth range, including deep dips; choose the cleaning with
the star's strongest signal set aside; and size the design half's upside-down run so one bad star is likely to show.

## Round 2 (redesign, Derek's choice 6 Dec 2026 6:20 AM Pacific; written before any round-2 result)

**What was wrong.** Looking at the blind set's lost planets and at deep fakes planted on round-1 design stars showed two
faults, not one:

1. **The notch cleaning deletes long, deep dips.** It fits a curve to the points on both sides of each point and leaves
   out points more than 3 times the scatter from the previous fit. Inside a dip longer than its fitting window, every
   nearby point is such an outlier, so a point in the middle of the dip has no kept points on one side, its fit
   returns "no value", and the point is removed from the light curve. On 5 deep fakes (150-300 times the noise, 11-25
   day orbits) on round-1 design stars, the notch cleaning removed every in-dip point on 4 of them. This is in today's
   code too; it only bites on the few stars (young, spotted) that today's rule sends to the notch cleaning.
2. **Round 1's rule sent many more stars to the notch cleaning** (67 of 140 blind stars), so fault 1 hit real planets.

**The fix (fault 1).** A point whose fit has no kept points on one side gets the same fit over a window twice, then
four times, as wide (weights of the last pass kept), instead of being removed. Points at the very ends of a stretch of
data (nothing at all on one side) are still removed, as today. On the same 5 deep fakes the dips are kept at
0.94-1.12 of their planted depth on 4 (the fifth keeps its dip but has only 2 transits in the data, so the quick
depth check could not see it). Switched on by the cutoff file's `cleaning: notch_fill: true`.

**Candidates (round 2):**
- **C0**: today's choice of cleaning (15-minute rule) + the fill fix. Only stars already sent to the notch cleaning change.
- **C1**: round 1's dip-scale choice (ratio 0.9) + the fill fix.

**Stars.** Design: all 123 round-1 bench stars and all 39 control stars (both round-1 halves have now been looked at, so
neither can grade anything). Sealed: new, never-searched NASA leftovers pool rows claimed for round 2 (claims.csv,
session `diplo-0.9.0-round2-sealed`), screened by the same star rules, plus fresh blind set C (built by a separate thread)
for real planets.

**Fakes.** As round 1 (seed 9002 instead of 9001, so they are new fakes), plus one **deep fake per star** at 30-300
times the noise, so a rule that damages strong signals shows up in design.

**Choice (fixed now).** On the design stars:
1. Drop a candidate that loses any deep fake that today's code keeps, net (kept deep fakes must not fall).
2. Drop a candidate whose upside-down signals passing every other gate rise beyond the 95% range, or that puts any
   upside-down signal above the frozen floor that today's code does not, or that finds fewer control fakes.
3. Of the rest, the one that keeps the most noise-sized (7-30) bench fakes, needing at least 5 more than today;
   on a tie (within 2), C0 (fewer stars change). If none qualifies, 0.9 is reported as "no fix found".

Then once each: the round-2 sealed stars, then blind set C (plan registered first), then the deep scorecard.

**Round-2 sealed stars (fixed 6 Dec 2026 14:30 UTC, before any round-2 result):** pool rows 2801-4000 (claimed 14:25 UTC),
screened: 135 stars (`scripts/restless_stars/sealed2_tics.txt`). Quiet control: the 23 north-ecliptic red dwarfs of the
red-dwarf hunts TTS-0118, TTS-0121 and TTS-0130 that are not in the round-1 control (seeded draw, seed 20261206; fewer
than the 40 asked for: `control2_tics.txt`). Same fakes rule, seed 9003, one deep fake per star.
