"""DIPLO's command: check one TESS star for a transiting-planet signal and write a plain report.

    diplo                                 what DIPLO is and where to start (instant)
    diplo suggest                         starting stars with known answers
    diplo guide                           the guide for AI helpers (AGENTS.md, shipped in the package)
    diplo TIC259377017                    search the star, then test what it finds (TOI-270: a known planet
                                          system; expect P = 5.66 d, every test within its cutoff)
    diplo TIC229738635                    a Sun-like star with no known planet (expect tests outside their cutoffs)
    diplo TIC259377017 --period 5.66051   test a signal that is already known (period in days)
    diplo TIC259377017 --config full      add TRICERATOPS (up to an hour); the command line runs `quick` by default
    diplo TIC259377017 --brief            no plain-language explanation under each step
    diplo TIC259377017 --quiet            no progress bar (for log files)
    diplo check                           is this computer ready for the default config? (about 30 s, runs no tests)
    diplo check --config full             ... for that config (a run also checks the local part first, in a second)
    diplo check --local                   only this computer (imports, setup, folders), not the outside archives
    diplo TIC259377017 --config mine.yaml a run described by your own config file (docs/CONFIG.md): which steps,
                                          which frozen cutoff files, which rules (for a tier) and which reports

Reports are neutral by default (DIPLO 0.2, Derek, 30 Nov 2026): what was measured, against which frozen cutoff,
and what could not be measured, with no verdict. A config (`--config`, transit/config.py; default `full`) says what
runs and may name a rule file (transit/ruleset.py) that adds a tier. DIPLO ships no rules of its own; the Transit
Trials project's rules (gauntlet.yaml) are described below. The measurements and cutoffs are the same whatever
the rules; only the headline and wording change.

In plain words: this runs the project's own chain on one star, in the order a signal flows through it,
with the same frozen cutoffs (docs/TOOLKIT.md, docs/STANDALONE.md):

1. data      the star's TESS light curves and catalogue numbers (an outage or missing data stops the run
             and is reported as *not measured*);
2. search    the repeating-dip search on the light curve AND on the same light curve turned upside down.
             The upside-down run sets this star's detection cutoff (never below the frozen one): a real dip
             must beat anything noise produces when the star is flipped (pipeline.null_cutoffs);
3. quick     the cheap gates (odd/even, second dip, seasons, size, duration, ...). Whether the signal is
   tests   already known (TOI, CTOI, NASA detections, published lists) is reported, never used to drop it;
4. deep      pixels, star density, shape, LEO-Vetter, Gaia flags, held-out check, ...; TRICERATOPS on every
   tests   signal not already ruled out (pipeline.deep_periodic);
5. report    the automatic tier, the signal, every test, plots, results.json, case.yaml, provenance.json.

The Transit Trials project's gauntlet rules (its rules/gauntlet.yaml; proposed in the DIPLO plan, 28 Nov 2026), strictest first:
- Ruled out: a quick test (other than the search strength) or a deep test that can rule a signal out fails.
- Strong candidate: every such test passes and the TRICERATOPS mean FPP over 5 or more runs is under the
  frozen line (validate_below, 1.5%).
- Vetted: every such test passes; the FPP is not under the line (or was not run).
- Weak candidate: nothing fails, but at least one test that can rule a signal out was not measured.
- Unconfirmed signal: a dip that clears the cutoff, but most of the deep tests could not run, or one that
  does not clear this star's upside-down cutoff. With --period such a dip still gets the deep tests (not
  TRICERATOPS), so a failed deep test can rule it out, but nothing lifts it above Unconfirmed signal.
Never "validated", never a planet: the tier is a candidate's standing on these tests only.
"""
import argparse, dataclasses, datetime, hashlib, re, json, os, platform, sys, time

import numpy as np

from . import __version__
from .outcome import Check, PASS, FAIL, UNMEASURED, INFO, jsonable
from .report import PLAIN
from .paths import CAL_DIR, cal_path
from . import progress as _progress

PERIODIC_GATES, DEEP = ('periodic_gates', 10), 'deep_tests_v12.yaml'   # what the newest shipped quick and full configs name
# What every report and provenance.json says about crediting the result (CITATION.cff in the DIPLO repository).
CITE = (f'Made with DIPLO {__version__} (Gathright, https://github.com/derek/diplo; how to cite: CITATION.cff there). '
        'Please also credit what DIPLO relies on: TESS data from MAST, Gaia (ESA), TRICERATOPS (Giacalone et al. 2021) '
        'and LEO-Vetter (Kunimoto et al. 2025).')
# The command line starts with the quick config (Derek, 5 Dec 2026: "We absolutely shouldn't run TRICERATOPS in this
# context by default"): a first hunt takes minutes, and TRICERATOPS is offered when a signal survives. Python
# callers of run() and the shipped configs are unchanged (config.DEFAULT is still 'full'), so project runs that
# name their config give the same results.
COMMAND_DEFAULT = 'quick'
SDE_FLOOR = 8.0            # peaks below this are not vetted (same floor as the project's searches, TTS-0061)
MATCH_TOL = 0.01           # --period matches a found signal within 1%
FPP_LINE_WORDS = 'assumes the dip is real and a typical target'
EARTH_PER_SUN = 109.1
OUTCOME_WORDS = {False: {PASS: 'within the cutoff', FAIL: 'outside the cutoff', UNMEASURED: 'not measured', INFO: 'info'},
                 True: {PASS: 'pass', FAIL: 'fail', UNMEASURED: 'not measured', INFO: 'info'}}   # True: with rules


