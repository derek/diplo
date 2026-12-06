"""Re-make the counts in docs/FLATNESS.md from the replay rows (scripts/flatness_replay.py).

    python scripts/flatness_select.py OUT design|sealed

Kept = every gate passes except the search score and the catalogue gates (G0_stat, G0b_known, G0b_tce); G1_oot is
re-judged from the stored numbers under each candidate bar. Fakes count once each; a star upside down counts once.
"""
import glob, json, math, os, sys

SKIP = {'G0_stat', 'G0b_known', 'G0b_tce'}
BARS = ['v9', 0.10, 0.15, 0.20, 0.25, None]           # 'v9' = 0.03; None = no bar (R1)
CUT = {'semi': 12.0, 'coherent': 14.86}                # the frozen search cutoffs of periodic_gates v9/v10


def oot_ok(v, c):
    c2, cr, snr = v['oot_chi2'], v['oot_chi2_red'], v['snr']
    if c2 is None or c2 != c2:
        return False
    if c2 < 3:
        return True
    if cr is None or cr != cr or cr >= 3:
        return False
    c = 0.03 if c == 'v9' else c
    return c is None or (snr is not None and snr > 0 and math.sqrt(c2) / snr < c)


def kept(oc, v, c):
    return all((oot_ok(v, c) if o[0] == 'G1_oot' else o[1] == 'pass') for o in oc if o[0] not in SKIP)


def wilson(k, n, z=1.96):
    if n == 0:
        return (0, 0)
    p = k / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return round(max(0, c - h), 3), round(min(1, c + h), 3)


def main(out, half):
    F = [json.loads(l) for f in sorted(glob.glob(os.path.join(out, 'fakes_*.jsonl'))) for l in open(f)]
    N = [json.loads(l) for f in sorted(glob.glob(os.path.join(out, 'null_*.jsonl'))) for l in open(f)]
    assert len({r['tic'] for r in N}) == len(N), 'a star was run upside down twice'
    assert not any('error' in r for r in F + N), 'error rows: count them as not measured, never as a pass'
    F = [r for r in F if r.get('half') == half]; N = [r for r in N if r.get('half') == half]
    npk = sum(len(r.get('rows', [])) for r in N)
    print(half, 'fakes planted', len(F), 'found', sum(r['matched'] for r in F), '| stars upside down', len(N), 'peaks', npk)
    for c in BARS:
        M = [r for r in F if r['matched'] and kept(r['outcomes'], r['vet'], c)]
        above = sum(r['vet']['sde'] > CUT.get(r['vet']['search_mode'], math.inf) for r in M)
        nl = [p for r in N for p in r.get('rows', []) if kept(p['outcomes'], p['vet'], c)]
        print(f"{str(c):5} fakes kept {len(M)}/{len(F)} {wilson(len(M), len(F))} (above search cutoff {above}) | "
              f"upside-down {len(nl)}/{npk} {wilson(len(nl), npk)} on {len({id(r) for r in N for p in r.get('rows', []) if p in nl})} stars")


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
