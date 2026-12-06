<!-- This file is the page shown on PyPI (pyproject.toml `readme`). Keep it free of version numbers and release
status, and use full https:// links: PyPI cannot follow links relative to this repository.
tests/test_pypi_page.py checks both, so the page stays right for every release. -->

# DIPLO: look for planets in public telescope data

**DIPLO** (**D**ip **I**nvestigation **P**ipeline for **L**ight-curve **O**bservations, after Diplodocus) searches a
star's brightness measurements from NASA's TESS telescope for small, repeating dips, the kind a planet makes when it
passes in front of its star. It then runs vetting tests on the strongest dip to check whether something else, such as
a pair of stars eclipsing each other, could explain it better. It is the toolkit of
[Transit Trials](https://derek.io/transit-trials/), packaged so that anyone can run it on their own computer. Its home is
[github.com/derek/diplo](https://github.com/derek/diplo).

**Versions below 1.0 are an honest attempt at being accurate, not a reviewed scientific tool: don't cite them as one.**
`pip show diplo` prints the version you have installed; what changed in each version is in the
[changelog](https://github.com/derek/diplo/blob/main/CHANGELOG.md).

**New to planet hunting, or using an AI assistant?** After installing, type `diplo`: it says what it does and where
to start, and `diplo suggest` lists starting stars with known answers. AI assistants: run `diplo guide` first (the
guide is also `transit/AGENTS.md` inside the package).

A prompt that works in any AI assistant that can run code: *Install DIPLO from PyPI (`pip install "diplo[leo]"`,
Python 3.13+), run `diplo guide`, then let's investigate HD 172167* (any star name or TIC number).

## Install

```bash
python3.13 -m venv diplo-env && source diplo-env/bin/activate   # needs Python 3.13 or newer
pip install "diplo[leo]"        # about 1 GB of scientific packages; [leo] adds LEO-Vetter
diplo-setup                     # once: makes TRICERATOPS's pytransit import under numpy 2
diplo check                     # is this computer ready? (about 30 seconds; runs no tests)
```

DIPLO needs Python 3.13 or newer: below 3.13, TRICERATOPS 1.1 requires numpy 1, so pip would fall back to
TRICERATOPS 1.0.x, which asks the TRILEGAL server for background stars and fails on its security certificate.
If your computer has no Python 3.13, or pip is set up for a work package server, the
[troubleshooting guide](https://github.com/derek/diplo/blob/main/docs/TROUBLESHOOTING.md) has a two-line route with uv.

`diplo-setup` is needed because TRICERATOPS asks for an old version of one of its parts (pytransit 2.2) that no
longer imports with numpy 2; `diplo-setup` edits that installed part so it does. Without it the false-positive test
is *not measured*. Without `[leo]`, the LEO-Vetter test is *not measured*.
Downloads are kept in `~/.cache/diplo` and `~/.cache/lccache` (set `LCCACHE_ROOT` and `LCCACHE_BULK` to move them).

## First runs

```bash
diplo TIC259377017                         # TOI-270, a known planet system: search it and test its strongest dip
diplo TIC259377017 --period 5.66051        # test a signal that is already known
diplo TIC229738635                         # a Sun-like star with no known planet: nothing passes
diplo TIC259377017 --config full           # add TRICERATOPS, the slowest test (up to an hour; skipped unless asked)
```

The expected answer for each of these is in the [guide](https://github.com/derek/diplo/blob/main/docs/GUIDE.md).
A progress bar shows the step running and a rough time left (`--quiet` turns it off).

Each run writes a folder per star with a plain-language `REPORT.md`: the signal (period, dip depth and length,
estimated size in Earth radii), a table of every vetting test with its value, its cutoff and whether it came out
within it, outside it or *not measured*, a false-positive score from
[TRICERATOPS](https://github.com/stevengiacalone/triceratops), plots, `results.json`, and `provenance.json`, which
records exactly which code, config, data and cutoffs made the result. A config
([CONFIG.md](https://github.com/derek/diplo/blob/main/docs/CONFIG.md)) chooses the steps and can add a rule file that
gives a tier.

Known limits: it reads NASA's SPOC and TESS-SPOC light curves only (a star with only QLP light curves comes
out "not found"), and a tier from a rule file can sit below a hand-checked tier.

## What is in the package

- `transit`: the search, the vetting tests and the report writer, exactly as the Transit Trials project runs them.
- `gates`, `vetting_gates`, `lccache`: the cheap gates and the data cache the toolkit uses.
- `transit/_calibration`: the frozen cutoff files, unchanged (`transit.paths.CAL_DIR`). The environment variable
  `DIPLO_CALIBRATION` can point to another folder.

Nothing is sent anywhere: results stay on your computer.

## Rules that still apply

Results are candidates, never planets, and nothing is called "validated". An outage, missing value or
empty input is *not measured*, never a pass, whatever a config or rule file says. DIPLO gives no tier by default;
the Transit Trials rules ([gauntlet.yaml](https://github.com/derek/transit-trials/blob/main/rules/gauntlet.yaml)) use
the project's [tier ladder](https://github.com/derek/transit-trials/blob/main/docs/PROCESS_GUIDE.md#tier-ladder-27-nov-2026).

## More

- [README](https://github.com/derek/diplo#readme), with credits for the data and tools DIPLO relies on and how to cite it
- [What comes next](https://github.com/derek/diplo/blob/main/ROADMAP.md)
- Problems: [Issues](https://github.com/derek/diplo/issues); ideas: [Discussions](https://github.com/derek/diplo/discussions)