def neutral_summary(checks):
    """Counts of tests within / outside their cutoffs and not measured, plus one plain line. No verdict."""
    judged = [c for c in checks if c.outcome != INFO and c.test != 'search.sde']
    out = [c for c in judged if c.outcome == FAIL]
    unm = [c for c in judged if c.outcome == UNMEASURED]
    n_in = sum(c.outcome == PASS for c in judged)
    bits = [f'{n_in} test{"s" if n_in != 1 else ""} within {"their cutoffs" if n_in != 1 else "its cutoff"}']
    if out:
        bits.append(f'{len(out)} outside ({plain_list([_progress._plain(c.test) for c in out])})')
    if unm:
        bits.append(f'{len(unm)} not measured ({plain_list([_progress._plain(c.test) for c in unm])})')
    return dict(within=n_in, outside=len(out), not_measured=len(unm), info=sum(c.outcome == INFO for c in checks),
                line=', '.join(bits))


def _novelty(gid):
    return gid.startswith('G0b')


def _cheap_checks(row):
    """Quick-test outcomes as Checks. The 'already known?' gates become information: DIPLO tests a known
    signal like any other and only says that it is known."""
    from . import record
    out = []
    for gid, o, v, c in row.get('outcomes', []):
        test = record.PERIODIC_TEST.get(gid, gid)
        val = v if isinstance(v, (int, float)) and not isinstance(v, bool) else None
        if _novelty(gid):
            known = o == FAIL
            out.append(Check(test, INFO, val, str(c), 'already known: matches a catalogued signal' if known
                             else ('not in the catalogues checked' if o == PASS else 'catalogue check not measured')))
        else:
            out.append(Check(test, o, val, str(c), ''))
    return out


def plain(test):
    """The plain-language name of a test id (the id itself if it has none)."""
    return PLAIN.get(test, (test,))[0]


def plain_list(tests):
    n = [plain(t) for t in tests]
    return n[0] if len(n) == 1 else (', '.join(n[:-1]) + ' and ' + n[-1] if n else '')


def tier(cheap, deep, above_cut, deep_cal, rules):
    """(tier key, one-line reason) from the quick and deep Checks, by a loaded rule file (ruleset.load)."""
    return rules.apply(cheap, deep, above_cut, deep_cal)


def _size_earth(V, det):
    R = ((det or {}).get('star') or {}).get('R')
    k = ((det or {}).get('fit') or {}).get('k')
    if R is None or not np.isfinite(R):
        return None
    if k is not None and np.isfinite(k):
        return float(k * R * EARTH_PER_SUN)
    d = V.get('depth')
    return float(np.sqrt(d) * R * EARTH_PER_SUN) if d and d > 0 else None


def _chart_data(folder, t, f, V):
    """Small CSV files for interactive charts (an AI helper or a web page can draw them; DIPLO 6 Dec 2026):
    lightcurve.csv, the whole light curve in 30-minute bins, and dip.csv, every point within three dip lengths of
    mid-dip, folded on the period. Information only: nothing reads them back. Returns the file names written."""
    P, t0, D = V['P'], V['t0'], V['dur_h'] / 24
    ok = np.isfinite(t) & np.isfinite(f)
    t, f = np.asarray(t)[ok], np.asarray(f)[ok]
    if t.size == 0:
        return []
    out = []
    k = np.floor((t - t.min()) / (30 / 1440)).astype(int)
    keys, inv = np.unique(k, return_inverse=True)
    n = np.bincount(inv)
    bt, bf = np.bincount(inv, t) / n, np.bincount(inv, f) / n
    with open(os.path.join(folder, 'lightcurve.csv'), 'w') as fh:
        fh.write('time_btjd,brightness,points\n')
        fh.writelines(f'{a:.5f},{b:.6f},{c}\n' for a, b, c in zip(bt, bf, n))
    out.append('lightcurve.csv')
    x = (((t - t0) / P + 0.5) % 1 - 0.5) * P
    m = np.abs(x) < 3 * D
    if m.any():
        with open(os.path.join(folder, 'dip.csv'), 'w') as fh:
            fh.write('hours_from_mid_dip,brightness,dip_number\n')
            fh.writelines(f'{a:.4f},{b:.6f},{c}\n' for a, b, c in
                          zip(x[m] * 24, f[m], np.round((t[m] - t0) / P).astype(int)))
        out.append('dip.csv')
    return out


