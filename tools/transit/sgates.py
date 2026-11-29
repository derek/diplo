"""Single-dip gates, driven by calibration/single_transit_gates_vN.yaml. Fail-closed.

    cal = sgates.load(2)
    checks = sgates.evaluate(m, ev, star, cm_p, known, asteroid_status, cal)
    outcome.first_failure(checks)    # None means every gate passed

m: single.metrics(...) dict; ev: (t, dur_h, depth, ses, sector); star: dict(rad, mass);
cm_p: common-mode Poisson p; known: dict(host=bool|None, tce_epoch=bool|None);
asteroid_status: (status, hits) from asteroid.near, or None when not yet looked up (unmeasured).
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


def evaluate(m, ev, star, cm_p, known, asteroid_status, cal, disabled=()):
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
        elif kind == 'flag':
            v = m.get(g['field'])
            c = Check(gid, UNMEASURED, None, g['label']) if v is None or v == -1 else \
                Check(gid, PASS if v == g['cut'] else FAIL, v, g['label'])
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
