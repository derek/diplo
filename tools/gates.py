"""Triage gates for periodic transit signals, driven by a frozen calibration file.

In plain words: a signal from the search is checked against a fixed list of cheap tests
("gates"). The cutoffs are not in this code; they are read from calibration/<name>_vN.yaml,
which never changes once registered (see calibration/REGISTRY.csv and tools/frozen.py).

Every gate is fail-closed. A gate whose input is missing, empty or NaN is UNMEASURED, and an
unmeasured gate can never let a signal pass. A signal is PASS only if every gate passes.

    import gates
    cal = gates.load('periodic_gates', 2)
    res = gates.evaluate(vet_record, star, tce_periods, known_periods, cal)
    res.verdict          # 'PASS' or the label of the first gate that did not pass
    res.outcomes         # [(gate_id, 'pass'|'fail'|'unmeasured', value, cutoff), ...]

`vet_record` holds the light-curve measurements (P, depth, snr, odd/even, ...), `star` holds
rad and mass in solar units. Field names match the run-1/run-2 vetting output (vet*.jsonl).
"""
import math, os
from dataclasses import dataclass, field

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
try:                                   # repo calibration/ or the copy shipped in an installed toolkit
    from transit.paths import CAL_DIR
except ImportError:                    # loaded by file path without tools/ on sys.path
    import sys
    sys.path.insert(0, HERE)
    from transit.paths import CAL_DIR


def load(name, version):
    path = os.path.join(CAL_DIR, f'{name}_v{version}.yaml')
    with open(path) as fh:
        cal = yaml.safe_load(fh)
    cal['_path'] = path
    if name == 'periodic_gates':
        # the light-curve cleaning that goes with this file: deep dips kept from v8 on (transit.periodic), off before.
        # Kept in the environment so worker processes started by a search see it too.
        # the mirror test (v9 on) needs each signal's other-way-up light curve; transit.vet.measure makes it itself
        # when this is set and the caller didn't pass one (environment, so worker processes see it too)
        if any(g.get('id') == 'G1_mirror' for g in cal.get('gates', [])):
            os.environ['DIPLO_MIRROR'] = '1'
        else:
            os.environ.pop('DIPLO_MIRROR', None)
        # the cleaning choice measured at the dip's own time scale (v11 on, DIPLO 0.9, docs/RESTLESS.md)
        nc = (cal.get('cleaning') or {}).get('notch_choice')
        if nc:
            os.environ['DIPLO_NOTCH_CHOICE'] = f"dip_scale:{float(nc['ratio'])}"
        else:
            os.environ.pop('DIPLO_NOTCH_CHOICE', None)
        if (cal.get('cleaning') or {}).get('notch_fill'):
            os.environ['DIPLO_NOTCH_FILL'] = '1'
        else:
            os.environ.pop('DIPLO_NOTCH_FILL', None)
        if (cal.get('cleaning') or {}).get('keep_deep_dips'):
            os.environ['DIPLO_KEEP_DEEP_DIPS'] = '1'
        else:
            os.environ.pop('DIPLO_KEEP_DEEP_DIPS', None)
    return cal


def _num(x):
    """float, or NaN for anything missing or non-numeric."""
    if x is None or isinstance(x, bool):
        return math.nan
    try:
        return float(x)
    except (TypeError, ValueError):
        return math.nan


def _ok(x):
    return x == x and not math.isinf(x)


def ratios(cal):
    m = cal['known_object_match']
    if 'harmonics' in m:
        return [float(h) for h in m['harmonics']]
    n = int(m['max_n_m'])
    return sorted({a / b for a in range(1, n + 1) for b in range(1, n + 1)})


def period_match(P, others, cal):
    """True if P matches any period in `others` at an allowed ratio."""
    tol = float(cal['known_object_match']['tolerance'])
    R = ratios(cal)
    for Q in others:
        Q = _num(Q)
        if _ok(Q) and Q > 0 and min(abs(P / Q * r - 1) for r in R) < tol:
            return True
    return False