def _plots(folder, t, f, V):
    """lightcurve.png (every measurement, dips marked), fold.png (the dip, folded on its period) and odd_even.png.
    Returns the file names written."""
    try:
        import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
    except Exception:
        return []
    P, t0, D = V['P'], V['t0'], V['dur_h'] / 24
    x = (((t - t0) / P + 0.5) % 1 - 0.5) * P
    m = np.abs(x) < 3 * D
    out = []
    ok = np.isfinite(t) & np.isfinite(f)
    if ok.sum() > 10:
        fig, ax = plt.subplots(figsize=(7, 2.8))
        ax.plot(t[ok], f[ok], '.', ms=0.8, color='0.6')
        ax.plot(t[ok & (np.abs(x) < D / 2)], f[ok & (np.abs(x) < D / 2)], '.', ms=1.5, color='#e0892f')
        ax.set_xlabel('time (days, TESS clock)'); ax.set_ylabel('relative brightness')
        ax.set_title('Every measurement; orange: during a dip'); fig.tight_layout()
        fig.savefig(os.path.join(folder, 'lightcurve.png'), dpi=130); plt.close(fig); out.append('lightcurve.png')

    def binned(xx, yy, n=60):
        e = np.linspace(xx.min(), xx.max(), n + 1); i = np.digitize(xx, e) - 1
        c = np.array([np.nanmedian(yy[i == j]) if np.any(i == j) else np.nan for j in range(n)])
        return 0.5 * (e[1:] + e[:-1]), c
    if m.sum() > 10:
        fig, ax = plt.subplots(figsize=(7, 3.4))
        ax.plot(x[m] * 24, f[m], '.', ms=1.5, color='0.65')
        bx, by = binned(x[m] * 24, f[m]); ax.plot(bx, by, '-', color='#e0892f', lw=2)
        ax.set_xlabel('hours from mid-dip'); ax.set_ylabel('relative brightness')
        ax.set_title(f'Folded on {P:.4f} days'); fig.tight_layout(); fig.savefig(os.path.join(folder, 'fold.png'), dpi=130)
        plt.close(fig); out.append('fold.png')
        ep = np.round((t - t0) / P).astype(int)
        fig, axs = plt.subplots(1, 2, figsize=(7, 3), sharey=True)
        for ax, par, name in ((axs[0], 1, 'odd dips'), (axs[1], 0, 'even dips')):
            mm = m & (ep % 2 == par)
            if mm.sum() > 10:
                ax.plot(x[mm] * 24, f[mm], '.', ms=1.5, color='0.65')
                bx, by = binned(x[mm] * 24, f[mm], 40); ax.plot(bx, by, '-', color='#23395b', lw=2)
            ax.axhline(1 - V.get('depth', 0), color='#e0892f', lw=1, ls=':')
            ax.set_title(name); ax.set_xlabel('hours from mid-dip')
        axs[0].set_ylabel('relative brightness'); fig.tight_layout()
        fig.savefig(os.path.join(folder, 'odd_even.png'), dpi=130); plt.close(fig); out.append('odd_even.png')
    return out


def _sha(p):
    with open(p, 'rb') as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def _provenance(folder, argv, fetched, started, config):
    import importlib.metadata as md
    pk = {}
    for n in ('numpy', 'scipy', 'astropy', 'numba', 'batman-package', 'triceratops', 'leo-vetter', 'wotan', 'pandas'):
        try:
            pk[n] = md.version(n)
        except Exception:
            pk[n] = None
    from .record import git_version
    cal = list(config.cutoff_files.values())
    d = dict(tool='diplo', version=__version__, code_version=git_version(), command=' '.join(['diplo'] + list(argv)),
             config=config.record(),
             started_utc=started, finished_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
             calibration={c: _sha(cal_path(c)) for c in cal}, calibration_dir=CAL_DIR, lists_fetched_utc=fetched,
             python=platform.python_version(), packages=pk, cite=CITE)
    with open(os.path.join(folder, 'provenance.json'), 'w') as fh:
        json.dump(jsonable(d), fh, indent=1)


def _fmt_row(c, rules=None):
    o = OUTCOME_WORDS[bool(rules)].get(c.outcome, c.outcome)
    v = '' if c.value is None else (f'{c.value:.4g}' if isinstance(c.value, (int, float)) else str(c.value))
    reason = (c.reason or '').replace('|', '/').replace('\n', ' ')
    what = PLAIN.get(c.test, (c.test, ''))
    return f'| {what[0]} | {what[1]} | {o} | {v} | {str(c.cut).replace("|", "/")} | {reason} | `{c.test}` |'


PICTURE_WORDS = {
    'lightcurve.png': 'Every brightness measurement TESS took of this star. The orange points fall during a dip.',
    'fold.png': 'All the dips stacked on top of each other (folded on the period). A planet gives a flat-bottomed or '
                'rounded dip that is the same every time; the orange line is the average.',
    'odd_even.png': 'Odd-numbered dips beside even-numbered dips. If they differ in depth, the dips are probably two '
                    'stars eclipsing each other, not one planet.'}


def _plain_numbers(V, sig):
    """The signal in everyday words: how often, how deep, how long, how big."""
    d, out = V.get('depth'), []
    out.append(f"- **How often:** a dip every {V['P']:.2f} days.")
    if d and d == d and d > 0:
        out.append(f"- **How deep:** the star gets {100 * d:.2g}% dimmer (about 1 part in {1 / d:,.0f}).")
    out.append(f"- **How long:** each dip lasts about {V['dur_h']:.1f} hours.")
    if V.get('ntr'):
        out.append(f"- **How many seen:** {V['ntr']} dips in the TESS data.")
    if sig.get('size_earth'):
        e = sig['size_earth']
        like = ('about Earth-sized' if e < 1.5 else 'between Earth and Neptune in size' if e < 3.5 else
                'about Neptune-sized' if e < 6 else 'between Neptune and Jupiter in size' if e < 9 else
                'about Jupiter-sized or bigger')
        out.append(f"- **How big, if it is a planet:** about {e:.1f} times Earth's width ({like}).")
    return out


