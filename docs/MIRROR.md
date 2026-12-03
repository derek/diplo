# DIPLO 0.6: the mirror test for pulsating stars (design, 2 Dec 2026)

**Status:** design and fixed settings, written before any result was looked at. Waiting for Derek's OK. Nothing
here is switched on: the cutoff file `calibration/periodic_gates_v9.yaml` is a draft and is not registered.
Built on top of 0.5 (branch `claude/project-thread-847d7f`); 0.6 is not released before 0.5.

## The problem, in plain words

The cutoff for "a real repeating signal" is set by searching the same stars with the light curve turned upside
down: whatever scores high upside down is noise, so a real signal has to beat it. A planet's dip makes the star
fainter only, so it vanishes upside down. A pulsating star's smooth wave does not: turned upside down, a wave is
still a wave, with its troughs where its crests were. So the upside-down search finds the wave too, it passes the
other cheap checks now and then, and the whole sample's cutoff jumps to the wave's score. Every real signal in
that sample then has to beat a pulsating star.

Seen so far (from the search write-ups; nothing was re-run for this design):

| Search | Stars | What happened |
| --- | --- | --- |
| TTS-0096 | bright subgiants | TIC 55293484's 0.692-day wave scored 37.3 right way up and 33.3 upside down; the cutoff rose from 14.86 to 33.3 and 3 of 20 planted fake planets were lost below it. The only case under today's flatness rule (v7 and later) |
| TTS-0086 | eclipsing pairs | upside-down cutoff 412.9 instead of about 72 (before the v7 flatness rule) |
| TTS-0046 | heartbeat stars | upside-down cutoffs 470-1280 (before v7) |
| TTS-0075, TTS-0083 | eclipsing pairs | cutoff raised by pulsators (before v7) |

The first fix (removing the waves before searching, "pre-whitening", [PULSATION.md](PULSATION.md)) was parked on
30 Nov: on 96 A/F stars it did not lower the cutoff, because one leftover wave (TIC 219898822) still got through.

## The idea

Ask each signal one question: **is the same rhythm about as strong in the light curve turned the other way up?**

- A dip (planet, eclipse): strong one way up, nothing the other way. Passes.
- A smooth wave (pulsation, a spot turning with the star): about as strong both ways. Fails, as "a wave, not a dip".

The same question is asked of real signals (looking at the upside-down light curve) and of upside-down signals
(looking at the real one), with the same code and settings, so the waves leave the candidate list and the cutoff
together. In Lighthouse terms: a test that is just as red on an empty page as on your page is measuring the
network, not your site.

Every search already makes the upside-down copy, so the test is cheap: it only scores a narrow band of periods
around the signal's own period.

## What it does not fix

Real dips on a pulsating star can still fail the "flat outside the dips" check, because the light between dips is
wavy. Tremor (TOI-4505.01, TTC-0041) is that kind: its flatness check and LEO-Vetter's secondary-eclipse flag both
fail on the pulsations. The mirror test does not change those checks, so Tremor's result is not expected to move.
Removing the waves first (pre-whitening, parked) is the fix for that problem; it is a separate science change for a
later release, and it should do better then, because the mirror test would catch the kind of leftover wave that
sank it on 30 Nov.

## The test (gate `G1_mirror`)

For each vetted signal at period P, from search score (mode) m (per-season "semi" or all-data "coherent"), with
search strength `sde`:

1. Take the same star's light curve prepared the other way up (`periodic.prep_base` / `prep` with the opposite
   `invert`), exactly as that search used it.
2. Compute the same search spectrum, for the same mode, over the window of trial periods that `periodic.sde`
   uses to judge the point at P (its running-median window, centred on P), and turn it into strength the same way.
   This gives the value the other-way-up search had at P, without searching every period again.
3. `mirror_sde` = the highest strength within 3 trial periods either side of P (the peak can sit a step away).
4. **Fail** when `mirror_sde >= 7` **and** `mirror_sde >= 0.5 x sde`. Otherwise pass.
5. **Not measured** when the other-way-up light curve or spectrum can't be made (too few points, an error). Not
   measured never lets a signal through.

### Fixed settings (chosen now, before any result)

