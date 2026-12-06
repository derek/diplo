"""Same numbers on any processor: run the search on a few stars and write down, step by step, a fingerprint of every
number it makes, together with what processor it ran on. Run it on several machines and compare the fingerprints:
the first step whose fingerprint differs is where the processor changes the result.

    python scripts/same_numbers.py --tic 198492127 --tic 219166768 --out same.json   # one machine
    python scripts/same_numbers.py compare a.json b.json ...                           # several machines

Each star is run the way Trackway runs an "upside down" star (its light curve flipped, then searched both ways and
vetted with the quick tests), because two of those stars gave different results on different GitHub machines
(DIPLO 0.5-0.7.2, found by the 0.8.1 thread). Report only: it changes nothing in DIPLO.
"""
import argparse
import hashlib
import json
import os
import platform
import sys


def _h(*arrays):
    """Fingerprint of numbers, exact to the last bit."""
    import numpy as np
    m = hashlib.sha256()
    for a in arrays:
        a = np.ascontiguousarray(np.asarray(a))
        m.update(str(a.dtype).encode()); m.update(str(a.shape).encode()); m.update(a.tobytes())
    return m.hexdigest()[:12]


def _jsonable(x):
    import numpy as np
    if isinstance(x, dict):
        return {str(k): _jsonable(v) for k, v in sorted(x.items(), key=lambda kv: str(kv[0]))}
    if isinstance(x, (list, tuple)):
        return [_jsonable(v) for v in x]
    if isinstance(x, np.ndarray):
        return 'array:' + _h(x)
    if isinstance(x, (np.floating, float)):
        return float(x).hex()                    # exact, not rounded
    if isinstance(x, (np.integer, int, bool, np.bool_)):
        return x.item() if hasattr(x, 'item') else x
    if hasattr(x, '__dict__'):
        return _jsonable(vars(x))
    return str(x)


def machine():
    """What this computer is: processor model, what the compiled code was built for, which math kernels run."""
    out = dict(system=platform.platform(), python=platform.python_version(), cpus=os.cpu_count())
    try:
        with open('/proc/cpuinfo') as fh:
            for line in fh:
                if line.startswith('model name'):
                    out['cpu'] = line.split(':', 1)[1].strip(); break
    except OSError:
        out['cpu'] = platform.processor() or platform.machine()
    try:
        import llvmlite.binding as ll
        out['llvm_cpu'] = ll.get_host_cpu_name()
    except Exception as e:
        out['llvm_cpu'] = f'unknown ({type(e).__name__})'
    try:
        import numba
        out['numba'] = numba.__version__
        out['numba_cpu_name'] = os.environ.get('NUMBA_CPU_NAME') or 'host'
    except Exception:
        pass
    try:
        import numpy as np
        from numpy._core._multiarray_umath import __cpu_features__ as feats
        out['numpy'] = np.__version__
        out['numpy_avx512'] = bool(feats.get('AVX512F')) and 'AVX512F' not in os.environ.get('NPY_DISABLE_CPU_FEATURES', '')
    except Exception:
        pass
    try:
        from threadpoolctl import threadpool_info
        out['blas'] = sorted({f"{i.get('internal_api')}:{i.get('architecture')}" for i in threadpool_info() if i.get('user_api') == 'blas'})
    except Exception:
        pass
    for k in ('NUMBA_CPU_NAME', 'NUMBA_CPU_FEATURES', 'NPY_DISABLE_CPU_FEATURES', 'OPENBLAS_CORETYPE', 'NUMBA_NUM_THREADS'):
        if os.environ.get(k):
            out.setdefault('env', {})[k] = os.environ[k]
    return out