def _report_body(sig, rules):
    """Everyone first, then astronomers (Derek, 6 Dec 2026): pictures and the signal in plain words at the top,
    every number, cutoff and test id lower down under "For astronomers"."""
    L = []
    known_hits = [c for c in sig['checks'] if (c.test.startswith('novelty.') and (c.reason or '').startswith('already known'))
                  or (c.test == 'known.ffi_tce' and 'already flagged' in (c.reason or ''))]
    if known_hits:
        where = {'novelty.known_object': 'the TOI and CTOI lists', 'novelty.spoc_tce': "NASA's 2-minute detection list (SPOC TCEs)",
                 'known.ffi_tce': "NASA's full-frame detection list (TESS-SPOC)"}
        hits = [where.get(c.test, c.test) for c in known_hits]
        verb = 'holds' if len(hits) == 1 else 'hold'
        L += [f"Not a new find: {' and '.join(hits)} already {verb} a signal at this period (or a simple multiple of it).", '']
    V = sig['vet']
    pics = sig.get('plots', [])
    if pics:
        L += ['## What it looks like', '']
        for p in pics:
            L += [f'![{p}]({p})', '', PICTURE_WORDS.get(p, ''), '']
    L += ['## The signal in plain words', ''] + _plain_numbers(V, sig) + ['']
    if sig.get('_chart_data'):
        L += ['The numbers behind the pictures are in ' + ' and '.join(f'`{c}`' for c in sig['_chart_data'])
              + ', ready for an interactive chart.', '']
    L += ['## What a person should still check', '',
          '- Whether anyone has already written about this star (NASA Exoplanet Archive, ADS, ExoFOP).',
          '- Each dip by eye, and whether the dips line up in time with gaps or jumps in the data.',
          '- A sharper image of the star: TESS pixels are 21 arcseconds wide, so a faint neighbour can hide inside one.',
          ] + (['- The false-positive score again over more runs if it sits near the 1.5% line.'] if sig.get('triceratops') else []) + ['']
    L += ['## For astronomers', '', 'Every number, cutoff and test below is also in `results.json`; ask about any of them.', '',
          '### The signal', '', '| Number | Value |', '| --- | --- |',
          f"| Period | {V['P']:.5f} days |", f"| Dip depth | {1e6 * V.get('depth', float('nan')):.0f} ppm ({100 * V.get('depth', float('nan')):.3g}%) |",
          f"| Dip length | {V['dur_h']:.2f} hours |", f"| Dips seen | {V.get('ntr', '?')} |",
          f"| Search score (SDE) | {V.get('sde') or float('nan'):.1f} ({V.get('search_mode')}); this star's cutoff {sig['cut']:.1f} |"]
    if sig.get('size_earth'):
        L.append(f"| Estimated size | {sig['size_earth']:.1f} Earth radii (from the fitted dip shape and the star's size) |")
    tri = sig.get('triceratops')
    if tri:
        L.append(f"| False-positive score (TRICERATOPS) | {tri} ({FPP_LINE_WORDS}) |")
    L += ['', '### Every test', '', ('Cheapest first. "Not measured" means the data or an archive was missing; it never counts as a pass. '
          '"Info" lines are recorded but cannot change the tier.') if rules else
          ('Cheapest first. Each value is compared with its frozen cutoff. "Not measured" means the data or an archive was '
           'missing; it is never treated as within the cutoff. "Info" lines are recorded with no cutoff.'), '',
          '| Test | What it checks | Outcome | Value | Cutoff | Note | Id |', '| --- | --- | --- | --- | --- | --- | --- |']
    L += [_fmt_row(c, rules) for c in sig['checks']] + ['']
    return L



def _report(folder, tic, sig, others, notes, config):
    """REPORT.md (the plain-english reporter): the result in the first sentence (it may be read aloud), then the
    pictures and the signal in plain words, then every number and test under "For astronomers". Neutral (measurements and cutoffs, no tier) unless the config names rules."""
    if 'plain-english' not in config.reporters:
        return
    rules = config.rules
    L = []
    if sig is None:
        L += [f'# TIC {tic}: no signal to test', '', notes.get('headline', ''), '']
    elif rules:
        words, rec = rules.tier_name(sig['tier']), rules.record()
        L += [f"# TIC {tic}: {words} (automatic tier, {rules.name} rules)", '',
              f"**{words}:** {sig['why']}. This tier comes from the {rules.name} rules (version {rec['version']}, "
              f"{rec['file']}, fingerprint {rec['sha256'][:12]}) applied to DIPLO's automatic "
              'vetting tests only. Other rules can give another tier from the same measurements. Even the best tier means '
              'a candidate, never a confirmed planet, and nothing here is "validated". A person still needs to check the points '
              'under "What a person should still check".', '']
    else:
        V0, ns = sig['vet'], neutral_summary(sig['checks'])
        L += [f"# TIC {tic}: a dip every {V0['P']:.4f} days, measured", '',
              f"**Measured:** {ns['line']}. This report says what DIPLO measured and which frozen cutoff each test was compared "
              'with; it gives no verdict. A dip that stays within every cutoff is still only a signal, never a confirmed planet. '
              'To also get a tier, run again with a config that names a rule file (`rules:` in the config; the Transit '
              'Trials project\'s rules are rules/gauntlet.yaml in its repository).', '']
    if sig is not None:
        L += _report_body(sig, rules)
    else:
        L += ['## For astronomers', '']
    if others:
        L += ['### Other signals the search found', '', '| Period (days) | Score (SDE) | Outcome |', '| --- | --- | --- |']
        L += [f"| {o['P']:.4f} | {o['sde']:.1f} | {o['why']} |" for o in others] + ['']
    rec = config.record()
    L += ['### How this was made', '', f"DIPLO {__version__} (the Transit Trials toolkit), config `{config.label()}` "
          f"({'ships with DIPLO' if config.shipped else 'not a config that ships with DIPLO'}; steps: {', '.join(config.steps)}; "
          f"fingerprint {rec['sha256'][:12]}). TESS sectors used: "
          f"{', '.join(map(str, notes.get('sectors') or [])) or 'none'} (TESS-SPOC and SPOC light curves). Cutoffs: frozen files "
          + ' and '.join(f'`{f}`' for f in config.cutoff_files.values()) + ". Catalogues fetched: "
          + ', '.join(f'{k} {v}' for k, v in (notes.get('fetched') or {}).items()) + '. Every number is in `results.json`; '
          'exact versions and file fingerprints are in `provenance.json`.', '']
    if notes.get('sectors_without'):
        L[-1:] = [f"TESS also observed this star in sectors {', '.join(map(str, notes['sectors_without']))}, which have no "
                  'SPOC or TESS-SPOC light curve; DIPLO does not read those sectors yet.', '']
    L += ['### How to credit this', '', CITE, '']
    if not config.shipped:          # a hand-made config: say so near the top, where it can't be missed
        L[2:2] = [f"*Made with the config `{config.label()}` (fingerprint {rec['sha256'][:12]}), which does not ship with "
                  "DIPLO; DIPLO's own checks have not tested it.*", '']
    with open(os.path.join(folder, 'REPORT.md'), 'w') as fh:
        fh.write('\n'.join(L))