| Setting | Value | Why |
| --- | --- | --- |
| Ratio | 0.5 | a wave scores about the same both ways (TTS-0096: 33.3 / 37.3 = 0.89); a dip scores noise the other way, a few units at one fixed period. Half is far from both |
| Floor | 7 | a strength the other way under 7 is noise at a single period, so weak signals are never failed by chance. 7 is the same as the existing S/N cut |
| Period match | within 3 trial periods | the grid is oversampled 1.5x; 3 steps covers the peak's width and no more |
| Harmonics | not checked (P only) | a wave's strongest trough and crest repeat at the same period; checking 2P or P/2 would add chances to fail real dips |
| Which signals | every signal that reaches the cheap gates, real and upside-down alike | the rule that real and upside-down data are treated the same |
| Gate order | after `G1_echo`, before `G1_single` | it is a "what made this" check like the spin checks |
| Gates file | `periodic_gates_v9` = v8 plus `G1_mirror`, nothing else changed | one science change |
| Giant gates | unchanged (`giant_gates_v2`) | Transit Trials routes giant-sized signals there; a follow-up if the test proves itself |

## How it is checked (fixed now)

1. **Fail-on-purpose test** (`tests/test_mirror.py`): a made-up star with a smooth wave fails `G1_mirror` both
   right way up and upside down; the same star with box dips and no wave passes; a missing other-way-up light
   curve is not measured; the narrow-window strength equals the full-spectrum strength at P.
2. **Motivating star, reported but not evidence:** TTS-0096 (TIC 55293484) re-vetted under v8 and v9: its cutoff
   and its 20 planted fakes. Under the AGENTS.md rule, `motivated_by: TIC 55293484` goes in the v9 file and its
   result is shown under both.
3. **Locked grade, run once on the final code:** the stored real and upside-down runs and planted fakes of
   TTS-0046 (heartbeat), TTS-0075, TTS-0083, TTS-0086 (eclipsing pairs), TTS-0078, TTS-0082 (A/F stars) and
   TTS-0092 (subgiants), re-vetted with today's code under v8 and v9 (only the gates file differs). These samples
   were named in the pulsator look only from their write-ups; no star in them was looked at for this design.
   Reported per sample, with 95% ranges:
   - the upside-down cutoff, v8 vs v9;
   - upside-down signals that pass every gate at the frozen cutoffs (false alarms), v8 vs v9;
   - planted fakes that pass every gate, v8 vs v9, and **every fake failed by `G1_mirror`, listed one by one**;
   - real signals that pass under v8 and fail only `G1_mirror` under v9, listed one by one.
4. **Deep scorecard** in Transit Trials with `periodic_gates_v9`: nothing may get worse.

**Adopt** only if, on the locked grade, no planted fake is lost to `G1_mirror`, false alarms do not rise, and the
deep scorecard is not worse. If no cutoff falls anywhere in the grade, the test has no measured benefit and is
reported as such (and parked, like pre-whitening), not tuned.

## Release

0.6.0, one science change, after 0.5.0. New shipped configs (next free `quick_vN` / `full_vN` at build time) point
at `periodic_gates_v9`; older configs keep v8 and give exactly the older results. v9 is registered only after the
deep scorecard passes, and is added to Transit Trials' `calibration/` when it moves its pin.

## Addendum, 2 Dec 2026 ~09:00Z: how each graded search is replayed (written before any grade or TTS-0096 result)

Reading the seven searches' scripts showed that three kinds of search are in the grade, each with its own steps. Each
is replayed with **its own steps**, adding only `G1_mirror` (v9) to the gates it used; the other-way-up light curve is
made by the same steps, and the mirror strength uses that search's own period range (`vet.measure(mirror_kw=)`).

| Searches | Light curve and periods | Gates | Planted signals |
| --- | --- | --- | --- |
| TTS-0078, TTS-0082 (A/F stars), TTS-0092 (subgiants) | the star's own, 0.5-400 d | all periodic gates | planted planets, re-drawn with the search's own seed and draw order and searched again with today's code; v8 vs v9 on the same peak |
| TTS-0075, TTS-0083, TTS-0086 (eclipsing pairs) | the pair's own eclipses removed first (the search's `s02_search.residual`), 0.3-40 d | the search's subset (G0_stat, G1_depth, G1_snr, G1_single, G1b_consistency, G1_seasons, G1_rot, G1_echo) | planted second pairs, judged "found" by score only, never by gates, in that design: re-scored from their stored scores against the v8 and v9 cutoffs, not re-searched |
| TTS-0046 (heartbeat stars) | the star's own, 1-40 d; the "real" run looks for brightenings and the upside-down run for dips, as in that search | all periodic gates | planted heartbeats (not planets): reported, v8 vs v9, but **not** part of the "no planted fake lost" rule, which is about planets |

