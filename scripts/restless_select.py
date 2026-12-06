"""Counts for the 0.9 choice (docs/RESTLESS.md), re-made from the replay rows.

    python scripts/restless_select.py OUTDIR design      # or sealed

Per variant and half: the search cutoff its own upside-down run sets (pipeline.null_cutoffs rule over bench and
control stars together), fakes found / kept (bench and control apart), the false-alarm line, and Wilson 95% ranges.
Skipped fakes (star can't take a sized fake) are counted apart; errors are "not measured", never a miss or a hit.
"""
import glob, json, os, sys
from collections import Counter

FLOOR = {'semi': 12.0, 'coherent': 14.86}
VARIANTS = os.environ.get('REPLAY_VARIANTS', 'v10 B1_0.8 B1_0.9 A1').split()
LEFT_OUT = ('G0_stat', 'G0b_known', 'G0b_tce')


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 1.0)
    p = k / n; d = 1 + z * z / n; c = (p + z * z / 2 / n) / d
    h = z * (p * (1 - p) / n + z * z / 4 / n / n) ** 0.5 / d
    return (max(0.0, c - h), min(1.0, c + h))


def rows(out, kind, half):
    return [json.loads(l) for f in sorted(glob.glob(os.path.join(out, f'{kind}_*_{half}_*.jsonl'))) for l in open(f) if l.strip()]


def others_pass(outcomes):
    o = [x for x in outcomes if x[0] not in LEFT_OUT]
    return bool(o) and all(x[1] == 'pass' for x in o)


def main(out, half):
    nulls, fakes = rows(out, 'null', half), rows(out, 'fakes', half)
    fakes = [r for r in fakes if all(v in r for v in VARIANTS) or 'skipped' in r or 'error' in r]
    res = {}
    for v in VARIANTS:
        cuts, fa, above_floor, peaks, nm = dict(FLOOR), 0, 0, 0, 0
        for r in nulls:
            if v not in r:
                nm += 1; continue
            for c in r[v]['rows']:
                peaks += 1
                if others_pass(c['outcomes']):
                    fa += 1
                    if (c['sde'] or 0) > FLOOR.get(c['mode'], 1e9):
                        above_floor += 1
                    if c['mode'] in cuts and (c['sde'] or 0) > cuts[c['mode']]:
                        cuts[c['mode']] = float(c['sde'])
        one = dict(cutoffs=cuts, null_stars=len(nulls) - nm, null_not_measured=nm, null_peaks=peaks,
                   false_alarms=fa, false_alarms_95=wilson(fa, peaks), false_alarms_above_floor=above_floor)
        for g in ('bench', 'control', 'bench_deep', 'control_deep'):
            base_g, deep = g.replace('_deep', ''), g.endswith('_deep')
            fs = [r for r in fakes if r['group'] == base_g and bool(r.get('deep')) == deep]
            ok = [r for r in fs if 'skipped' not in r and 'error' not in r and v in r]
            found = [r for r in ok if r[v]['matched'] and r[v]['sde'] > cuts.get(r[v]['mode'], 1e9)]
            kept = [r for r in found if others_pass(r[v]['outcomes'])]
            first = Counter(next((x[0] for x in r[v]['outcomes'] if x[0] not in LEFT_OUT and x[1] != 'pass'), '-')
                            for r in found if r not in kept)
            notch = sum(r[v].get('cleaning') == 'notch' for r in ok if r[v]['matched'])
            one[g] = dict(planted=len(ok), skipped=sum('skipped' in r for r in fs),
                          not_measured=sum('error' in r for r in fs), found=len(found), found_95=wilson(len(found), len(ok)),
                          kept=len(kept), kept_95=wilson(len(kept), len(ok)), first_failure=dict(first),
                          notch_cleaned_matched=notch)
        res[v] = one
    # paired flips against today, bench fakes kept
    for v in VARIANTS[1:]:
        res[v]['kept_flips'] = {}
    for cat, deep in (('bench', False), ('bench_deep', True), ('control_deep', True)):
      grp = cat.replace('_deep', '')
      base = {(r['tic'], r['i']): r for r in fakes if r['group'] == grp and bool(r.get('deep')) == deep and 'v10' in r}
      for v in VARIANTS[1:]:
        def kept(r, vv, cuts):
            x = r[vv]
            return x['matched'] and x['sde'] > cuts.get(x['mode'], 1e9) and others_pass(x['outcomes'])
        gain = loss = 0
        for r in base.values():
            if v not in r:
                continue
            a, b = kept(r, 'v10', res['v10']['cutoffs']), kept(r, v, res[v]['cutoffs'])
            gain += b and not a; loss += a and not b
        res[v]['kept_flips'][cat] = dict(newly_kept=gain, no_longer_kept=loss)
    print(json.dumps(res, indent=1, default=lambda x: round(x, 3)))
    return res


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