def _case_yaml(folder, tic, sig, today, config):
    """case.yaml, the Transit Trials website's page for a case: only for rules whose tiers carry that site's
    words (site_verdict), as the Transit Trials project's own rules do."""
    import yaml
    from .report import case_yaml
    rules = config.rules
    if 'case-yaml' not in config.reporters or sig is None or not rules.tiers[sig['tier']].get('site_verdict'):
        return
    V = sig['vet']
    nums = [('Period', f"{V['P']:.5f} days", 'results.json'), ('Dip depth', f"{1e6 * V.get('depth', float('nan')):.0f} ppm", 'results.json'),
            ('Dip length', f"{V['dur_h']:.2f} hours", 'results.json')]
    if sig.get('size_earth'):
        nums.append(('Size', f"{sig['size_earth']:.1f} Earth radii", 'results.json'))
    why = sig['why'].replace(' (details in the table below)', '')
    name = rules.tier_name(sig['tier'])
    summary = dict(title=f"{name} (automatic tier): {why}.", plain=why + '.', numbers=nums)
    overall = rules.outcome(sig['tier'])

    def worded(c):                  # a test with no written reason gets its value and cutoff on the website card
        if c.reason or c.value is None:
            return c
        v = f'{c.value:.4g}' if isinstance(c.value, (int, float)) else str(c.value)
        return dataclasses.replace(c, reason=f'{plain(c.test)}: {v} (cutoff {c.cut})')
    d = case_yaml(tic, 'periodic', [worded(c) for c in sig['checks']], summary, f'diplo-{__version__}', today, overall)
    d['verdict'] = rules.tiers[sig['tier']]['site_verdict']
    d['status_line'] = f"{name} on DIPLO's automatic tests. Not confirmed, not validated, not submitted anywhere."
    d['history'] = [dict(date=today, verdict=d['verdict'], why=f'DIPLO {__version__} automatic tier: {why}.')]
    d['versions'] = [dict(version='1.0', date=today, verdict=d['verdict'], pipeline='v' + re.match(r'\d+\.\d+(\.\d+)?', __version__).group(0),   # DIPLO's own version, not a Transit Trials release
                          why='First automatic run.')]
    # number (TTC-NNNN) and code_name belong to the Transit Trials site: python3 site/tools/new_case_ids.py adds them
    # when a case joins it. Everything else here already matches site/case.schema.json.
    with open(os.path.join(folder, 'case.yaml'), 'w') as fh:
        yaml.safe_dump(d, fh, sort_keys=False, allow_unicode=True, width=110)