The adopt rule is unchanged otherwise. Peak lists are the stored ones (the searches are not re-run), vetted with today's
code under both versions, so the v8 column is today's code, not the numbers in the old write-ups.

## Results (2 Dec 2026)

Files: project folder `diplo-0-6/` (`tts-0096/`, `grade/<search>/rows.jsonl.gz`, `fakes_*.jsonl`, `<search>.summary.json`).
Script: `scripts/mirror_replay.py`. v8 and v9 are the same vetting run; v8 drops `G1_mirror`.

**Motivating star, TTS-0096 (not evidence).** v8 reproduces the write-up exactly: all-data cutoff 33.31, planted planets
found 16 of 20, passing every gate 8. v9: cutoff 14.86 (both waves, TIC 55293484 and TIC 55759485, fail the mirror
test both ways up), found 19 of 20 (95% range 76-99%), passing 9 of 20 (26-66%); no planted planet fails `G1_mirror`;
upside-down false alarms at the frozen cutoffs 2 -> 0. The quick window gave exactly the other way's full-search score
(TIC 55293484: 37.34 and 33.31, the two searches' own numbers).

**Locked grade (run once, 1:08-4:57 AM Pacific).**

| Search | Cutoffs v8 (per season / all data) | v9 | False alarms at frozen cutoffs v8 -> v9 | Planted, v8 -> v9 | Real signals passing v8 -> v9 |
| --- | --- | --- | --- | --- | --- |
| TTS-0092 subgiants | 12.0 / 14.86 | same | 0 -> 0 | planets passing 8 -> 8 of 20 (found 19 -> 19) | 1 -> 1 |
| TTS-0078 A/F stars | 12.0 / 14.86 | same | 0 -> 0 | planets passing 3 -> 3 of 24 (found 10 -> 10) | 0 -> 0 |
| TTS-0082 A/F stars | 12.0 / 14.86 | same | 0 -> 0 | planets passing 5 -> 5 of 24 (found 10 -> 10) | 0 -> 0 |
| TTS-0046 heartbeat | 12.0 / 15.8 | same | 1 -> 1 | heartbeats found by score 12 -> 12 of 24 (reported only) | 2 -> 1 |
| TTS-0075 eclipsing pairs | 39.9 / 64.8 | 17.5 / 54.3 | 22 -> 3 | second pairs found 26 -> 29 of 57 | 5 -> 1 |
| TTS-0083 eclipsing pairs | 23.3 / 72.1 | 23.3 / 17.9 | 12 -> 3 | second pairs found 36 -> 41 of 42 | 2 -> 9 |
| TTS-0086 eclipsing pairs | 171.9 / 412.9 | 171.9 / 232.8 | 33 -> 11 | second pairs found 10 -> 16 of 42 | 5 -> 5 |

- **No planted planet was lost to `G1_mirror`.** Two planted planets failed it as well (TTS-0078 TIC 233580734 at
  0.643 d, TTS-0082 TIC 236763219 at 0.563 d), both on A/F stars whose own wave is strong at that period, and both
  had already failed flatness (and one the secondary check) under v8. A planet that shares its period with a stronger
  wave on its star would be failed by this test; none that passed v8 was.
- **False alarms never rose**; they fell in all three eclipsing-pair searches. Cutoffs fell in three of seven (plus
  TTS-0096), most in TTS-0083 (72.1 -> 17.9) and TTS-0086 (412.9 -> 232.8).
- **Real signals that changed.** TTS-0075: four rows on TIC 309658221 (0.31-0.38 d) no longer pass; they are about as
  strong upside down (for example 0.370 d: 84.4 right way up, 122.9 upside down), the pattern of a pulsating star.
  TTS-0083: seven new rows pass because its cutoff fell (TIC 307084982 1.752 d, 309257814 0.907 d, 38586438 14.457 d,
  319558164 16.597 d, 393491149 0.471 d, 287328866 0.481 d, 308307606 9.885 d); they are leads for that search to
  recheck, not results. TTS-0046: one real brightening signal no longer passes.
- Errors (no light curve, stored search errors): TTS-0075 34, TTS-0083 14, TTS-0086 22 stars, the same under v8 and v9.

Adopt rule: met (no planted planet lost to `G1_mirror`, false alarms not up, cutoffs fall). Next: the deep scorecard.

## Deep scorecard, first try (2 Dec 2026, Transit Trials run 46906294183)

27 of 28 lines the same as 0.5 (run 46835812544); one worse: young-star planets passing every gate 4 -> 3. The one
lost is TOI-451 c (TIC 257605131, 1.859 d, all-data score 18.4): its mirror value was 12.8, over half its own score,
so it failed only `G1_mirror`. TOI-1726.02's all-data row also failed it (52.6 / 29.4), but its per-season row passes.
Why: these young, fast-spinning stars are cleaned with the notch cleaner, which leaves small bumps right beside each
real dip. Turned the other way up, those bumps become small dips at exactly the planet's period, so the planet's own
dips lend the mirror light curve strength at that period. A pulsation wave does not need this: its other-way-up
troughs sit half a cycle away from its own troughs. Per the rule, no PR was opened. Derek chose (2 Dec 19:50Z) to
refine and re-test.

## Refinement, 2 Dec 2026 ~20:00Z (written before any re-run; `motivated_by: TOI-451 c`)

**Change:** before measuring `mirror_sde`, the other-way-up light curve has the signal's own dips left out: every
point within one dip length of a dip centre (`periodic.mask_transits`, width 1.0, the same mask the search already
uses to remove a found signal), using the vetted period, mid-time and length. Signals an earlier search pass removed
(`masked`) are left out too, as they are in the right-way-up light curve. Real and upside-down signals alike.

| Setting | Value | Why |
| --- | --- | --- |
| Width | 1.0 dip length either side of the centre | the search's existing mask for a found signal; not tuned to any star |
| Ratio, floor, period match | unchanged (0.5, 7, 3 steps) | one change only |

Expected: a wave still fails, because its other-way-up troughs are half a cycle from the masked stretch; a dip's
cleaning bumps no longer count. TOI-451 c is then a signal whose result was changed by a rule decided after seeing it,
and is reported under both rules.

**Re-checks, in order, all on the final code:** the fail-on-purpose tests (plus a new one: a dip with cleaning-style
bumps beside it passes); TTS-0096 again; the locked grade again on the same seven searches (the same adopt rule; these
samples have now been seen once, so this is a re-check, not a fresh hold-out); the Transit Trials scorecard companions
re-measured; then the deep scorecard. Nothing may get worse against 0.5.

Build note (before any re-run of TTS-0096, the grade or the scorecard): removing the signal's own stretch from every
cycle shifts the light curve's level, which raised the box search's background at every period and made a smooth
wave look weaker the other way up (the fail-on-purpose wave test caught it: 107 -> 28). The mirror light curve is
therefore put back at level 1 (divided by its median) after the dips are left out; the wave then scores 95-108 and
fails as before. Development check on the 17 young-star and must-pass planets of the scorecard list (local, not the
scorecard): TOI-451 c 12.8 -> 8.8 (passes, limit 9.2), TOI-1726.02 29.4 -> 0.0, no planet that passed before fails.
A known limit: cleaning bumps reaching further than one dip length from the centre are not left out.

## Refinement, second try (2 Dec 2026 ~21:30Z; written before the re-runs below; Derek chose it 22:08Z)

**The first refinement failed its first check and was dropped.** Leaving one dip length either side out of the
mirror light curve takes about 40% of each cycle out of a pulsation wave whose "dips" are wide (TIC 55293484: 3.3 h
dips in a 16.6 h cycle). On TTS-0096 the upside-down copy of that star then passed the mirror test, the all-data
cutoff went back to 33.3, false alarms back to 2 and planted planets found back to 16 of 20: no better than v8. The
grade was stopped after its first three searches; those numbers are not used. Also learned: on TOI-451 c the drop
from 12.8 to 8.8 came mostly from that same side effect (fewer points shift the light curve's level), not from
removing the bumps, so that result does not support it.

**What the mirror light curve of TOI-451 c actually shows:** folded at 1.859 d, the other-way-up light curve has
dips 2-4 h either side of the planet's own dip (the planet's dip itself appears as a bump). The star is cleaned with
the notch cleaner, which fits each point's baseline to points up to `NOTCH_WIN` x D0 (2 x 2.9 h) away, so a real dip
pulls the baseline down beside itself and leaves bumps there. The two stars in TTS-0096 with waves are cleaned with
the running median, not the notch cleaner.

**Change:** only when the light curve was cleaned with the notch cleaner, mirror boxes whose centre is within
`NOTCH_WIN x D0 + half the dip length` of the signal's own dips (folded at each trial period) are not tried. The light
curve itself is not changed. The reach is the cleaner's own setting, not tuned. Everything else as before. Light
curves cleaned any other way give exactly the first-try values.

Known limit: a wave on a notch-cleaned star whose half-cycle is shorter than that reach can't be judged by the mirror
test (its other-way-up troughs are skipped); such a signal then passes `G1_mirror` as under v8.

Development checks (not evidence): the fail-on-purpose tests (new: a mirror dip 3.6 h from the own dip counts without
the rule and drops out with it; one half a cycle away still counts); the 17 young-star and must-pass planets locally:
TOI-451 c mirror 12.8 -> -0.9 (passes), TOI-1726.02 all-data 29.4 -> -0.8, no planet that passed before fails.

**Re-checks on this code:** TTS-0096 again, the locked grade again on the same seven searches (a re-check now, not a
fresh hold-out), the scorecard companions re-measured, then the deep scorecard. Same adopt rule.

### Re-check results on the refined code (2 Dec 22:10Z - 3 Dec 01:50Z)

Files: project folder `diplo-0-6/tts-0096-v2/` and `grade-v2/`.

- **TTS-0096:** identical to the first try (all-data cutoff 33.31 -> 14.86, false alarms at the frozen cutoffs 2 -> 0,
  planted planets found 16 -> 19 of 20, passing 8 -> 9; no planted planet fails `G1_mirror`). Its stars are not
  notch-cleaned, so this was expected.
- **Locked grade (same seven searches):** every cutoff, planted-signal count and real-signal count is the same as on
  the first try. Two upside-down signals on notch-cleaned stars no longer fail the mirror test and now count as false
  alarms: TTS-0075 TIC 30313682 at 2.365 d (all-data score 28.2; mirror 55.9 -> 0.4) and TTS-0086 TIC 229585356 at
  0.699 d (19.7; mirror 15.6 -> 0.0). False alarms at the frozen cutoffs, v8 -> v9: TTS-0075 22 -> 4 (first try 3),
  TTS-0086 33 -> 12 (first try 11), the rest unchanged. Still far below v8, so the adopt rule is met: no planted planet
  lost to `G1_mirror`, false alarms not up against v8, cutoffs fall in the same searches. The cost of the refinement is
  those two signals: on a notch-cleaned star, the skipped reach (`NOTCH_WIN x D0`, 15.0 h and 11.6 h on these two stars) covers much
  of a short cycle, the known limit above.

### Deep scorecard on the refined code (Transit Trials run 47017775280, 3 Dec 2026)

28 of 28 lines the same as 0.5 (run 46835812544), with `periodic_gates_v9` and the re-measured mirror values in the
stored rows. Young-star planets passing every gate: 4, the same as 0.5 (TOI-451 c passes again: its all-data row's
mirror value is now below the limit). Not measured: 0. Fast tier with v9: all 14 lines the same.

TOI-451 c under both rules (it prompted the refinement, so its pass is not evidence for the change): first rule
mirror 12.8 against a limit of 9.2, fails `G1_mirror`; refined rule about 0 (the bumps beside its dips are skipped),
passes.

**Adopted** as `periodic_gates_v9` (registered 3 Dec 2026) with configs `quick@4` / `full@4`; `quick@3` / `full@3`
keep v8 and give exactly the 0.4/0.5 results.
