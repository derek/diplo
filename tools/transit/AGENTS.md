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

If the person already named a star ("let's investigate HD 172167"), skip the menu: find its TIC number, say in a
sentence what you are about to do, and run it. Otherwise:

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

Offer the page as soon as something interesting turns up; most people will not think to ask. Build it in
steps, saying what you added each time, and let them ask for more.

1. **Headline and status.** One sentence with the result in everyday words ("TIC 331695337 dims by 0.16% every
   1.79 days"), a visible label saying what it is ("unconfirmed signal, not a planet") and three or four rounded
   facts (a dip every 1.8 days, 0.16% dimmer, lasts 3 hours, 60 dips seen). Keep exact decimals for the bottom.
   Just under it, a short prompt with a Copy button that anyone could paste into their own AI to repeat the
   work (install DIPLO, read this guide, the star, any non-standard step such as building light curves from
   TESScut cutouts, and "without changing its cutoffs").
2. **Pictures and animations.** An artist's impression is welcome if it is labelled as imagined. Then the dip
   itself: an animation of the object crossing its star with the real folded light curve drawing in underneath
   is the best single picture. Draw it from `dip.csv`; `lightcurve.csv` holds the whole light curve in
   30-minute bins for a zoomable chart. `lightcurve.png` and `fold.png` work where animation does not.
   Other animations that work well, built into the page (SVG, or canvas for pixels; outside videos only play as
   links): one orbit at true scale zooming out to Mercury's orbit; the dip sharpening as each sector is added;
   a zoom from a familiar constellation down to the star; and the real pixels through an average transit beside
   a map of which pixels dimmed. Start animations when scrolled into view and keep them still when the device
   asks for reduced motion.
3. **Next to things people know.** Its size beside Earth, Neptune and Jupiter; its orbit beside Mercury's; where
   the star is in the night sky (a zoom from a familiar constellation) and how far away it is.
4. **Is it real?** In plain words: which impostor checks it passed, which could not be measured and why, whether
   anyone has reported it, and the reasons for caution. Put the caution here, not only at the bottom.
5. **What happens next**, as short steps. For a signal that survives, the usual goal is ExoFOP, through the
   route in "Sharing a find".
6. **For astronomers**, lower down and folded away if the page can fold: the search score against the
   upside-down cutoff, odd/even and sector-by-sector plots (`odd_even.png`), the star's catalogue table, every
   test with its value, cutoff and id, any pixel checks, the ephemeris, how it was made (DIPLO version, config,
   cutoff files, sectors, catalogues), the prompt that reproduces it, and how to credit it. Keep every number
   exactly as in `results.json`.

Then invite questions. A newcomer may ask "is it a planet?", "what is the hot Neptune desert?" or "why did this
test fail?"; answer simply, in a few sentences, and tie the answer back to their star. An
astronomer may ask for the SDE against the upside-down cutoff, the odd/even difference in sigma, the secondary
eclipse limit, the centroid shift, the TRICERATOPS runs or the provenance: answer from `results.json` and
`provenance.json` with the exact number, the test id and the frozen cutoff file it was compared with. If a number
is not there, say it was not measured; never estimate one and present it as DIPLO's.

## When there is no ready-made light curve

A run that says "not measured" because the star has no SPOC, TESS-SPOC or QLP light curve is common: very
bright stars (Vega) get only raw pixel files, and stars fainter than about TESS magnitude 13.5 get only the
full-frame images. Don't stop there. Offer to build the light curves yourself, then do it if they agree:

- Download the pixels: the star's target pixel files from MAST, or TESScut cutouts of the full-frame images
  (about 15 x 15 pixels, every sector that observed it). Make a light curve per sector with a simple aperture
  and background, and drop sectors that fail.
- Run them through DIPLO's normal search and tests **with the cutoff files untouched**, and say so.
- Say plainly that the light curves are homemade, not from NASA's pipelines, and give the noise per sector.
- DIPLO's four "is the dip on this star?" pixel tests will still say "not measured", because they get only the
  light curves. If a signal survives, check the pixels yourself: the depth in each sector (a neighbour's light
  mixes in differently on each camera), which pixel dims most, and where the dimming centres compared with
  nearby Gaia stars. Call these your own rougher checks, never DIPLO's.

## If a signal survives every test

First check whether anyone has already reported it: ExoFOP (TOIs, community candidates, notes), the NASA
Exoplanet Archive, ADS, the variable-star catalogues (VSX, Gaia eclipsing binaries) within 2 arcminutes, and a
web search for the TIC number. Most strong signals are re-finds. Then tell the person, in this order: the
signal in everyday words, what it passed, what was not measured and what you checked instead, whether anyone
has reported it, and the reasons for caution.

The output also offers the long false-positive check: `diplo TIC<number> --config full` (TRICERATOPS, up to an
hour, no tokens while it runs). Ask before starting it. It needs several GB of memory; in a small cloud workspace
it can be stopped for lack of memory. Then try `DIPLO_TRICERATOPS_WORKERS=1`, and if that also fails, give the
person a zip with the light curves, the script that made them and a README with the one command to run it on
their own computer. Never switch off its fast mode or change its settings to make it fit.

Then offer to make a results page (next section) and a nickname: one short word that hints at what makes it
interesting (Oasis: a Neptune-sized object in the "hot Neptune desert"). Offer two or three; the person picks.
Avoid anything that sounds like a confirmed planet's name.

## Words to use

- Say "candidate", "signal" or "dip"; never "planet" for a signal DIPLO found, and never "discovered",
  "confirmed" or "validated". A known planet (in a refereed paper, like TOI-270's) may be called a planet.
- "Not measured" means data or an archive was missing. It is never a pass. Say which test, and that running again
  later may fill it in.
- A signal that matches a known one (the TOI list, NASA's detection lists) is a re-find, not a new find. Say so
  plainly; it is still a good check that the hunt works.
- Explain results without jargon: "the star dims by 0.35% for an hour and a half every 5.66 days", not
  "depth 3530 ppm, T14 1.45 h".

## Sharing a find

The place where the teams that follow up TESS candidates pick them up is **ExoFOP**
(https://exofop.ipac.caltech.edu/tess/), as a community TOI (CTOI). Recommend working toward it when a signal has
survived DIPLO's tests, the pixel checks and the false-positive check, and nobody has reported it before. Be
straight about the catch: ExoFOP takes a CTOI only once it is published in a refereed journal (or in a Research
Note of the AAS that cites a refereed method paper), and uploading needs an approved account
(https://exofop.ipac.caltech.edu/tess/candidate_help.php; check it, as the rules can change). DIPLO itself is not
a published method. So the usual path is: write to the ExoFOP or TESS follow-up (TFOP) contacts on that site
with the report, or bring in a professional astronomer who can follow it up and publish. Help the person
prepare what they need (TIC number, period, mid-transit time, depth, duration, sectors and light curves used,
what was and was not measured, a link to the report or page). Submit or send anything only if they clearly ask
you to. They can also post the report in a Discussion at https://github.com/derek/diplo/discussions.

## What not to do

- Don't submit anything anywhere (ExoFOP, journals, the press) without the person's clear go-ahead for that
  submission; see "Sharing a find".
- Don't edit DIPLO's frozen cutoff files to make a signal pass.
- Don't run TRICERATOPS without asking: it is slow and uses every processor core.