def run(tic, period=None, out=None, config=None, log=print, argv=(), progress=None):
    """Run DIPLO on one star; returns the result dict also written to results.json.

    config: a shipped config name ('quick', 'full', 'full@1'), a config file's path or a loaded Config (default
    'full'). It says which steps run, which frozen cutoff files they use, the rules for a tier (none: a neutral
    report) and the reporters. progress: an optional progress.Progress (display only; it never changes a result)."""
    from . import config as _config
    if not isinstance(config, _config.Config):
        config = _config.load(config or _config.DEFAULT)
    rules, quick = config.rules, not config.triceratops
    import yaml, gates
    from . import data, known, pipeline, periodic
    started = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
    tic = int(tic)
    folder = out or f'diplo-TIC{tic}'
    os.makedirs(folder, exist_ok=True)
    cal = gates.load(*config.periodic_cutoffs)
    with open(cal_path(config.deep_cutoffs)) as fh:
        dcal = yaml.safe_load(fh)
    res = dict(tic=tic, diplo_version=__version__, period_asked=period, config=config.record())
    clock = time.time()
    shown = progress is not None and progress.enabled

    def say(msg):                       # the plain step messages, when the result lines are not on screen
        if not shown:
            log(msg)
    try:
        say(f'TIC {tic}: downloading light curves and star data'); L = data.load(tic); st = data.star(tic)
    except data.Unavailable as e:
        res.update(result='not measured', why=f'no data: {e}')
        notes = dict(headline=f'Not measured: the light curve or the star\'s catalogue data could not be fetched ({e}). '
                              'This is not a result about the star; try again later.')
        _report(folder, tic, None, [], notes, config); _dump(folder, res); _provenance(folder, argv, {}, started, config)
        return res
    try:
        kn = known.for_star(tic); fetched = known.fetched()
    except Exception as e:      # the lists could not be read: novelty is not measured, the tests still run
        kn, fetched = dict(tce_periods=[], known_periods=[]), {'lists': f'not measured ({type(e).__name__})'}
    say('searching the light curve, and the same light curve upside down')
    sectors = sorted(set(int(x) for x in L['s']))
    if progress is not None:
        progress.header(_header(tic, sectors, st))
        progress.done('download', text=f"{len(sectors)} TESS sector{'s' if len(sectors) != 1 else ''} of light curves; star data found")
    try:
        without = sorted(set(int(x) for x in data.lc.sectors_observed(int(tic))) - set(sectors))
    except Exception:               # the sector list could not be read: say nothing rather than guess
        without = []
    res.update(sectors_without_light_curve=without)
    res.update(sectors=sectors, source='TESS-SPOC and SPOC light curves (QLP-only stars are not covered yet)')
    rec = pipeline.search_star(tic); _step(progress, 'search')
    inv = pipeline.search_star(tic, invert=True)
    top_peaks = [dict(P=p['P'], sde=p['sde'], why=f"search peak ({p['mode']} score), below the level worth vetting ({SDE_FLOOR:g})")
                 for p in sorted(rec.get('peaks', []), key=lambda p: -p['sde'])[:5]]
    rows = pipeline.triage_star(rec, cal, sde_floor=SDE_FLOOR, kn=kn)
    inv_rows = pipeline.triage_star(inv, cal, invert=True, sde_floor=SDE_FLOOR)
    cuts, null_pass = pipeline.null_cutoffs([inv_rows], cal)
    cands = pipeline.candidate_rows(rows)
    if progress is not None:
        progress.done('search_null', text="chance level for this star: search score " + ', '.join(
            f'{v:.1f} ({k})' for k, v in sorted(cuts.items())) + ', from its upside-down light curve', outcome=INFO)
    res.update(cutoffs=cuts, null_signals_passing_other_gates=len(null_pass), seconds_search=round(time.time() - clock))
    if period:
        match = [r for r in cands if abs(r['vet']['P'] / period - 1) < MATCH_TOL]
        if not match:
            best = sorted(cands, key=lambda r: -(r['vet'].get('sde') or 0))[:5]
            notes = dict(headline=f'Not found: the search does not find a repeating dip within 1% of {period} days in the TESS light '
                                  f"curves it could fetch (sectors {', '.join(map(str, sectors))}), so there is nothing to test. "
                                  'That is not evidence against the signal: with few sectors a long-period signal may show only one or two '
                                  'dips, and stars with light curves only from other pipelines (QLP) are not covered yet. '
                                  'The strongest signals the search did find are listed below.', fetched=fetched, sectors=sectors, sectors_without=without)
            others = [dict(P=r['vet']['P'], sde=r['vet'].get('sde') or 0, why='not the period asked for') for r in best] or top_peaks
            res.update(result='not found', others=others)
            _show(progress, 'search', INFO, f'no repeating dip within 1% of {period} d in these sectors: nothing to test')
            _report(folder, tic, None, others, notes, config); _dump(folder, res); _provenance(folder, argv, fetched, started, config)
            return res
        cands = match
    def strength(r):
        mode = r['vet'].get('search_mode')
        return (r['vet'].get('sde') or 0) / max(cuts.get(mode, 1e9), 1e-9)
    cands = sorted(cands, key=strength, reverse=True)
    if not cands:
        notes = dict(headline=f"No signal: the search found no repeating dip strong enough to test in sectors {', '.join(map(str, sectors))}.",
                     fetched=fetched, sectors=sectors, sectors_without=without)
        _show(progress, 'search', INFO, 'no repeating dip strong enough to test')
        res.update(result='no signal'); _report(folder, tic, None, top_peaks, notes, config); _dump(folder, res)
        _provenance(folder, argv, fetched, started, config)
        return res
    t, f, sd, _ = periodic.prep(L, star=st)
    lead, others, sigs = None, [], []
    for i, r in enumerate(cands):
        V = r['vet']; mode = V.get('search_mode')
        cheap = _cheap_checks(r)
        above = (V.get('sde') or 0) > cuts.get(mode, 1e9)
        sig = dict(vet=V, cut=cuts.get(mode, float('nan')), above_cut=above)
        deep, det = None, None
        cheap_ok = all(c.outcome == PASS for c in cheap if c.outcome != INFO and c.test != 'search.sde')
        if i == 0 and progress is not None:
            words = (f"dip every {V['P']:.4f} d, {1e6 * (V.get('depth') or 0):.0f} ppm deep, "
                     f"score {V.get('sde') or 0:.1f} vs chance level {cuts.get(mode, float('nan')):.1f}")
            if above:
                _show(progress, 'search', PASS, words)
            else:
                _show(progress, 'search', UNMEASURED, words + ": not above this star's chance level")
            progress.done('quick', checks=[c for c in cheap if c.test != 'search.sde'])
        # A signal below this star's cutoff still gets the deep tests when the user named its period (one may rule it
        # out), but never TRICERATOPS and never a tier above Unconfirmed signal.
        if i == 0 and cheap_ok and (above or period) and config.deep:
            fpp = not quick and above
            say(f"P = {V['P']:.4f} d passes the quick tests; running the deep tests"
                + (' and TRICERATOPS (this can take up to an hour)' if fpp else ''))
            if progress is not None:
                progress.plan(_progress.DEEP + (['triceratops'] if fpp else []))
            deep, det = pipeline.deep_periodic(tic, V, dcal, run_triceratops='survivors' if fpp else False, L=L, st=st,
                                               progress=progress.done if progress is not None else None)
            sig['details'] = det
        key, why = tier(cheap, deep, above, dcal, rules) if rules else (None, None)   # neutral: no tier at all
        sig.update(tier=key, why=why, checks=cheap + (deep or []), size_earth=_size_earth(V, det))
        tri = next((c for c in (deep or []) if c.test == 'fpp.triceratops'), None)
        if tri is not None and tri.value is not None:
            n = len((tri.extra or {}).get('runs') or [])
            sig['triceratops'] = f"FPP {100 * tri.value:.2g}% ({tri.reason}; {n} runs)"
        if i == 0:
            lead = sig
            sig['plots'] = _plots(folder, t, f, V)
            sig['_chart_data'] = _chart_data(folder, t, f, V)
        else:
            others.append(dict(P=V['P'], sde=V.get('sde') or 0, why=f'{rules.tier_name(key)} on the quick tests: {why}' if rules
                               else 'quick tests: ' + neutral_summary(cheap)['line']))
        sigs.append(sig)
    _report(folder, tic, lead, others, dict(fetched=fetched, sectors=sectors, sectors_without=without), config)
    if rules:
        res.update(result=rules.tier_name(lead['tier']), tier=lead['tier'], why=lead['why'])
        _case_yaml(folder, tic, lead, datetime.date.today().isoformat(), config)     # case.yaml is a Transit Trials page
    else:                       # neutral: no tier anywhere in results.json
        ns = neutral_summary(lead['checks'])
        res.update(result='measured', why=ns['line'], summary={k: v for k, v in ns.items() if k != 'line'})
        for sg in sigs:
            sg.pop('tier', None); sg['why'] = neutral_summary(sg['checks'])['line']
    res.update(signals=sigs, lists_fetched_utc=fetched, seconds_total=round(time.time() - clock))
    _dump(folder, res); _provenance(folder, argv, fetched, started, config)
    return res


