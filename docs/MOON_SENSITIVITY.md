# How small a moon could DIPLO find? (fake-moon measurements, 5 Dec 2026)

**Result.** On simulated Kepler-like light curves, three cheap screens find an Earth-radius moon (about 1.0 to 1.4 Earth
radii for a 90% catch) around a quiet star's long-period giant planet, and need roughly 2 to 3 Earth radii on a noisy star.
That is a little better than the back-of-envelope guess in the [exomoon strategy](https://claude.ai/artifact/KYWqhYxbTfNMqpiNhLJzPo)
(1.5 to 2.5 on the best stars, 3 or more on a typical one), mainly because the timing screen adds up the shift over
all transits. These are best-case numbers: simulated light curves, a planet whose shape we know exactly, no real starspots, no
real instrument quirks. They are a ceiling on what real Kepler data can give, not a promise. Nothing here is a moon
search result; no real star was looked at.

## What was built

- [`tools/transit/moons.py`](../tools/transit/moons.py), the **fake-moon generator**. It makes the light curve of a planet and one
  moon, with the three signs a moon leaves: the planet's dips come early or late, get longer or shorter, and a small
  second dip of the moon's own appears at a different spot each transit. The moon's size, distance (as a share of
  the planet's Hill radius, the zone where a moon stays bound), tilt and starting phase are set by the caller, and
  every case has its own seed. It also makes three kinds of control with no moon: `none` (planet alone, sets the cutoffs),
  `neighbour` (another planet shifts the dip times) and `spot` (a bright starspot spot inside each dip).
- [`tools/transit/moon_screens.py`](../tools/transit/moon_screens.py), **three cheap screens**: timing scatter, duration scatter, and missing flux
  near the planet's dip (stacked, or one single extra dip). No moon model is fitted: that is the expensive step, kept for stars that pass.
- [`scripts/moon_sensitivity.py`](../scripts/moon_sensitivity.py) runs the seeded grid and writes the tables in
  [`docs/moons/`](moons/). [`scripts/count_moon_targets.py`](../scripts/count_moon_targets.py) does the Kepler count below.

The grid: 3 planets (Neptune-, Saturn-, Jupiter-like, on 100, 200 and 300 day orbits around a Sun-like star), 3 noise
levels (6-hour noise of 30, 80 and 150 ppm, plus slow red noise), moons of 0.5 to 4 Earth radii at 0.1, 0.25 and 0.4 of the Hill radius (distance jittered
by 25% around each), 100 random phases, tilts and impact parameters per cell. About 38,000 light curves per run, 2 minutes on 4 cores.

## How it was graded

1. The answer key (what was planted where) is written first and its fingerprint kept in
   [`answer_key.sha256`](moons/density_0.8/answer_key.sha256); the same seed rebuilds it.
2. Each screen's cutoff is set only from planet-only fakes (half of 2,000 per planet and noise level), so that "any
   screen fires" is wrong about 1% of the time. The other half checks it: it came out at **1.5%** overall (133 of 9,000), worst 2.5%.
   That is a little loose; the heavy tail is the timing screen on faint stars.
3. Only then are the moon fakes graded. A star with fewer than 4 usable transits is *not measured*, which counts as a miss.
4. A moon heavier than a tenth of its planet is not a moon, so those cases are left out. That is why the Neptune-like planet
   is only graded up to 1 Earth radius at normal rock-and-ice density (mass = 0.8 x radius cubed in Earth units).
   A puffier moon (0.2 x) is run too, since the claimed Kepler moons would be that light.

## Smallest moon caught (Earth radii, 90% of fakes caught; 50% in brackets)

Distance 0.25 of the Hill radius, normal density. Jupiter- and Saturn-like columns only; the Neptune host is in the CSVs.

| Star noise (6 h) | Jupiter-like host, 300 d | Saturn-like host, 200 d |
| --- | --- | --- |
| Quiet, 30 ppm | 1.3 (0.8) | 1.0 (0.8) |
| Typical, 80 ppm | 1.8 (1.2) | 1.5 (1.0) |
| Noisy, 150 ppm | 2.5 (1.4) | more than 2 (1.3) |

Moons closer in (0.1 Hill radius) are harder: 0.1 to 0.4 Earth radii bigger at the 90% line. Moons farther out are slightly easier. With the puffy density the
numbers move by a few tenths either way: lighter moons pull the planet less, so timing helps less, but they can be bigger.
Full tables: [`thresholds.csv`](moons/density_0.8/thresholds.csv), [`recovery.csv`](moons/density_0.8/recovery.csv) (with counts for each screen),
[puffy version](moons/density_0.2/). Each cell has 100 fakes, so a recovery rate has a 95% range of up to about 10 points either side.
A 0.5 Earth-radius moon is essentially never found (under 10% in every cell).

Which screen does the work: timing catches the most cases (it counts toward 85% of all catches), the single-extra-dip look
is next (61%), the stacked shoulder 40%, duration 31% (these overlap). Big moons light up several at once.

## What the controls say (the part to worry about)

| Control | Screens that fire | What it means |
| --- | --- | --- |
| Neighbour planet moves the dips, no moon | Timing fires on 80 to 100% of cases in 7 of the 9 host and noise settings (all but the faint Neptune-like ones); the extra-dip looks stay quiet | Timing alone cannot tell a neighbour from a moon. The neighbour gate in the strategy is required, not optional. |
| Starspot bump inside each dip, no moon | On quiet Saturn- and Jupiter-like hosts 96 to 99% (timing and stacked); typical stars 29 to 67%; noisy stars about 11% | A spot makes a moon-like signal wherever the star is quiet enough for it to show. Spot crossings need their own gate. |

So the screens are **find-candidates-to-look-at** tools. Nothing here can name a moon; the gates in the strategy
(timing against neighbours, timing and duration agreeing, stability, every cleaning variant, spot test) still have to be
built and must fail on purpose once each.

## A mistake caught on the way

The first grid put each moon at one fixed distance. For the Jupiter-like host at 0.25 Hill radii the moon's orbit takes 21.4 days
and the planet's 300, almost exactly 14 to 1. Every transit then catches the moon at the same phase, the planet is shifted by the
same 15 minutes each time, and a straight-line period fit swallows it. The timing screen scored zero for all 2-Earth-radius moons
in that cell while a smaller moon scored 85%. Now every moon distance is jittered by 25%, and a test
(`test_commensurate_moon_period_gives_a_constant_shift_not_a_timing_signal`) keeps the alias visible. It is real physics (a moon
that keeps step with the transits is invisible to timing), so on a real star a missed moon can also mean "bad luck with the period".

## What the numbers leave out

- The planet's dip shape, depth and ephemeris are known exactly. Real catalogue values are off by a few percent.
- Noise is white plus one kind of slow red noise. Real Kepler stars have spots, flares, pointing jumps and a changing noise level. The red-noise level is a guess, so the quiet/typical/noisy rows are the least certain part.
- One moon, circular orbits, no moon-moon or planet-moon overlap handling, moon fixed during a transit. A bigger moon orbit would smear.
- Per-dip timing here is a simple template fit. DIPLO 0.14 is meant to do this properly (with slow-noise errors) and may change these numbers.
- Only the screens ran, not the expensive moon fit, so this is the *screening* limit.
- Real Kepler: 4 years of data gives 4 to 13 transits for these periods; planets with 3 or fewer are *not measured*.

## Which Kepler planets are worth screening (count of 5 Dec 2026)

From the NASA Exoplanet Archive (cumulative KOI table, DR25 star table;
[kepler_target_count.csv](moons/kepler_target_count.csv), source and fetch time in
[`kepler_target_count.source.txt`](moons/kepler_target_count.source.txt)): confirmed planets and candidates, no false positives.

| Cut | Planets |
| --- | --- |
| Orbit of 100 days or more, 3.5 Earth radii or bigger, at least 4 transits listed by the archive | **116** |
| ...and star noise 100 ppm or lower (6 h) | **47** (27 confirmed, 30 with no other candidate in the system) |
| ...and star noise 60 ppm or lower | 23 |
| Orbit of 50 days or more, otherwise the same, noise 100 ppm or lower | 83 |
| 6 Earth radii or bigger, 100 days or more, noise 100 ppm or lower | 31 |

Another 63 planets in the first row have no transit count in the archive: they are *not measured* and are left out of the counts, never
treated as passing. "Quiet" here is the archive's 6-hour noise only; starspot activity is not in that table. The strategy guessed "tens to low hundreds"; the
answer is **about 50 to 120**, depending on how strict the noise cut is. The 47-planet list is saved as
[`kepler_targets_p100_r3.5_n100.csv`](moons/kepler_targets_p100_r3.5_n100.csv) (a count, not a target list: nothing about these
stars has been looked at). The archive was the only source for this table (no mirror carries the KOI table); it answered.

## Compute and design notes

- The cheap screens cost about 10 ms per planet; the whole 38,000-curve grid takes 2 minutes on 4 cores, so the sensitivity map can
  rerun on every change, and a "moon recovery" scorecard column (the strategy's last item) is affordable.
- The expensive step, a real planet-plus-moon fit, is the one that costs hours per star in the literature. This generator
  is what lets us grade a fast approximate fit against it before spending on that.
- The generator is deliberately not tied to Kepler files, so the Kepler release (0.13) can take its real light curves
  and plant the same moons into them (`moons.simulate` gives the same `t`, `f`, `e`, `q` dictionary).
