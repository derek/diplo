"""Replay the single-dip gates on stored measurements (tests/data/single_dip/replay.csv.gz), for the scorecard.

In plain words: every lone dip (and every upside-down bump) that the six single-dip searches so far scored above 7,
and every fake dip planted in the four K-dwarf slices, was measured once with the shared code and stored. Any version
of the single-dip cutoffs file can then be judged on all of them in seconds: how many upside-down bumps would pass
(false alarms), how many fakes would pass, and what cutoff each search would have used.

Samples (stars searched): TTS-0013 Sun-like dwarfs (12,820; events stored above SES 15 for dips under 6 h, 10 for
longer), TTS-0042 Gaia companion hosts (512), TTS-0072, TTS-0081, TTS-0084 and TTS-0089 K dwarfs (400 each; events above SES 7).
A1 (SkyBoT asteroid look-up) was queried for every event that passes all other gates with C10 switched off; an
event never looked up counts as passing A1 here for upside-down bumps (worst case) and for planted fakes.

    r = sreplay.replay(sgates.load(3))
    r['null_false_alarms'], r['fakes_pass'], r['cuts']

Empty-sky control (v5+, skyctl.py): control dips are stored as rows with what='event', sign 0, and the number of stars
whose control was measured per sample in control_coverage.csv next to the replay file. A sample with no control
measured gets no cutoff under v5 (nothing passes), as a live search would.
"""
import os
import numpy as np
import pandas as pd

from . import sgates
from .outcome import num

HERE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REPLAY = os.path.join(HERE, 'tests', 'data', 'single_dip', 'replay.csv.gz')
COVERAGE = os.path.join(HERE, 'tests', 'data', 'single_dip', 'control_coverage.csv')
N_STARS = {'TTS-0013': 12820, 'TTS-0042': 512, 'TTS-0072': 400, 'TTS-0081': 400, 'TTS-0084': 400, 'TTS-0089': 400}
FAKE_SAMPLES = ('TTS-0072', 'TTS-0081', 'TTS-0084', 'TTS-0089')
MKEYS = ['cov_in', 'cov_L', 'cov_R', 'edge_d', 'n_badflag', 'bkg_z', 'cen_z', 'asym_z', 'flare_n', 'dep_z', 'depth', 'var_ratio']


def load(path=REPLAY):
    return pd.read_csv(path, low_memory=False)


def _ast(r, fake_or_null_worst_case):
    if r.a1_hits >= 0:
        return (r.a1_status, [('hit',)] * int(r.a1_hits))
    return ('NOT_QUERIED_WORST_CASE', []) if fake_or_null_worst_case else None


def _checks(r, cal):
    m = {k: (None if pd.isna(getattr(r, k)) else getattr(r, k)) for k in MKEYS}
    m['ok'] = bool(r.ok)
    if m['flare_n'] is not None:
        m['flare_n'] = int(m['flare_n'])
    ev = (r.t, r.dur_h, r.depth_box, r.ses, int(r.sector))
    kn = dict(host=None if pd.isna(r.known_host) else bool(r.known_host),
              tce_epoch=None if pd.isna(r.known_tce) else bool(r.known_tce))
    worst = r.what == 'fake' or r.sign in (-1, 0)       # unqueried null or control dip counts as passing A1 (worst case)
    # S1 (v5 sky check): a planted fake is never in the sky (exact), an upside-down bump counts as passing (worst case),
    # a sky dip is the sky itself (S1 does not apply), a real dip uses its stored sky_z or is not measured.
    sz = getattr(r, 'sky_z', float('nan'))
    m['sky_z'] = sz if r.what == 'event' and r.sign == 1 and not pd.isna(sz) else (None if r.what == 'event' and r.sign == 1 else 0.0)
    return sgates.evaluate(m, ev, dict(rad=r.rad, mass=r.mass), r.cm_p, kn, _ast(r, worst), cal)


def _class(cal, dur):
    g = next(g for g in cal['gates'] if g['id'] == 'SES')
    if g.get('kind') == 'ses_sized':
        return sgates.duration_class(g, dur)
    return 'long' if dur >= 6 else 'short'


def control_coverage(path=COVERAGE):
    """{sample: stars whose empty-sky control was measured}; {} when no control has been run."""
    if not os.path.exists(path):
        return {}
    d = pd.read_csv(path)
    return {str(r.sample): int(r.n_measured) for r in d.itertuples()}