def run_star(tic):
    """One upside-down Trackway star, with a fingerprint after every step."""
    from transit import data, periodic, pipeline, cli
    steps = []

    def note(name, value):
        if os.environ.get('SAME_NUMBERS_DUMP'):     # every number, for finding which one differs
            with open(f"{os.environ['SAME_NUMBERS_DUMP']}-{tic}-{len(steps)}.json", 'w') as fh:
                json.dump(_jsonable(value), fh, indent=0, sort_keys=True)
        steps.append(dict(step=name, fp=hashlib.sha256(json.dumps(_jsonable(value), sort_keys=True).encode()).hexdigest()[:12]))

    load0 = data.load
    prep0, spectra0, peaks0 = periodic.prep, periodic._spectra, periodic._peaks
    count = dict(prep=0, spectra=0, peaks=0, data=0)

    def load(t, *a, **k):
        L = load0(t, *a, **k)
        if int(t) == tic:
            if not count['data']:
                note('data', [L.get(k) for k in ('t', 'f', 's')]); count['data'] = 1
            L = dict(L); L['f'] = 2.0 - L['f']
        return L
    data.load = load


    def prep(*a, **k):
        r = prep0(*a, **k); count['prep'] += 1
        note(f"prep#{count['prep']}" + (' (invert)' if k.get('invert') else ''), r[:3])
        return r

    def spectra(*a, **k):
        r = spectra0(*a, **k); count['spectra'] += 1
        note(f"spectra#{count['spectra']}", r)
        return r

    def peaks(*a, **k):
        r = peaks0(*a, **k); count['peaks'] += 1
        note(f"peaks#{count['peaks']}", r)
        return r
    periodic.prep, periodic._spectra, periodic._peaks = prep, spectra, peaks
    tri0 = pipeline.triage_star

    def triage(rec, *a, **k):
        rows = tri0(rec, *a, **k)
        note('triage' + (' (invert)' if k.get('invert') else ''), rows)
        return rows
    pipeline.triage_star = triage
    pipeline.deep_periodic = lambda *a, **k: ([], {})
    try:
        res = cli.run(tic, out=os.path.join('/tmp', f'same-numbers-{tic}'), log=lambda *_: None, config='quick')
        sigs = res.get('signals') or []
        summary = [dict(P=round(float(s['vet']['P']), 6), above_cut=bool(s.get('above_cut'))) for s in sigs]
        note('result', sigs)
        return dict(tic=tic, steps=steps, result=res.get('result'), why=res.get('why'), signals=summary)
    except Exception as e:
        return dict(tic=tic, steps=steps, error=f'{type(e).__name__}: {e}'[:300])
    finally:
        data.load, periodic.prep, periodic._spectra, periodic._peaks, pipeline.triage_star = load0, prep0, spectra0, peaks0, tri0


def compare(paths):
    runs = [json.load(open(p)) for p in paths]
    tics = sorted({s['tic'] for r in runs for s in r['stars']})
    print('| machine | processor | compiled for | math kernels | ' + ' | '.join(f'TIC {t}' for t in tics) + ' |')
    print('|---|---|---|---|' + '---|' * len(tics))
    for p, r in zip(paths, runs):
        m = r['machine']
        cells = []
        for t in tics:
            s = next((s for s in r['stars'] if s['tic'] == t), None)
            cells.append('-' if s is None else (s.get('error') or hashlib.sha256(json.dumps(s['steps']).encode()).hexdigest()[:8]))
        print(f"| {os.path.basename(p)} | {m.get('cpu')} | {m.get('llvm_cpu')}/{m.get('numba_cpu_name')} | {', '.join(m.get('blas') or [])} | " + ' | '.join(cells) + ' |')
    for t in tics:
        groups = {}
        for p, r in zip(paths, runs):
            s = next((s for s in r['stars'] if s['tic'] == t), None)
            if s and 'steps' in s:
                groups.setdefault(json.dumps(s['steps']), []).append((p, s))
        if len(groups) < 2:
            print(f'\nTIC {t}: the same on every machine ({len(runs)})')
            continue
        lists = [json.loads(k) for k in groups]
        first = next((i for i in range(min(map(len, lists))) if len({json.dumps(l[i]) for l in lists}) > 1), None)
        print(f'\nTIC {t}: {len(groups)} different answers; first step that differs: '
              f"{lists[0][first]['step'] if first is not None else 'number of steps'}")
        for k, members in groups.items():
            s = members[0][1]
            print('   ', [os.path.basename(p) for p, _ in members], s.get('signals'))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    if argv is None:
        argv = sys.argv[1:]
    if argv[:1] == ['compare']:
        compare(argv[1:]); return 0
    ap.add_argument('--tic', type=int, action='append', required=True)
    ap.add_argument('--out', required=True)
    a = ap.parse_args(argv)
    try:
        from transit import progress
        progress.hide_library_notices()
    except Exception:
        pass
    import transit
    out = dict(machine=machine(), version=transit.__version__, stars=[run_star(t) for t in a.tic])
    with open(a.out, 'w') as fh:
        json.dump(out, fh, indent=1)
    print(json.dumps(out['machine']))
    for s in out['stars']:
        print(s['tic'], s.get('error') or s['signals'])
    return 0


if __name__ == '__main__':
    sys.exit(main())