def derived(V, star):
    """Quantities the gates need that are computed from raw measurements."""
    P = _num(V.get('P')); Rs = _num(star.get('rad')); Ms = _num(star.get('mass'))
    if not _ok(Ms):
        Ms = Rs                                   # run-2 convention for M dwarfs
    dep = _num(V.get('depth'))
    d = {}
    d['oe_sig'] = abs(_num(V.get('odd')) - _num(V.get('even'))) / math.hypot(_num(V.get('odd_e')), _num(V.get('even_e')))
    d['sec_sig'] = _num(V.get('sec05')) / _num(V.get('sec05_e'))
    a_R = 4.2 * P ** (2 / 3) * Ms ** (1 / 3) / Rs if _ok(P) and _ok(Rs) and Rs > 0 and Ms > 0 else math.nan
    d['dur_ratio'] = _num(V.get('dur_h')) / (P / math.pi / a_R * 24) if _ok(a_R) else math.nan
    d['rp_re'] = math.sqrt(dep) * Rs * 109.1 if _ok(dep) and dep > 0 and _ok(Rs) else math.nan
    ss = V.get('season_snr')
    d['season_snr'] = [_num(s) for s in ss] if isinstance(ss, (list, tuple)) else []
    return d


def echo_match(P, rotP, g):
    """(ratio, relative distance) of the closest spin echo to P: P = n x rotP or P = rotP / n.

    A spotted star that spins in rotP repeats its brightness pattern every rotP, so folding the light curve at
    any whole multiple n x rotP stacks the spot dimming on top of itself and looks like a transit; a fraction
    rotP / n picks up the spot pattern's harmonics. Echoes found so far sit within 0.01% of the exact ratio
    (hourly runs 26-27 Nov: 4, 7, 11, 13, 17, 19 x spin)."""
    lo, hi = g['multiples']
    flo, fhi = g['fractions']
    R = [float(n) for n in range(int(lo), int(hi) + 1)] + [1.0 / n for n in range(int(flo), int(fhi) + 1)]
    best = min(R, key=lambda r: abs(P / (rotP * r) - 1))
    return best, abs(P / (rotP * best) - 1)


@dataclass
class Result:
    verdict: str
    outcomes: list = field(default_factory=list)

    @property
    def passed(self):
        return self.verdict == 'PASS'

    def first(self):
        """(gate_id, outcome) of the first gate that did not pass, or None."""
        return next(((g, o) for g, o, _, _ in self.outcomes if o != 'pass'), None)


def _compare(x, op, cut):
    if op == '>':
        return x > cut
    if op == '>=':
        return x >= cut
    if op == '<':
        return x < cut
    if op == 'between':
        return cut[0] < x < cut[1]
    raise ValueError(f'unknown operator {op!r}')