def _cuts(cal, n_stars, own, ctl=None):
    g = next(g for g in cal['gates'] if g['id'] == 'SES')
    if g.get('kind') == 'ses_sized':
        return sgates.ses_cutoffs(cal, n_stars, own, ctl)
    # v1/v2: frozen per-class cutoffs, raised to the search's own null maximum (as the searches did)
    fixed = {('long' if float(lo) >= 6 else 'short'): float(c) for lo, c in g['cuts']}
    return {k: max(fixed[k], max(own.get(k, []), default=0.0)) for k in fixed}


def _above(ses, cut):
    return cut is not None and ses > cut


def replay(cal, D=None, use_own_null=True, coverage=None):
    """use_own_null=False is for the go-red test only: the cutoff without the search's own upside-down maximum
    (and without its own control)."""
    D = load() if D is None else D
    coverage = control_coverage() if coverage is None else coverage
    out = dict(cuts={}, null_false_alarms=0, null_survivors={}, fakes_pass=0, fakes_found=0, fakes_n=0,
               fakes_pass_by_size={}, fakes_pass_by_sample={}, real_above_cut=[], real_pass_other={})
    for smp, d in D.groupby('sample'):
        own, ctl, rows = {'short': [], 'long': []}, {'short': [], 'long': []}, []
        for r in d.itertuples():
            if r.what == 'fake' and not r.found:
                rows.append((r, False)); continue
            ch = _checks(r, cal)
            ok_other = all(c.outcome == 'pass' for c in ch if c.test != 'SES')
            rows.append((r, ok_other))
            if ok_other and r.what == 'event' and r.sign == -1:
                own[_class(cal, r.dur_h)].append(float(r.ses))
            if ok_other and r.what == 'event' and r.sign == 0:
                ctl[_class(cal, r.dur_h)].append(float(r.ses))
        ctl['coverage'] = coverage.get(smp, 0) / N_STARS[smp]
        if use_own_null:
            cuts = _cuts(cal, N_STARS[smp], own, ctl)
        else:
            cuts = _cuts(cal, N_STARS[smp], {k: [] for k in own}, {**{k: [] for k in own}, 'coverage': ctl['coverage']})
        out['cuts'][smp] = cuts
        out['null_survivors'][smp] = {k: sorted(round(x, 2) for x in v) for k, v in own.items()}
        out.setdefault('control_survivors', {})[smp] = {k: sorted(round(x, 2) for x in v) for k, v in ctl.items()
                                                        if k != 'coverage'}
        for r, ok_other in rows:
            if r.what == 'fake':
                out['fakes_n'] += 1; out['fakes_found'] += bool(r.found)
                p = bool(ok_other and _above(r.ses, cuts[_class(cal, r.dur_h)]))
                out['fakes_pass'] += p
                out['fakes_pass_by_sample'][smp] = out['fakes_pass_by_sample'].get(smp, 0) + p
                key = f'{float(r.rp_re):g}'
                out['fakes_pass_by_size'][key] = out['fakes_pass_by_size'].get(key, 0) + p
            elif ok_other and r.sign == -1 and _above(r.ses, cuts[_class(cal, r.dur_h)]):
                out['null_false_alarms'] += 1
            elif ok_other and r.sign == 1:
                out['real_pass_other'].setdefault(smp, []).append(round(float(r.ses), 2))
                if _above(r.ses, cuts[_class(cal, r.dur_h)]):
                    out['real_above_cut'].append(dict(sample=smp, tic=int(r.tic), t=round(float(r.t), 4),
                                                      dur_h=float(r.dur_h), ses=round(float(r.ses), 2)))
    return out


def leave_one_out(cal, D=None):
    """Stress test (not a ratchet metric): each sample's upside-down bumps against the floor that the OTHER samples
    alone predict (own null not used). Shows how well the pooled samples forecast a new one."""
    D = load() if D is None else D
    g = next(g for g in cal['gates'] if g['id'] == 'SES')
    if g.get('kind') != 'ses_sized':
        return None
    surv = replay(cal, D)['null_survivors']
    res = {}
    for smp in surv:
        c2 = dict(cal); gg = dict(g); gg['pool'] = [p for p in g['pool'] if p['name'] != smp]
        c2['gates'] = [gg if x['id'] == 'SES' else x for x in cal['gates']]
        fl = {cls: sgates.ses_floor(c2, N_STARS[smp], cls) for _, cls in g['classes']}
        res[smp] = dict(floor=fl, above={cls: [x for x in surv[smp][cls] if x > fl[cls]] for cls in fl})
    return res
