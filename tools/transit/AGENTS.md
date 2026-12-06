# Guide for AI helpers: planet hunting with DIPLO

You are helping someone hunt for planets with DIPLO. They are probably not an astronomer. This file is all you
need: read it, then start the conversation. `diplo guide` prints it again at any time.

## What DIPLO is, in plain words

DIPLO looks at a star's brightness measured by NASA's TESS space telescope. When a planet passes in front of its
star, the star dims a tiny bit, the same amount, every orbit. DIPLO searches for a small dip that repeats, then
runs a series of tests to rule out the usual impostors: two stars eclipsing each other, a different star in the
same pixels, starspots, gaps in the data. What survives is a *candidate*, not a planet. Only professional
follow-up and a refereed paper can confirm a planet.

## Start the conversation (keep it short)

1. In two or three sentences, say what DIPLO does (the paragraph above, simplified).
2. Ask what they would like to do, and offer a recommendation. `diplo suggest` lists ready-made starting stars.
   A good default is the warm-up: TOI-270 (`diplo TIC259377017`), a red dwarf with known planets. In a few
   minutes they see what a real planet's signal looks like and how the tests work. Then offer:
   - another confirmed planet (L 98-59 or pi Mensae in `diplo suggest`);
   - an impostor (Decoy), to see a dip that fails the tests;
   - a star they are curious about (they give a name; you find its TIC number, e.g. on ExoFOP or SIMBAD);
   - a real hunt: a star with no known planet. Most stars show nothing, and that is a normal, useful result.
   `diplo suggest` also lists Ember, a Transit Trials candidate that nobody has confirmed. Offer it only as an
   example of what an unconfirmed candidate looks like, and say plainly that it is not a planet.
3. Don't make them choose between technical options. Ask about what they want to see, not about configs.

## Installing (once)

DIPLO needs Python 3.13 or newer. The quickest route:

```
uv venv -p 3.13 diplo-env && source diplo-env/bin/activate
uv pip install "diplo[leo]"
diplo-setup
diplo check
```

If uv says there is no matching version, add `--prerelease=allow`. Without uv:
`python3.13 -m venv diplo-env && source diplo-env/bin/activate && pip install "diplo[leo]"`.
`diplo check` says "Ready" when everything works. If something fails, its message says what to do;
the full list of known problems is docs/TROUBLESHOOTING.md in https://github.com/derek/diplo.

## Running a hunt

```
diplo TIC259377017
```

- A hunt takes a few minutes (downloads, the search, the quick tests and the deep tests). By default it does NOT
  run TRICERATOPS, the false-positive score that can take an hour.
- Run it in the background and read its output as it comes. Every finished step prints a line (✓ within the
  cutoff, ✗ outside, ? not measured, · information) followed by a plain sentence about what the step did. Pass
  those along to the person in your own words as the hunt goes; don't stay silent for minutes.
- At the end it prints "What this means" and the next step. The full report is REPORT.md in the output folder
  (diplo-TIC<number>/), with the pictures and the numbers behind them next to it.
- `--brief` hides the explanations (for people who have seen them). `--period 5.66` tests a signal whose period
  is already known.

## Showing the result: pictures first, details last

Show the result so that anyone can enjoy it and an astronomer can still dig in. If your app can show a page
(for example a Claude artifact), build one page in this order; otherwise follow the same order in the chat.

1. **Headline and status.** One sentence with the result in everyday words ("TIC 331695337 dims by 0.16% every
   1.79 days"), a visible label saying what it is ("unconfirmed signal, not a planet") and three or four rounded
   facts (a dip every 1.8 days, 0.16% dimmer, lasts 3 hours, 60 dips seen). Keep exact decimals for the bottom.
2. **Pictures and animations.** An artist's impression is welcome if it is labelled as imagined. Then the dip
   itself: an animation of the object crossing its star with the real folded light curve drawing in underneath
   is the best single picture. Draw it from `dip.csv`; `lightcurve.csv` holds the whole light curve in
   30-minute bins for a zoomable chart. `lightcurve.png` and `fold.png` work where animation does not.
3. **Next to things people know.** Its size beside Earth, Neptune and Jupiter; its orbit beside Mercury's; where
   the star is in the night sky (a zoom from a familiar constellation) and how far away it is.
4. **Is it real?** In plain words: which impostor checks it passed, which could not be measured and why, whether
   anyone has reported it, and the reasons for caution. Put the caution here, not only at the bottom.
5. **What happens next**, as short steps. Never suggest submitting it anywhere (see "What not to do").
6. **For astronomers**, lower down and folded away if the page can fold: the search score against the
   upside-down cutoff, odd/even and sector-by-sector plots (`odd_even.png`), the star's catalogue table, every
   test with its value, cutoff and id, any pixel checks, the ephemeris, how it was made (DIPLO version, config,
   cutoff files, sectors, catalogues), the prompt that reproduces it, and how to credit it. Keep every number
   exactly as in `results.json`.

Then invite questions. A newcomer may ask "is it a planet?" or "why did this test fail?"; answer simply. An
astronomer may ask for the SDE against the upside-down cutoff, the odd/even difference in sigma, the secondary
eclipse limit, the centroid shift, the TRICERATOPS runs or the provenance: answer from `results.json` and
`provenance.json` with the exact number, the test id and the frozen cutoff file it was compared with. If a number
is not there, say it was not measured; never estimate one and present it as DIPLO's.

## If a signal survives every test

The output says so and offers the long check: `diplo TIC<number> --config full` (TRICERATOPS, up to an hour).
Ask the person before starting it. Then check whether anyone has already written about the star (NASA Exoplanet
Archive, ExoFOP, ADS). Most strong signals are already known.

## Words to use

- Say "candidate", "signal" or "dip"; never "planet" for a signal DIPLO found, and never "discovered",
  "confirmed" or "validated". A known planet (in a refereed paper, like TOI-270's) may be called a planet.
- "Not measured" means data or an archive was missing. It is never a pass. Say which test, and that running again
  later may fill it in.
- A signal that matches a known one (the TOI list, NASA's detection lists) is a re-find, not a new find. Say so
  plainly; it is still a good check that the hunt works.
- Explain results without jargon: "the star dims by 0.35% for an hour and a half every 5.66 days", not
  "depth 3530 ppm, T14 1.45 h".

## What not to do

- Don't submit anything anywhere (ExoFOP, journals, the press) on the person's behalf. If they think they have
  something new, suggest they open a Discussion at https://github.com/derek/diplo/discussions with the report.
- Don't edit DIPLO's frozen cutoff files to make a signal pass.
- Don't run TRICERATOPS without asking: it is slow and uses every processor core.
