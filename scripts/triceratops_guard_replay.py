"""Re-judge every TRICERATOPS score stored in a Transit Trials checkout with and without the 0.7 guard
(deep_tests_v10 `triceratops.degenerate`), without re-running the tool. docs/TRICERATOPS_GUARD.md.

    python scripts/triceratops_guard_replay.py /path/to/transit-trials [--csv out.csv]

Stored records keep each run's (FPP, NFPP) and the top five scenario probabilities, not every scenario, so here
"every scenario equally likely" is judged on those five (all equal, and 5 x that share <= 1) and the input check
cannot be replayed (the tool's star table is not stored). Every other rule is applied exactly as in a run.
"""
import argparse, csv, glob, json, os, sys

import numpy as np
import yaml

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'tools'))
from transit import vetters                      # noqa: E402
from transit.paths import CAL_DIR                # noqa: E402


def records(o, path):
    if isinstance(o, dict):
        if o.get('test') == 'fpp.triceratops' and 'outcome' in o:
            yield path, o
        for v in o.values():
            yield from records(v, path)
    elif isinstance(o, list):
        for v in o:
            yield from records(v, path)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('tt', help='a Transit Trials checkout')
    ap.add_argument('--csv')
    a = ap.parse_args(argv)
    guard = yaml.safe_load(open(os.path.join(CAL_DIR, 'deep_tests_v10.yaml')))['triceratops']['degenerate']
    rows = []
    for p in sorted(glob.glob(os.path.join(a.tt, '**', '*.json'), recursive=True)):
        try:
            with open(p) as fh:
                if 'fpp.triceratops' not in fh.read():
                    continue
            d = json.load(open(p))
        except (OSError, ValueError, UnicodeDecodeError):
            continue
        for path, o in records(d, os.path.relpath(p, a.tt)):
            ex = o.get('extra') or {}
            runs = [tuple(r) for r in (ex.get('runs') or [])]
            if not runs or o['outcome'] == 'unmeasured':        # no score to re-judge
                rows.append(dict(file=path, old=o['outcome'], new=o['outcome'], fpp=o.get('value'), why='no score stored'))
                continue
            top = [t[2] for t in (ex.get('top') or [])]
            probs = []
            if len(top) > 1 and np.ptp(top) == 0 and len(top) * top[0] <= 1 + 1e-9:
                n = int(round(1 / top[0]))                       # e.g. 1/21: rebuild the uniform answer it implies
                probs = [np.full(n, 1.0 / n)] * len(runs)
            deg = vetters.degenerate_answer(ex.get('log_tail', ''), runs, probs, guard)
            rows.append(dict(file=path, old=o['outcome'], new='unmeasured' if deg else o['outcome'],
                             fpp=o.get('value'), why=deg or 'unchanged'))
    changed = [r for r in rows if r['old'] != r['new']]
    print(f'{len(rows)} stored TRICERATOPS results; {len(changed)} change')
    for r in changed:
        print(f"  {r['file']}: {r['old']} (FPP {r['fpp']:.3g}) -> {r['new']}: {r['why']}")
    from collections import Counter
    print('old -> new:', dict(Counter((r['old'], r['new']) for r in rows)))
    if a.csv:
        with open(a.csv, 'w', newline='') as fh:
            w = csv.DictWriter(fh, ['file', 'old', 'new', 'fpp', 'why'])
            w.writeheader(); w.writerows(rows)


if __name__ == '__main__':
    main()