def evaluate(V, star, tce_periods, known_periods, cal, disabled=()):
    """Run every gate in calibration order. `disabled` is only for mutation canaries (tests)."""
    D = derived(V, star)
    P = _num(V.get('P'))
    out = []
    for g in cal['gates']:
        gid = g['id']
        if gid in disabled:
            out.append((gid, 'pass', None, 'DISABLED'))
            continue
        if gid in ('G0b_known', 'G0b_tce'):
            lst = known_periods if gid == 'G0b_known' else tce_periods
            if not _ok(P) or lst is None:
                out.append((gid, 'unmeasured', P, 'catalogue period match'))
            else:
                out.append((gid, 'fail' if period_match(P, lst, cal) else 'pass', P, 'no period match'))
        elif gid == 'G1_rot':
            rp, pw = _num(V.get('rotP')), _num(V.get('rotPow'))
            if not (_ok(P) and _ok(rp) and _ok(pw)):
                out.append((gid, 'unmeasured', rp, 'rotation'))        # v1 code let this pass silently
            else:
                rot = min(abs(rp / P * m - 1) for m in (1, 2, 0.5)) < g['rot_tolerance'] and pw > g['rot_min_power']
                out.append((gid, 'fail' if rot else 'pass', rp, f"not P,2P,P/2 with power>{g['rot_min_power']}"))
        elif gid == 'G1_echo':                    # v6: starspot echoes at whole multiples / fractions of the spin
            rp, pw = _num(V.get('rotP')), _num(V.get('rotPow'))
            if not (_ok(P) and _ok(rp) and _ok(pw)) or rp <= 0:
                out.append((gid, 'unmeasured', rp, 'rotation'))
            else:
                n, dev = echo_match(P, rp, g)
                hit = dev < g['tolerance'] and pw > g['min_power']
                out.append((gid, 'fail' if hit else 'pass', round(P / rp, 5),
                            f"P not n x or 1/n x spin (n {g['multiples'][0]}-{g['multiples'][1]}, "
                            f"1/n {g['fractions'][0]}-{g['fractions'][1]}) within {g['tolerance']} with power>{g['min_power']}"))
        elif gid == 'G1_mirror':                  # v9: a smooth wave is about as strong the other way up; a dip is not
            ms, sd_ = _num(V.get('mirror_sde')), _num(V.get('sde'))
            cut = f"other way up < {g['floor']} or < {g['ratio']} x own strength"
            if not (_ok(ms) and _ok(sd_)):
                out.append((gid, 'unmeasured', ms, cut))
            else:
                wave = ms >= g['floor'] and ms >= g['ratio'] * sd_
                out.append((gid, 'fail' if wave else 'pass', ms, cut))
        elif gid == 'G1_oot' and 'rel_cut' in g:  # v7: flatness, with a way through for a dip that dwarfs the leftovers
            c2, cr, snr = _num(V.get('oot_chi2')), _num(V.get('oot_chi2_red')), _num(V.get('snr'))
            if not _ok(c2):
                out.append((gid, 'unmeasured', c2, f"< {g['cut']}"))
            elif c2 < g['cut']:
                out.append((gid, 'pass', c2, f"< {g['cut']}"))
            else:
                # Not flat by the white-noise measure. Long light curves (20-70 sectors) make the folded error bars so
                # small that a leftover of a few percent of a strong dip counts as "not flat" (pi Men c: 3.86). The
                # signal still passes when (a) allowing for slow (red) noise the leftovers are not significant, AND
                # (b) they are small next to the dip: rms of the out-of-transit fold / depth ~ sqrt(oot_chi2) / snr
                # below rel_cut. Either piece missing: stays a fail (never let through on a missing number).
                rel = math.sqrt(c2) / snr if _ok(snr) and snr > 0 else math.nan
                ok = _ok(cr) and cr < g['cut'] and _ok(rel) and rel < g['rel_cut']
                out.append((gid, 'pass' if ok else 'fail', c2,
                            f"< {g['cut']}, or red-noise version < {g['cut']} and leftovers < {g['rel_cut']:.0%} of the dip"))
        elif gid == 'G1_seasons':
            ss = D['season_snr']
            if len(ss) < g['min_seasons'] or not all(_ok(s) for s in ss):
                out.append((gid, 'unmeasured' if not ss else 'fail', ss, f">={g['min_seasons']} seasons"))
            else:
                out.append((gid, 'pass' if min(ss) > g['cut'] else 'fail', min(ss), f"each > {g['cut']}"))
        else:
            f = g['field']
            x = D[f] if f in D else _num(V.get(f))
            cut = g.get('cut')
            if 'cut_by' in g:                     # v4: one cutoff per search mode, each from its own null
                key = V.get(g['cut_by']['key'])
                cut = g['cut_by']['cuts'].get(key) if isinstance(key, str) else None
            if 'cut_per_transit' in g:            # v5: allow k/N for N transits (exactly 3 equal dips = 0.33 each)
                n = _num(V.get('ntr'))
                cut = max(cut, g['cut_per_transit'] / n) if (_ok(n) and n > 0) else None
            if not _ok(x) or cut is None:
                out.append((gid, 'unmeasured', x, f"{g['op']} {cut}"))
            else:
                out.append((gid, 'pass' if _compare(x, g['op'], cut) else 'fail', x, f"{g['op']} {cut}"))
    labels = {g['id']: g['label'] for g in cal['gates']}
    first = next((gid for gid, o, _, _ in out if o != 'pass'), None)
    return Result('PASS' if first is None else labels[first], out)
