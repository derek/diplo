# Your first DIPLO runs

This guide walks through two stars whose answers are known ahead of time. Run them first. If you get the
same answers, your install works and you know how to read a report. You don't need to know any astronomy.

**Before you start:** install DIPLO and run `diplo-setup` once ([README](../README.md#install)). Then:

```
diplo check
```

Every line should be green. `diplo check` checks for the default config (`quick`); `diplo check --config full`
checks for the one with TRICERATOPS; `diplo check --local` checks only this computer, not the outside archives. The deep tests need LEO-Vetter (`pip install --pre "diplo[leo]"`): without it, a run
that includes them stops before downloading anything and says what to install. Every run does this fast local
check first (about a second). A yellow VizieR or HEASARC line only means a catalogue was down. If anything is red, see
[TROUBLESHOOTING.md](TROUBLESHOOTING.md).

## What DIPLO does, in one paragraph

NASA's TESS telescope measures how bright stars are, every few minutes, for weeks at a time. When a planet
passes in front of its star, the star dims a little, on a regular clock. DIPLO downloads a star's TESS
light curves, searches them for a repeating dip, and then runs a fixed list of vetting tests that look for
the usual impostors: two stars eclipsing each other, a neighbouring star's dip leaking into the picture,
starspots, glitches. It also runs the same search on the light curve turned upside down. Any "dip" found
there can only be noise, so it sets how strong a real signal has to be on this particular star.

## Example 1: a known planet system (TOI-270)

```
diplo TIC259377017 --config quick
```

`--config quick` skips TRICERATOPS, the slowest test (it estimates how likely the dip is a false positive). The
run then takes a few minutes instead of up to an hour. The first run is slower, because the data is
downloaded; later runs read it from your computer.

**Expected answer:** a dip every **5.66 days**, with every test within its cutoff, with a size
of about 2.5 Earth radii. This is the planet TOI-270 c, which professional astronomers have confirmed. DIPLO
finds it with no hint: you did not give it the period.

Open the folder `diplo-TIC259377017/` and read `REPORT.md`:

- **The first lines say what was measured**: how many tests came out within their cutoffs, which came out
  outside, and which could not be measured. DIPLO gives no verdict of its own. To also get the Transit
  Trials project's automatic tier, download its config and rules once
  (`curl -LO https://raw.githubusercontent.com/derek/diplo/main/tests/data/tt-quick.yaml -LO https://raw.githubusercontent.com/derek/diplo/main/tests/data/gauntlet.yaml`) and run
  `diplo TIC259377017 --config tt-quick.yaml`: for TOI-270 it
  says `Vetted: passed every vetting test`. From best to worst the tiers are Strong candidate, Vetted, Weak
  candidate, Unconfirmed signal, Ruled out. Even "Strong candidate" means a candidate, never a confirmed
  planet. The measurements are the same with or without rules.
- **"Not a new find"** means NASA's lists already hold a signal at this period. For TOI-270 that is
  expected. On a star of your own, it is the first thing to check.
- **The signal table** gives the period, how deep the dip is, how long it lasts and how many dips were
  seen. The search score is compared with this star's own upside-down cutoff.
- **`fold.png`** stacks every dip on top of each other. A planet gives a flat line with a clean,
  round-bottomed dip in the middle.
- **"Every test"** lists each test with its outcome, its value and the cutoff it was held to. The cutoffs
  are frozen files that come with DIPLO, and nothing changes them per star. Lines marked "info" are
  recorded but don't count for or against the signal.
- **"What a person should still check"** is the work DIPLO can't do for you.

With `--config full` (the command line runs `quick` unless told otherwise), the report also gives TRICERATOPS's false-positive score as a mean and range over 20
runs. The score assumes the dip is real and the star is a typical one.

To test a signal you already know about, give its period in days:

```
diplo TIC259377017 --period 5.66051 --config quick
```

## Example 2: a star with no known planet (TIC 229738635)

```
diplo TIC229738635 --config quick
```

This is a Sun-like star about 36 parsecs (120 light years) away, which TESS watched for 40 sectors (each
about four weeks). Nobody has reported a planet around it. It takes longer than example 1, because there
is much more data.

**Expected answer:** several tests outside their cutoffs (with `--config tt-quick.yaml`: `Ruled out`). DIPLO always reports the strongest thing its search found, and on a
quiet star that is noise. Here the best signal is a very faint 155-day wobble. It is weaker than this
star's upside-down cutoff, and it fails "Flat outside the dips", "Not one glitch" and "Dips look alike".
That is what most stars look like. Tests outside their cutoffs are the normal answer, not a broken
install.

## If you get a different answer

- **A different tier on example 1 or 2:** first check that `diplo check` is all green and that the data
  downloaded fully (a line in the report says how many sectors were used). Then open an
  [issue](https://github.com/derek/diplo/issues) with the report folder attached.
- **"not measured: no data"** on a star of your own usually means TESS has no TESS-SPOC full-frame light
  curves for it (only 2-minute or QLP ones). DIPLO reads only those for now.
- **"not measured"** on a test means an archive was down or a number was missing. That test can't let a
  signal through. Run the star again later.

## What not to say about a result

DIPLO is a 0.x release. It is an honest attempt at being accurate, not a reviewed scientific tool. So:

- Call a signal a **candidate** or a **signal**, never a planet, and never "validated" or "confirmed".
  Only a refereed paper confirms a planet.
- Before calling anything new, check the NASA Exoplanet Archive, ExoFOP and the literature (ADS).
  "Nothing found" in a search is not proof that a signal is new.
