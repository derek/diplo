<picture>
  <source media="(prefers-reduced-motion: reduce) and (prefers-color-scheme: dark)" srcset="assets/header-dark.png">
  <source media="(prefers-reduced-motion: reduce)" srcset="assets/header-light.png">
  <source media="(prefers-color-scheme: dark)" srcset="assets/header-dark-animated.svg">
  <img src="assets/header-light-animated.svg" alt="A Diplodocus silhouette walking across a glowing star while the star's measured brightness is drawn below it, dipping as it passes." width="100%">
</picture>

# DIPLO

**DIPLO** (**D**ip **I**nvestigation **P**ipeline for **L**ight-curve **O**bservations) is a toolkit to search 
known stars for potential planetary candidates. It accomplishes this by looking at public light-curve data and
analyzing whether a dip in a star's brightness looks like a planet passing in front of it.

It is the vetting toolkit of [Transit Trials](https://derek.io/transit-trials/), packaged so that anyone can
run it on their own computer. 

**New to this, or using an AI assistant?** Install it (below), then type `diplo`: it says what it does and where to
start. Ask your AI assistant to run `diplo guide` first; that guide tells it how to help you hunt.
A prompt that works in any AI assistant that can run code: *Install DIPLO from PyPI (`pip install "diplo[leo]"`,
Python 3.13+), run `diplo guide`, then let's investigate HD 172167* (any star name or TIC number).

**0.x versions are an honest attempt at being accurate, not a reviewed scientific tool: don't cite them as one.**

## Install

```
python3.13 -m venv diplo-env && source diplo-env/bin/activate   # needs Python 3.13 or newer
pip install "diplo[leo]"        # about 1 GB of scientific packages; [leo] adds LEO-Vetter (without it, that test is not measured)
diplo-setup                     # one-time fix for TRICERATOPS's pytransit on numpy 2
diplo check                   # is this computer ready? (about 30 seconds; runs no tests)
```

Python 3.13 is needed because TRICERATOPS 1.1 (the version that no longer contacts the TRILEGAL server, whose
security certificate fails) only works with numpy 2 from Python 3.13 on.

If your Mac or PC has no Python 3.13, or pip is set up for a work package server, the
[troubleshooting guide](docs/TROUBLESHOOTING.md) has a two-line route with uv.

Downloads are kept in `~/.cache/diplo` and `~/.cache/lccache` (set `LCCACHE_ROOT` and `LCCACHE_BULK` to move them).
First runs, with their expected answers: [docs/GUIDE.md](docs/GUIDE.md). Full install notes: [docs/STANDALONE.md](docs/STANDALONE.md). Something not working? [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md). What changed: [CHANGELOG.md](CHANGELOG.md). What comes next: [ROADMAP.md](ROADMAP.md). How each release scores and how fast it runs: [Trackway](docs/TRACKWAY.md), with the history in [Strata](https://derek.github.io/diplo/strata/).

## Examples

[TOI-270](https://en.wikipedia.org/wiki/TOI-270), a known planet system
```
diplo TIC259377017
```

Test a signal that is already known
```
diplo TIC259377017 --period 5.66051
```

A Sun-like star with no known planet: nothing passes
```
diplo TIC229738635
```

Add TRICERATOPS, the slowest test (up to an hour; the command line skips it unless asked)
```
diplo TIC259377017 --config full
```

A config file of your own ([docs/CONFIG.md](docs/CONFIG.md)): here the Transit Trials rules add a tier (Vetted)
```
diplo TIC259377017 --config tt-quick.yaml
```

More information can be found in [docs/GUIDE.md](docs/GUIDE.md).

The tool will generate a folder per star with:

- a **summary of the measurements**: how many tests came out within their cutoffs, which came out outside,
  and which could not be measured. DIPLO does not give a verdict by default. A config (`--config`, see
  [docs/CONFIG.md](docs/CONFIG.md)) says which steps run, which frozen cutoff files they use and how the result is
  reported; one that names a rule file also gives that file's tier with one line saying why. The Transit Trials project's rules,
  [gauntlet.yaml](https://github.com/derek/transit-trials/blob/main/rules/gauntlet.yaml), give Strong candidate,
  Vetted, Weak candidate, Unconfirmed signal or Ruled out; copy it to write your own. Rules only read the
  measurements, and something not measured never counts as a pass, whatever a rule file says;
- the **signal**: period, dip depth and length, estimated size in Earth radii;
- a **test table**: each vetting test with its value, its cutoff and whether it came out within it, outside it or not measured, with its reason;
- a **false-positive score** from [TRICERATOPS](https://github.com/stevengiacalone/triceratops) (mean and range
  of repeated runs);
- **plots**: the folded dip, odd against even dips, and which star in the image dims;
- `REPORT.md`, `results.json` and `provenance.json` (exactly which code, config, data and cutoffs made it), and
  `case.yaml` for the Transit Trials website when the config asks for it.

## Can I use this for actual science?

Maybe? You tell me, cause I'm curious. I'm a software engineer, not an astronomer. This is just a tool that ties 
together lots of other tools into a standard pipeline. Those underlying tools have been reviewed and are citable, 
so perhaps this is most useful for easy access and quick analysis before the real science begins?

If you use DIPLO in work you publish, please cite it: GitHub's **Cite this repository** button (from
[CITATION.cff](CITATION.cff)) gives the reference. Every report DIPLO writes ends with the same credit line, and
`provenance.json` records the exact version. A DOI per release will come with 1.0. Please also credit what
DIPLO relies on: TESS data from MAST, Gaia (ESA), TRICERATOPS (Giacalone et al. 2021, AJ 161, 24) and LEO-Vetter
(Kunimoto et al. 2025, AJ 170, 280).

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
