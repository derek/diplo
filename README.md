<picture>
  <source media="(prefers-reduced-motion: reduce) and (prefers-color-scheme: dark)" srcset="assets/header-dark.png">
  <source media="(prefers-reduced-motion: reduce)" srcset="assets/header-light.png">
  <source media="(prefers-color-scheme: dark)" srcset="assets/header-dark-animated.svg">
  <img src="assets/header-light-animated.svg" alt="A Diplodocus silhouette walking across a glowing star while the star's measured brightness is drawn below it, dipping as it passes." width="100%">
</picture>

# DIPLO

**DIPLO** (**D**ip **I**nvestigation **P**ipeline for **L**ight-curve **O**bservations) checks
whether a dip in a star's brightness looks like a planet passing in front of it. You give it a star from
[NASA's TESS mission](https://science.nasa.gov/mission/tess/) (a TIC number), and optionally a period, and it runs a fixed list of vetting tests on
public data and writes a plain-language report.

It is the vetting toolkit of [Transit Trials](https://derek.io/transit-trials/), packaged so that anyone can
run it on their own computer. **0.x versions are an honest attempt at being accurate, not a reviewed scientific tool: don't cite them as one.** Release candidates (0.1.0rcN) are test releases; 0.1.0 is the version Transit Trials itself switches to, once DIPLO gives identical results. 1.0 waits for professional review.

## Install

```
python3.13 -m venv diplo-env && source diplo-env/bin/activate   # needs Python 3.13 or newer
pip install --pre "diplo[leo]"  # about 1 GB of scientific packages; [leo] adds LEO-Vetter (without it, that test is not measured)
diplo-setup                     # one-time fix for TRICERATOPS's pytransit on numpy 2
diplo --check                   # is this computer ready? (about 30 seconds; runs no tests)
```

Python 3.13 is needed because TRICERATOPS 1.1 (the version that no longer contacts the TRILEGAL server, whose
security certificate fails) only works with numpy 2 from Python 3.13 on. On older Pythons pip stops with
"requires a different Python". A progress bar shows each step and a rough time left; `--quiet` turns it off.

If your Mac or PC has no Python 3.13, or pip is set up for a work package server, the
[troubleshooting guide](docs/TROUBLESHOOTING.md) has a two-line route with uv.

Downloads are kept in `~/.cache/diplo` and `~/.cache/lccache` (set `LCCACHE_ROOT` and `LCCACHE_BULK` to move them).
First runs, with their expected answers: [docs/GUIDE.md](docs/GUIDE.md). Full install notes: [docs/STANDALONE.md](docs/STANDALONE.md). Something not working? [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md). What changed: [CHANGELOG.md](CHANGELOG.md).

## What you will get

```
diplo TIC259377017                  # TOI-270, a known planet system: finds P = 5.66 d, rates it Vetted
diplo TIC229738635                  # a Sun-like star with no known planet: nothing passes
diplo TIC259377017 --period 5.66051 # test a signal that is already known
```

A folder per star with:

- an **automatic tier**: Strong candidate, Vetted, Weak candidate, Unconfirmed signal or Ruled out, with one
  line saying why;
- the **signal**: period, dip depth and length, estimated size in Earth radii;
- a **test table**: each vetting test marked pass, caveat, fail or not measured, with its reason;
- a **false-positive score** from [TRICERATOPS](https://github.com/stevengiacalone/triceratops) (mean and range
  of repeated runs);
- **plots**: the folded dip, odd against even dips, and which star in the image dims;
- `REPORT.md`, `case.yaml`, `results.json` and `provenance.json` (exactly which code, data and cutoffs made it).

## Status

| Step | What | State |
| --- | --- | --- |
| 1 | Installable package, frozen cutoff files shipped inside it | done (0.1.0rc1) |
| 2 | The `diplo` command, `diplo --check` and the automatic tier | done (0.1.0rc1-rc4) |
| 3 | Slow real-star check that results match the Transit Trials toolkit | done: identical on every line (29 Nov 2026) |
| 4 | Downloads kept in a folder on your own computer; one copy of the download code | done (0.1.0rc8) |
| 5 | [First-runs guide](docs/GUIDE.md) with two stars whose answers are known | done (0.1.0rc6) |

Next, after 0.1.0: `diplo inject` (planting fake planets to see what a search would miss), `diplo survey` (a
list of stars), `diplo scorecard`, `diplo timing` (eclipse timing for triple stars) and older eclipse times from
AAVSO (read only).

## Where the code is

DIPLO is a copy of the toolkit in [derek/transit-trials](https://github.com/derek/transit-trials)
(`tools/transit`, with the frozen cutoffs in `calibration/`), where every change still has to pass that project's
tests and its "never get worse" scorecard. Transit Trials switches to installing DIPLO only once both give
exactly the same results on every test star and every existing case. How the toolkit works:
[docs/TOOLKIT.md](https://github.com/derek/transit-trials/blob/main/docs/TOOLKIT.md) in that repo.

Known limits: it reads TESS-SPOC full-frame light curves only, so a star with only 2-minute or QLP light curves
comes out "not measured: no data"; and its automatic tier can sit below a hand-checked tier (no own photometry
yet).

## How to credit DIPLO

If you use DIPLO in work you publish, please cite it: GitHub's **Cite this repository** button (from
[CITATION.cff](CITATION.cff)) gives the reference. Every report DIPLO writes ends with the same credit line, and
`provenance.json` records the exact version. A DOI per release will come with 1.0. Please also credit what
DIPLO relies on: TESS data from MAST, Gaia (ESA), TRICERATOPS (Giacalone et al. 2021, AJ 161, 24) and LEO-Vetter
(Kunimoto et al. 2025, AJ 170, 280).

DIPLO is MIT-licensed. Two of the packages it installs, batman and LEO-Vetter, are GPL-3.0: DIPLO uses them
without copying their code, but anyone who bundles them into one combined program takes on the GPL's terms.

## Rules it follows

- A result is a **candidate**, never a planet; nothing is called "validated". That takes follow-up
  observations and a refereed paper.
- A test that could not run (an archive outage, missing data) is **not measured**, never a pass.
- The cutoffs are frozen files, never loosened to let a signal through.
- Nothing is sent anywhere: results stay on your computer.

## Credits

DIPLO stands on public data and other people's open tools. Thank you to all of them.

**Data**
- [TESS](https://science.nasa.gov/mission/tess/) light curves and images from NASA's
  [MAST](https://archive.stsci.edu/missions-and-data/tess) archive, including the
  [TESS-SPOC](https://archive.stsci.edu/hlsp/tess-spoc) light curves and [TESScut](https://mast.stsci.edu/tesscut/) cut-outs
- [Gaia](https://www.cosmos.esa.int/web/gaia) (ESA), through the [Heidelberg Gaia archive](https://gaia.ari.uni-heidelberg.de/)
- The [TESS Input Catalog](https://tess.mit.edu/science/tess-input-catalogue/) (through MAST)
- [ExoFOP](https://exofop.ipac.caltech.edu/tess/) TOI list and the [NASA Exoplanet Archive](https://exoplanetarchive.ipac.caltech.edu/)
- [LAMOST](https://www.lamost.org/) spectra through [VizieR](https://vizier.cds.unistra.fr/) (CDS), and [HEASARC](https://heasarc.gsfc.nasa.gov/)

**Tools**
- [TRICERATOPS](https://github.com/stevengiacalone/triceratops): false-positive score (Giacalone et al. 2021)
- [LEO-Vetter](https://github.com/mkunimoto/LEO-Vetter): second-opinion vetting (Kunimoto et al. 2025)
- [batman](https://github.com/lkreidberg/batman): transit model (Kreidberg 2015)
- [emcee](https://github.com/dfm/emcee): shape fit sampler (Foreman-Mackey et al. 2013)
- [wotan](https://github.com/hippke/wotan): light-curve flattening (Hippke et al. 2019)
- [Astropy](https://www.astropy.org/) and [astroquery](https://github.com/astropy/astroquery): astronomy basics and archive queries
- [NumPy](https://numpy.org/), [SciPy](https://scipy.org/), [pandas](https://pandas.pydata.org/), [PyArrow](https://arrow.apache.org/docs/python/), [Numba](https://numba.pydata.org/) and [Matplotlib](https://matplotlib.org/)
- [Requests](https://requests.readthedocs.io/) and [PyYAML](https://pyyaml.org/)

DIPLO itself is MIT-licensed.