def _step(progress, name):
    if progress is not None:
        progress.done(name)


def _show(progress, label, outcome, text):
    if progress is not None:
        progress.result(_progress.STEPS[label][0], outcome, text)
        if hasattr(progress, 'explain_step'):
            progress.explain_step(label)


def _header(tic, sectors, st):
    """'TIC 38699429 · 14 TESS sectors · star 0.47 Sun-widths, 3,500 K, TESS magnitude 11.2' (what is known)."""
    bits = [f'TIC {tic}', f"{len(sectors)} TESS sector{'s' if len(sectors) != 1 else ''}"]
    star = []
    try:
        if st.get('rad'):
            star.append(f"{float(st['rad']):.2f} Sun-widths")
        if st.get('teff'):
            star.append(f"{float(st['teff']):,.0f} K")
        if st.get('tmag'):
            star.append(f"TESS magnitude {float(st['tmag']):.1f}")
    except (TypeError, ValueError):
        pass
    if star:
        bits.append('star ' + ', '.join(star))
    return ' · '.join(bits)


def _dump(folder, res):
    def clean(o):
        if isinstance(o, Check):
            return o.as_dict()
        if isinstance(o, dict):
            return {k: clean(v) for k, v in o.items() if not str(k).startswith('_')}
        if isinstance(o, (list, tuple)):
            return [clean(v) for v in o]
        return o
    with open(os.path.join(folder, 'results.json'), 'w') as fh:
        json.dump(jsonable(clean(res)), fh, indent=1, default=str)


def parse_tic(words):
    """'TIC402710280', 'TIC-402710280', 'TIC 402710280', 'tic_402710280' or '402710280' -> '402710280' (else None)."""
    m = re.fullmatch(r'(?:TIC)?[\s_-]*(\d+)', ' '.join(words).strip(), re.IGNORECASE)
    return m.group(1) if m else None


def parse_args(argv):
    ap = argparse.ArgumentParser(prog='diplo', description='Check one TESS star for a transiting-planet signal (DIPLO).')
    ap.add_argument('words', nargs='*', help='the star: TIC259377017, TIC-259377017, TIC 259377017 or 259377017; '
                                             'or "check": is this computer ready for the config? (about 30 s; runs no tests)')
    ap.add_argument('--period', type=float, help='test a known signal at this period (days) instead of the strongest found')
    ap.add_argument('--out', help='output folder (default diplo-TIC<number>)')
    ap.add_argument('--quiet', action='store_true', help='no progress bar (the step messages still print)')
    ap.add_argument('--config', default=None, metavar='NAME_OR_FILE',
                    help='what the run does (docs/CONFIG.md): quick (default on the command line: no TRICERATOPS, a few '
                         'minutes) or full (adds TRICERATOPS, up to an hour), or the path of your own .yaml')
    ap.add_argument('--brief', action='store_true',
                    help='no plain-language explanation under each step (the result lines still print)')
    ap.add_argument('--local', action='store_true',
                    help='with "check": only this computer (imports, setup, folders), not the outside archives')
    a = ap.parse_args(argv)
    a.error = ap.error
    from . import config as _config
    try:
        a.cfg = _config.load(a.config or COMMAND_DEFAULT)
    except _config.ConfigError as ex:
        ap.error(str(ex))
    return a


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    from . import welcome
    if not argv:                        # `diplo` alone: what this is and where to start, at once (no heavy imports)
        return welcome.welcome()
    if [w.lower() for w in argv] in (['guide'], ['suggest']):
        return getattr(welcome, argv[0].lower())()
    a = parse_args(argv)
    import warnings
    _progress.hide_library_notices()     # notices from libraries about their own internals, not about the star
    from . import selftest
    if [w.lower() for w in a.words] == ['check']:
        return selftest.run(config=a.cfg, archives=not a.local)
    digits = parse_tic(a.words)
    if digits is None:
        a.error('give a TIC number, e.g. diplo TIC259377017 (TIC-259377017, "TIC 259377017" and 259377017 also work)')
    # LEO-Vetter divides by zero on empty bins and says so; its result already reports that
    warnings.filterwarnings('ignore', category=RuntimeWarning, module='leo_vetter')
    problems = [text for oc, text in selftest.preflight(a.cfg) if oc == FAIL]
    if problems:                        # stop before downloading anything: the run would lose these tests
        print(f'Not started: this computer is missing something the {a.cfg.label()} config needs. Nothing was downloaded.',
              file=sys.stderr)
        for t in problems:
            print(f'  {_progress.SYMBOL[FAIL]} {t}', file=sys.stderr)
        print('Fix the lines above, or run "diplo check" for the full check.', file=sys.stderr)
        return 2
    steps = _progress.SEARCH + (_progress.DEEP if a.cfg.deep else []) + (['triceratops'] if a.cfg.triceratops else [])
    explain = not a.brief and not a.quiet
    if explain:
        print(intro(int(digits), a.cfg, a.period), flush=True)
    with _progress.Progress(enabled=not a.quiet, steps=steps, rules=a.cfg.rules is not None, explain=explain) as bar:
        res = run(int(digits), a.period, a.out, a.cfg, log=bar.log, argv=argv, progress=bar)
    folder = a.out or f'diplo-TIC{int(digits)}'
    # with a rule file the tier's own headline says what the result means; the plain summary is for neutral runs
    words = meaning(res, int(digits), a.cfg) if a.cfg.rules is None else None
    if words:
        _add_meaning(folder, words)
    print(f"{res.get('result')}: {res.get('why', '')}".rstrip(': '))
    if words and not a.brief:
        print('\nWhat this means: ' + words)
    print(f'Report: {os.path.join(folder, "REPORT.md")}')
    return 0


