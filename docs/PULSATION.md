# Pulsating-star fix (DIPLO 0.2; designed and built 30 Nov 2026, deep scorecard still to run)

The first science change built in DIPLO itself. One change, measured with the deep scorecard; nothing may get
worse.

## The problem, in plain words

Some stars (mostly hot A and F stars) breathe in and out: their brightness rises and falls in smooth waves,
often several waves at once, each with its own steady rhythm. The search looks for small box-shaped dips. Two
things then go wrong:

1. **The upside-down check gets fooled.** The cutoff for "a real signal" is set by searching the same stars
   with the light curve flipped upside down. A smooth wave looks the same either way up, so a pulsating star
   produces huge scores upside down too, and the cutoff for the whole sample jumps (TTS-0086: 412.9 instead of
   about 72; heartbeat stars: 470-1280). Every real signal in that sample then has to beat a pulsator.
2. **The "flat outside the dips" test rejects real dips** on these stars, because the light between dips is
   not flat (TTS-0078: 39 of 68 new signals and 7 of 9 found-but-rejected planted planets failed it; 1-2 Earth
   radius planted planets 0 of 14 passed).

Seen in three hunts: TTS-0078 (A/F stars), TTS-0086 (doubly eclipsing stars), the heartbeat-star search. The
TTS-0091 note (multiples of a known short-period variable reported as new signals) is the same family.

## The fix: remove the steady waves before searching ("pre-whitening")

Before the box search, find the strongest steady wave in the light curve, fit a sine wave at that rhythm, and
subtract it; repeat until no wave stands out from the noise. This is the standard first step in the study of
pulsating stars. It goes in `periodic.prep` (`periodic.prewhiten`), first, right after the light curve is put
into 15-minute bins, so every step that uses `prep` (the search, the upside-down check, planted planets, the
vetting tests) gets it. It runs before the spot-pattern removal: that step fits one wave shape per 7-day stretch
and can't follow several waves at once (on a simulated star with three waves it took the strongest as a "spin"
and left the rest as a mess that hid a planted dip). It is switched on by the periodic cutoff file
(`prewhiten:` in `periodic_gates_v8`); every older file leaves it off, so `quick@1` and `full@1` are unchanged.

| Setting | Value | Why this value (chosen before looking at any result) |
| --- | --- | --- |
| Which stars | only when the strongest wave is at least 4 times the noise in the periodogram (the usual "S/N 4" rule of thumb in pulsation work, Breger et al. 1993) | quiet stars are left exactly as today, so most scorecard stars cannot move |
| Rhythms searched | 0.33 to 48 cycles per day (periods of 30 minutes to 3 days) | slower changes are already removed by the running median; 48 c/d is the limit of 15-minute bins |
| How many waves | up to 20 per stretch | gamma Doradus and delta Scuti stars usually show a handful to a few dozen |
| Stretch | each 27-day stretch (about one TESS sector) on its own; stretches with under 5 days of data are left alone | the waves' strength drifts over years, as spots do |
| Close waves | a wave closer than 1.5 / (stretch length) to one already fitted is not fitted again (Loumos & Deeming 1978) | two waves that close can't be told apart; fitting both made the fit swing and left leftovers |
| Exact rhythm | each wave's rhythm is polished on a 50x finer grid before fitting | a slightly wrong rhythm leaves a neighbour peak behind, which the next round then fits |
| Same for upside-down | yes: the flux is flipped first, then the same steps run | the AGENTS.md rule that real and upside-down data are treated identically |

### Keeping a real dip safe
A row of box-shaped dips also makes a peak in the periodogram, at the orbit's rhythm and its multiples. Two
guards, decided now:

- **Shape guard.** Before a wave is removed, the light curve is folded at that rhythm. If the fold is a narrow
  dip, or a narrow bump (the same thing upside down), rather than a smooth wave, the wave is left alone and
  pre-whitening stops for that stretch (the same test the spot-pattern removal already uses, `remove_rotation`:
  under 30% of the fold in its lower, or upper, half).
- **Vetting sees the dip refitted.** When a signal is found, the vetting tests re-clean the light curve with
  that signal's dips masked out of the wave fit (the existing `mask=` route in `prep`), so the waves are fitted
  to the light between dips only.

## How it is measured (before any number is looked at)

1. **A test that fails on purpose** (`tests/test_pulsation.py`, 6 tests; 4 fail with pre-whitening switched
   off): a planted 0.03% dip on a simulated F star with three waves (0.2%, 0.11%, 0.06%) is lost without the
   fix (search score 8.7, not among the top peaks) and is the strongest peak with it (score 192; on the same star
   without waves, 240), with 98% of its depth kept; a quiet star's light curve is exactly unchanged; a row of
   0.1% dips is never removed (shape guard); the upside-down run removes the same waves; dips masked for vetting
   stay out of the wave fit; files up to periodic_gates_v7 leave it off.
2. **The deep scorecard**, before and after, star for star: known TOIs kept, planted planets found, false alarms
   upside down, the settled-TOI answer key. Never get worse.
3. **The pulsator check** (new scorecard line, recorded first with the old code): the stars of TTS-0078 and
   TTS-0086 that set or raised their upside-down cutoffs, searched real and upside down with planted planets,
   with and without the fix. This line is added to the scorecard with its first value before the fix is
   switched on, and its stars are chosen by a rule (every star whose upside-down score set its sample's cutoff),
   not by hand.

No setting in the table above is changed after these numbers are seen. If the fix fails the scorecard, the
change does not ship in 0.2 and a new design goes to Derek.

## What it changes

- A new frozen cutoff file, `periodic_gates_v8.yaml`, holding the settings above (made and registered the usual
  way), and new shipped configs `quick_v2.yaml` / `full_v2.yaml` that name it. `quick@1` and `full@1` stay and
  give exactly the 0.1 results.
- Reports say whether waves were removed, how many, and the strongest rhythm (in `prep`'s info, as the spot
  removal does today).
- Rules for working in DIPLO first: once Transit Trials runs on the DIPLO pin, science changes are built in
  DIPLO (with the deep scorecard run from Transit Trials against the new DIPLO version). AGENTS.md is updated to
  say so in the same pull request.

## Out of scope
Heartbeat-shaped searches, Kepler data, and changing the flatness test itself (that is 0.3).
