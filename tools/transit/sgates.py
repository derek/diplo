"""Single-dip gates, driven by calibration/single_transit_gates_vN.yaml. Fail-closed.

    cal = sgates.load(4)
    cuts = sgates.ses_cutoffs(cal, n_stars, {'short': [...], 'long': [...]})   # own upside-down survivors
    checks = sgates.evaluate(m, ev, star, cm_p, known, asteroid_status, cal, ses_cuts=cuts)
    outcome.first_failure(checks)    # None means every gate passed

m: single.metrics(...) dict; ev: (t, dur_h, depth, ses, sector); star: dict(rad, mass);
cm_p: common-mode Poisson p; known: dict(host=bool|None, tce_epoch=bool|None);
asteroid_status: (status, hits) from asteroid.near, or None when not yet looked up (unmeasured).
v5 (draft, DIPLO 0.5): the cutoff is also at least the search's own empty-sky control maximum (skyctl.py).
v3+ (29 Nov 2026; current v4): the SES cutoff depends on the search (ses_cutoffs: number of stars and the search's own null);
without ses_cuts the SES gate is unmeasured. v2 keeps its fixed cutoffs.
"""
import os
import yaml

from .outcome import Check, PASS, FAIL, UNMEASURED, compare, num, ok
from . import single

from .paths import CAL_DIR


def load(version):
    path = os.path.join(CAL_DIR, f'single_transit_gates_v{version}.yaml')
    with open(path) as fh:
        cal = yaml.safe_load(fh)
    cal['_path'] = path
    if not isinstance(cal.get('gates'), list):
        raise ValueError(f'{path}: gates must be a structured list (v1 is a text record only)')
    return cal


def derived(m, ev, star):
    Rs, Ms = num(star.get('rad')), num(star.get('mass'))
    dep = num(m.get('depth'))
    rp = (dep ** 0.5) * Rs * 109.1 if ok(dep) and dep > 0 and ok(Rs) else float('nan')
    rho = Ms / Rs ** 3 if ok(Rs) and Rs > 0 and ok(Ms) else float('nan')
    pmin = single.p_min(num(ev[1]), rho) if ok(rho) and ev is not None else float('nan')
    cov = min(num(m.get('cov_in')) / 0.7, num(m.get('cov_L')) / 0.6, num(m.get('cov_R')) / 0.6) \
        if all(ok(m.get(k)) for k in ('cov_in', 'cov_L', 'cov_R')) else float('nan')
    return dict(rp_re=rp, rho=rho, pmin=pmin, cov_score=cov, ses=num(ev[3]))


def duration_class(gate, dur_h):
    """'short' / 'long' (or whatever the file names) for a dip of dur_h hours; None if dur_h is missing."""
    if not ok(dur_h):
        return None
    return next((name for lo, name in sorted(gate['classes'], reverse=True) if dur_h >= float(lo)), None)


def _ses_gate(cal):
    return next(g for g in cal['gates'] if g['id'] == 'SES')


def ses_floor(cal, n_stars, cls):
    """Lowest SES cutoff at which EVERY pooled upside-down sample predicts at most `target_false_alarms`
    null signals for a search of n_stars stars (v3 rule).

    In plain words: each earlier upside-down run tells us how often noise alone makes a lone "dip" that passes
    every other test, per star searched. A search of n_stars stars expects n_stars x that rate. For each
    sample, the cutoff is the lowest score at which that expectation is at most the target (one in ten
    searches); the floor is the highest of those, so the noisiest kind of star sets it. Larger searches
    get higher cutoffs (more stars, more chances for noise), which is the look-elsewhere effect."""
    g = _ses_gate(cal)
    if not (isinstance(n_stars, (int, float)) and n_stars > 0):
        raise ValueError('ses_floor needs the number of stars searched')
    target = float(g['target_false_alarms'])
    best = None
    for smp in g['pool']:
        lo = float(smp['complete_above'][cls]); n = float(smp['n_stars'])
        ses = sorted(float(x) for x in smp['survivors'][cls] if float(x) > lo)
        for c in [lo] + ses:
            if sum(x > c for x in ses) * n_stars / n <= target:
                break
        best = c if best is None else max(best, c)
    return best