def intro(tic, cfg, period=None):
    """The plain lines printed before a hunt starts: what will happen and how long it takes."""
    what = (f'testing the signal at {period:g} days' if period else 'looking for a dip that repeats')
    tri = ('TRICERATOPS, the long false-positive check, is included (up to an hour).' if cfg.triceratops else
           'The long false-positive check (TRICERATOPS) is off; it is offered if a signal survives every test.')
    return (f'Hunting TIC {tic}: {what} in its TESS brightness record, then testing it against the usual impostors. '
            f'This usually takes a few minutes. {tri}\n')


def _known(sig):
    return any((c.test.startswith('novelty.') and (c.reason or '').startswith('already known'))
               or (c.test == 'known.ffi_tce' and 'already flagged' in (c.reason or '')) for c in sig.get('checks', []))


def meaning(res, tic, cfg):
    """What the result means and what to do next, in plain words (printed at the end and put at the top of the
    report). Display only: built from the result, it changes nothing in it."""
    r = res.get('result')
    if r == 'not measured':
        why = str(res.get('why') or '')
        if 'no light curve' in why:
            return ('No result: the archive has no light curve DIPLO can read for this star (it reads NASA\'s SPOC and '
                    'TESS-SPOC light curves; some stars only have others). This says nothing about the star. Try another '
                    'one ("diplo suggest").')
        return (f"No result: the star's data could not be downloaded ({why or 'an archive may be down'}). This says "
                'nothing about the star. Try again later.')
    if r == 'not found':
        return (f"The search did not find a dip near {res.get('period_asked')} days in the TESS data it could fetch. "
                'That is not evidence against the signal: with few observations a long orbit may show only one or two dips.')
    if r == 'no signal':
        return ('No repeating dip strong enough to test. Most stars look like this: either no planet passes in front of '
                'this star, or its dips are too small or too rare for TESS to show. Try another star ("diplo suggest").')
    sigs = res.get('signals') or []
    if not sigs:
        return 'See the report.'
    lead = sigs[0]
    V = lead.get('vet') or {}
    checks = [c for c in lead.get('checks', []) if c.outcome != INFO and c.test != 'search.sde']
    out = [c for c in checks if c.outcome == FAIL]
    unm = [c for c in checks if c.outcome == UNMEASURED]
    depth = 100 * (V.get('depth') or 0)
    dip = (f"The star dims by about {depth:.2g}% for {V.get('dur_h', 0):.1f} hours every {V.get('P', 0):.2f} days")
    size = f", about {lead['size_earth']:.1f} times as wide as Earth if it is a planet" if lead.get('size_earth') else ''
    bits = [dip + size + '.']
    if not lead.get('above_cut'):
        bits.append('It is not stronger than what noise alone makes on this star, so it may well be noise.')
    if out:
        bits.append(f"It fails {len(out)} test{'s' if len(out) != 1 else ''} ({plain_list([c.test for c in out])}), "
                    'which usually means something other than a planet makes it, such as a pair of stars eclipsing '
                    'each other. The tests are strict and can also turn away a real planet; the report says what each '
                    'one measured.')
    elif lead.get('above_cut') and not unm:
        bits.append('It passes every test that ran.')
    elif lead.get('above_cut'):
        bits.append('Nothing failed so far.')
    if unm:
        bits.append(f"{len(unm)} test{'s' if len(unm) != 1 else ''} could not be measured ({plain_list([c.test for c in unm])}): "
                    'the data were missing or too noisy, or an archive did not answer (the report says which). That is '
                    'never counted as a pass.')
    if _known(lead):
        bits.append('It matches a signal already known (the TOI list or NASA\'s detection lists): a re-find, not a new '
                    'find, which shows the hunt works. For a new find, try a star with no known planet.')
    elif not out and lead.get('above_cut'):
        nxt = ('' if cfg.triceratops else f' Next: the long false-positive check, "diplo TIC{tic} --config full" (up to an hour).')
        bits.append('It is not in the catalogues DIPLO checked, so it is worth a closer look: it is a signal, not a '
                    'planet, until professionals follow it up.' + nxt + ' Also check whether anyone has written about '
                    'this star (NASA Exoplanet Archive, ExoFOP).')
    more = len(sigs) - 1
    if more > 0:
        bits.append(f"The search also found {more} weaker signal{'s' if more != 1 else ''}; "
                    'see "Other signals the search found" in the report.')
    return ' '.join(bits)


def _add_meaning(folder, words):
    """Put "What this means" under the report's first paragraph (the result stays the first sentence)."""
    p = os.path.join(folder, 'REPORT.md')
    try:
        with open(p) as fh:
            L = fh.read().split('\n')
    except OSError:
        return
    at = next((i for i in range(2, len(L)) if L[i] == ''), len(L))   # end of the first paragraph after the title
    L[at:at] = ['', f'**What this means:** {words}']
    with open(p, 'w') as fh:
        fh.write('\n'.join(L))


if __name__ == '__main__':
    sys.exit(main())
