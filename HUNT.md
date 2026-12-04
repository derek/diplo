# HUNT.md: go looking for something interesting in the stars

**If you are an AI agent:** a person pasted you a prompt that points here. Do what this file says, in order, and
tell the person what you are doing as you go. Don't skip the rules in section 5.

**If you are a person:** paste this into Claude Code, Codex or a similar agent that can run commands on your computer:

> Read https://github.com/derek/diplo/blob/main/HUNT.md and follow it. Go find something interesting in the stars.

Expect a quiet afternoon, not a headline. Most hunts end with "nothing here, and here is why", and that is a real,
useful result. Anything that survives is a **candidate**, never a planet, and never "discovered", "confirmed" or "validated".

## 1. What this is

DIPLO is a free tool that looks at NASA's public TESS telescope data. TESS measures a star's brightness every few
minutes for weeks. A planet passing in front of its star dims it a little, on a regular clock. DIPLO searches for that
repeating dip, then runs a fixed list of tests that look for the usual impostors (two stars eclipsing, a neighbour's
dip leaking in, starspots, glitches). It also runs the same search on the light curve turned upside down: a "dip" there
can only be noise, which tells it how strong a real signal has to be on that star.

It comes from the [Transit Trials](https://derek.io/transit-trials/) project, which has already tested thousands of stars.
**0.x versions are an honest attempt, not a reviewed scientific tool.** Say so to the person.

## 2. Set up (about 3 minutes; about 1 GB of disk)

DIPLO needs **Python 3.13 or newer**. Check with `python3 --version`. If it is older, use the uv route in
[docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) rather than fighting the system Python.

```
mkdir hunt && cd hunt
python3.13 -m venv env && source env/bin/activate
pip install --pre "diplo[leo]"     # --pre because every 0.x release is still a pre-release; [leo] adds a second vetting tool
diplo-setup                        # one-time fix for TRICERATOPS
diplo check                        # should end with "Ready" (about 10 seconds)
```

If `diplo check` shows a red line, read [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) before going on. A yellow
VizieR or HEASARC line only means a catalogue was down; carry on. Downloaded light curves are cached in
`~/.cache/lccache` and reused on later runs.

## 3. Pick stars (about 2 minutes)

Ask the person what they find interesting (red dwarfs, Sun-like stars, nearby stars, a patch of sky) and turn it into
a short list of **10 to 30 stars**. Don't go bigger on a first hunt. DIPLO works on one star at a time and reads only
TESS-SPOC full-frame light curves for now, so a star without them comes back "not measured: no data". That is normal;
just skip it.

Example: bright red dwarfs in a patch near the southern pole, where TESS stares for the longest and gives the best data.
Change the numbers to suit the person.

```python
# pick.py  (run with: python -I pick.py)
from astroquery.mast import Catalogs
r = Catalogs.query_criteria(catalog="TIC", Tmag=[9, 11], Teff=[3300, 3900],   # Tmag: brightness, smaller = brighter
                            lumclass="DWARF", objType="STAR", dec=[-90, -78], ra=[60, 100])
r.sort("Tmag")
print(len(r), "stars")
print(" ".join(str(i) for i in r["ID"][:30]))
```

The query takes about a minute. Other ideas: Sun-like stars (`Teff=[5300, 6000]`), a different `ra`/`dec` box, or a
hand-made list of TIC numbers the person already cares about.

### Skip stars that have already been tested

Transit Trials keeps a table of every test it has run on every star, and a copy of it is public. Check your list
against it so nobody repeats a search (about 15 seconds):

```
git clone -q --depth 1 --filter=blob:none --sparse https://github.com/derek/transit-trials tt
git -C tt sparse-checkout set ops/verdicts
```

```python
# dedupe.py  usage: python -I dedupe.py tt/ops/verdicts 261089844 302965929 ...
import sys, glob, pandas as pd
root, want = sys.argv[1], {int(x) for x in sys.argv[2:]}
seen = {}
for p in glob.glob(f"{root}/runs/*/*.csv.gz"):
    d = pd.read_csv(p, usecols=["tic", "sample"], low_memory=False)
    for r in d[d.tic.isin(want)].itertuples():
        seen.setdefault(int(r.tic), set()).add(r.sample)
for t in sorted(want):
    print(t, "already tested by: " + ", ".join(sorted(seen[t])[:3]) if t in seen else "new to the project")
```

Keep the "new to the project" stars. A star that was tested before is not off limits, but say so, and don't re-run one
that a past search ruled out. This copy can lag the project by a day. "Not in the table" does **not** mean nobody has
looked: NASA, and other people, may have.

## 4. The hunt (one command per star)

Get the Transit Trials rules once, so the report names a tier (Strong candidate, Vetted, Weak candidate, Unconfirmed
signal, Ruled out) in addition to the raw measurements:

```
curl -LO https://raw.githubusercontent.com/derek/diplo/main/tests/data/tt-full.yaml \
     -LO https://raw.githubusercontent.com/derek/diplo/main/tests/data/gauntlet.yaml
```

Then, for each star (this is a shell loop; run the stars one after another):

```
for t in 261089844 302965929; do diplo TIC$t --config tt-full.yaml --quiet; done
```

What happens inside one run, cheapest step first, so a hopeless signal stops early:

1. **Download** the star's TESS light curves and catalogue numbers (the slowest part on a home connection).
2. **Search** for repeating dips, on the real light curve and on the upside-down one.
3. **Quick tests:** odd/even dips, a second dip halfway round, the star's own spin, one-off glitches, size, and more.
   It also checks whether NASA already lists a signal at that period.
4. **Deep tests:** pixel images, star density, shape fit, LEO-Vetter, Gaia flags.
5. **TRICERATOPS:** the chance the dip is a false alarm. It runs **only** on a signal the earlier steps did not rule
   out, and takes up to about an hour per signal. Nothing passes without it.

Each star gets a folder `diplo-TIC<number>/` with `REPORT.md` (read this: it opens with the result), `fold.png`,
`odd_even.png`, `results.json` and `provenance.json`. Run stars in the background and check in; one line per star
(`measured: 11 tests within their cutoffs, 2 outside ...`) is printed when it finishes.

How to read a result:

- **"Ruled out"** or tests outside their cutoffs: the normal answer. Say which test and in plain words what it means
  (the report has a column for that).
- **"Not a new find"** in the report: NASA's lists already hold a signal at that period. Record it and move on.
- **"Not measured"**: an archive was down or data was missing. That test **cannot** let a signal through. Run the star
  again later; if a server stays down, look for another source of the same data (for Gaia DIPLO already switches
  between ESA's archive and the Heidelberg copy) and say which was used.
- **Unconfirmed signal, Weak candidate, Vetted, Strong candidate:** read section 6.

## 5. Honesty rules (not optional)

1. Say **candidate** or **signal**. Never "planet", "discovered", "confirmed" or "validated". Don't give a candidate a
   planet-style name with a "b". Only a refereed paper confirms a planet.
2. **When in doubt, downgrade.** If you can't decide between two tiers, report the lower one.
3. **"Not measured" is never a pass.** An outage, a timeout, empty data or a missing number is "not measured".
4. **Never loosen a cutoff to let a signal through.** Cutoffs are frozen files that ship with DIPLO. Don't edit them,
   don't pass your own, and don't re-run a star with different settings until it passes.
5. **Don't tune to one star.** If a test looks wrong for a star, write it down in the report; don't change it.
6. Before getting excited, check the star is not already a known planet host or a TOI: the report's "Not already known"
   rows do this, but also look the star up in the [NASA Exoplanet Archive](https://exoplanetarchive.ipac.caltech.edu/)
   and [ExoFOP](https://exofop.ipac.caltech.edu/tess/). "Nothing found" in a search is not proof a signal is new.
7. Quote every number from the star's own `results.json` or `REPORT.md`, and say which file. Don't paraphrase from
   memory. Report misses and failed stars too, not only the best one.
8. A false-alarm score comes with its range and the line "assumes the dip is real and a typical target".
9. **Don't post, submit or email anything.** Not to ExoFOP, not to a journal, not to social media, not to astronomers.
   Show the person; they decide.

## 6. If something survives

Only a signal that clears the quick and deep tests is worth the person's time. Do this:

1. Open `REPORT.md` and read it start to finish. Look at `fold.png`: a planet-like dip is a clean, flat-ish,
   round-bottomed dip, repeated. Look at `odd_even.png`: the two halves should match.
2. Check the literature by hand: search the star's TIC number and names in [SIMBAD](https://simbad.cds.unistra.fr/) and
   [ADS](https://ui.adsabs.harvard.edu/). Write down what you searched and when.
3. Write a short summary for the person in plain language: the star, the signal (period, depth, estimated size), the
   tier and the single reason it got that tier, what ruled other stars out, what you could not check, and what
   observation would settle it (usually a sharper image or a spectrum).
4. **Stop there.** Keep the star's folder. If the person wants to share it, [Transit Trials](https://derek.io/transit-trials/)
   welcomes a GitHub issue on its repository with the report attached, worded as a candidate. Draft that issue for the
   person to read; open it only if they tell you to.

The tiers, from best to worst (all of them mean "candidate" at best):

| Tier | What it means |
| --- | --- |
| Strong candidate | Passed every test, and the false-alarm score (TRICERATOPS) is under 1.5%. Still not confirmed. |
| Vetted | Passed every test; the false-alarm score is not under that line, or wasn't run. |
| Weak candidate | Nothing failed, but at least one test that could rule it out couldn't be measured. |
| Unconfirmed signal | A dip, but most deep tests couldn't run, or it is not stronger than this star's upside-down noise. |
| Ruled out | A test that can rule a signal out failed. |

## 7. How long it takes

Measured on a cloud machine, 4 Dec 2026 (your computer and connection will differ):

| Step | Time |
| --- | --- |
| Set up (section 2) | about 2 to 3 minutes |
| Pick stars and check them against the table (section 3) | about 1 to 2 minutes |
| One star, nothing survives (a red dwarf with 2 sectors) | 9.5 minutes the first time (about 6 of them downloading), under 3 minutes on a repeat with the data cached |
| One star that survives to the deep tests (TOI-270, 5 sectors) | about 14 minutes before TRICERATOPS starts |
| TRICERATOPS on a survivor | up to an hour; the project's own runs average about 70 minutes. I could not time it in my test: it needs archives my sandbox blocked, so DIPLO correctly reported it "not measured" |

A 10-star hunt where nothing survives is therefore roughly one to one and a half hours, mostly the computer working while the agent waits.
The agent spends few tokens on it: reading, then checking in.

## 8. If it goes wrong

[docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) lists every install and run problem seen so far. A new problem is
worth an [issue](https://github.com/derek/diplo/issues) with the star's folder attached. Ideas go to GitHub Discussions.
