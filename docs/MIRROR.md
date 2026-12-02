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
