<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/header-dark.png">
  <img src="assets/header-light.png" alt="DIPLO: a Diplodocus silhouette crossing a glowing star, with the star's light curve dipping below it. Dip Investigation Pipeline for Light-curve Observations." width="100%">
</picture>

# DIPLO

**DIPLO** (**D**ip **I**nvestigation **P**ipeline for **L**ight-curve **O**bservations, after Diplodocus) checks
whether a dip in a star's brightness looks like a planet passing in front of it. You give it a star from
NASA's TESS mission (a TIC number), and optionally a period, and it runs a fixed list of vetting tests on
public data and writes a plain-language report.

It is the vetting toolkit of [Transit Trials](https://derek.io/transit-trials/), packaged so that anyone can
run it on their own computer. **It is being built now (28 Nov 2026); it is not ready to use yet.**

## What you will get

```
diplo TIC 402710280                  # search the star for repeating dips, then test them
diplo TIC 402710280 --period 36.34   # test a signal that is already known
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
| 1 | Installable package, frozen cutoff files shipped inside it | in progress |
| 2 | The `diplo` command and the automatic tier | next |
| 3 | Slow real-star check that results are unchanged | next |
| 4 | Downloads kept in a folder on your own computer | planned |
| 5 | Guide and a worked example with its expected answer | planned |

Later: `diplo selftest`, `diplo inject` (planting fake planets to see what a search would miss), our own
photometry from the raw images, `diplo timing` (eclipse timing for triple stars) and `diplo circumbinary`.

## Where the code is

Until step 5 the code lives in [derek/transit-trials](https://github.com/derek/transit-trials) (`tools/transit`,
with the frozen cutoffs in `calibration/`), where every change has to pass that project's tests and its
"never get worse" scorecard. It moves here once it is stable. How the toolkit works:
[docs/TOOLKIT.md](https://github.com/derek/transit-trials/blob/main/docs/TOOLKIT.md) in that repo.

## Rules it follows

- A result is a **candidate**, never a planet; nothing is called "validated". That takes follow-up
  observations and a refereed paper.
- A test that could not run (an archive outage, missing data) is **not measured**, never a pass.
- The cutoffs are frozen files, never loosened to let a signal through.
- Nothing is sent anywhere: results stay on your computer.

## Credits

DIPLO uses public data from NASA's TESS mission (MAST), ESA's Gaia mission and other public catalogues, and
other people's open tools: TRICERATOPS (Giacalone et al.), LEO-Vetter (Kunimoto et al. 2025), batman,
astropy and others. MIT License.