def ses_cutoffs(cal, n_stars, null_ses, control_ses=None):
    """{class: cutoff} for one search: the higher of ses_floor(n_stars) and the search's OWN upside-down maximum
    (null_ses = {class: [SES of upside-down events that passed every other gate]}). The own null is never
    skipped: a missing class in null_ses raises (pass [] when the null run had no survivors).

    v5 (`control:` block): the measured empty-sky dips (skyctl.py) are in the pool, so the floor already covers
    them, and gate S1 checks the sky for each passing dip. Only a file with `per_search: true` (none so far) also
    needs the search's own sky: control_ses = {class: [SES of sky dips that passed every other gate], 'coverage':
    share of searched stars measured}; no control or coverage below `min_coverage` then gives no cutoff (SES
    unmeasured, nothing passes)."""
    g = _ses_gate(cal)
    ctl = cal.get('control')
    if ctl is not None and not ctl.get('per_search'):
        ctl = None
    if ctl is not None:
        cov = None if control_ses is None else control_ses.get('coverage')
        if not ok(cov) or float(cov) < float(ctl['min_coverage']):
            return {cls: None for _, cls in g['classes']}
    out = {}
    for _, cls in g['classes']:
        if cls not in null_ses:
            raise ValueError(f'null_ses has no {cls!r} list: run the upside-down search first')
        own = max([float(x) for x in null_ses[cls]], default=0.0)
        if ctl is not None:
            if cls not in control_ses:
                raise ValueError(f'control_ses has no {cls!r} list: run the empty-sky control first')
            own = max(own, max([float(x) for x in control_ses[cls]], default=0.0))
        out[cls] = max(ses_floor(cal, n_stars, cls), own)
    return out


def evaluate(m, ev, star, cm_p, known, asteroid_status, cal, disabled=(), ses_cuts=None):
    m = m or {}
    D = derived(m, ev, star)
    out = []
    for g in cal['gates']:
        gid, test = g['id'], g['test']
        if gid in disabled:
            out.append(Check(gid, PASS, None, 'DISABLED', extra={'test': test})); continue
        kind = g.get('kind', 'numeric')
        if kind == 'not_known':
            v = (known or {}).get(g['field'])
            c = Check(gid, UNMEASURED, None, 'not known', 'catalogue unavailable') if v is None else \
                Check(gid, FAIL if v else PASS, bool(v), 'not known')
        elif kind == 'computed':
            c = Check(gid, PASS if m.get('ok') is True else UNMEASURED, None, 'metrics computed',
                      '' if m.get('ok') else 'no data at the event time')
        elif kind == 'asteroid':
            if asteroid_status is None or asteroid_status[0] == 'UNMEASURED' or asteroid_status[1] is None:
                c = Check(gid, UNMEASURED, None, g['label'], 'SkyBoT not queried or unavailable')
            else:
                hits = asteroid_status[1]
                c = Check(gid, FAIL if hits else PASS, len(hits), g['label'], asteroid_status[0],
                          extra={'hits': hits[:5]})
        elif kind == 'sky':                    # v5 S1: the sky next to the star at the dip's time (skyctl.sky_check)
            v = m.get(g['field'])
            c = Check(gid, UNMEASURED, None, g['label'], 'sky not measured (no cut-out, or not run)') if not ok(v) else \
                Check(gid, PASS if float(v) < float(g['cut']) else FAIL, float(v), g['label'])
        elif kind == 'flag':
            v = m.get(g['field'])
            c = Check(gid, UNMEASURED, None, g['label']) if v is None or v == -1 else \
                Check(gid, PASS if v == g['cut'] else FAIL, v, g['label'])
        elif kind == 'ses_sized':           # v3: cutoff per duration class from ses_cutoffs(); none given = unmeasured
            dur = num(ev[1]) if ev is not None and len(ev) > 1 else float('nan')
            cls = duration_class(g, dur)
            cut = None if ses_cuts is None or cls is None else ses_cuts.get(cls)
            why = 'event duration missing' if cls is None else \
                'no cutoff given for this search (call ses_cutoffs)' if ses_cuts is None or cls not in ses_cuts else \
                'empty-sky control not measured for enough stars'
            c = compare(gid, D['ses'], '>', cut) if cut is not None else \
                Check(gid, UNMEASURED, None, 'SES cutoff from ses_cutoffs()', why)
        elif kind == 'ses_by_duration':        # one cutoff per duration class, each from its own null
            dur = num(ev[1]) if ev is not None and len(ev) > 1 else float('nan')
            cuts = [(float(lo), float(cut)) for lo, cut in g['cuts']]
            cut = next((c_ for lo, c_ in sorted(cuts, reverse=True) if ok(dur) and dur >= lo), None)
            c = compare(gid, D['ses'], '>', cut) if cut is not None else \
                Check(gid, UNMEASURED, None, str(g['cuts']), 'event duration missing')
        else:
            f = g['field']
            x = cm_p if f == 'cm_p' else D[f] if f in D else m.get(f)
            c = compare(gid, x, g['op'], g['cut'])
        c.extra['test'] = test
        out.append(c)
    return out
