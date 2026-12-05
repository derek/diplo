"""Spread TRICERATOPS's runs over helper machines (ROADMAP "Speed work", batch 2; docs/FAST_TRICERATOPS.md).

Off unless DIPLO_TRICERATOPS_FANOUT is set. Nothing here can change a result or make a score worse:
  - a helper gets only the star, its sectors, the dip depth, the apertures, the neighbours to leave out and the light
    curve points; it sets the star up itself (from the saved copy when it has one) and runs the same calc_probs;
  - each helper reports a fingerprint of the star table it ran on; answers whose fingerprint differs from the main
    machine's are thrown away;
  - any run a helper did not deliver in time (it failed, was slow, or the service is off) is run on the main machine,
    so the worst case is the old time plus the wait.

The only way to reach helpers so far is GitHub Actions (`github`: the workflow triceratops-helpers.yml, started
through the API with the job's own token). Without it DIPLO works exactly as before: plain Python on any machine.
"""
import base64
import hashlib
import json
import os
import time
import urllib.error
import urllib.request
import uuid
import zlib

import numpy as np

MARK = 'DIPLO-TRICERATOPS-RUNS '        # the line a helper prints its answers on


# ---- what a helper needs, and how to check it ran on the same star setup ----

def pack(obj):
    return base64.b64encode(zlib.compress(json.dumps(obj, separators=(',', ':')).encode(), 9)).decode()


def unpack(text):
    return json.loads(zlib.decompress(base64.b64decode(text)).decode())


def fingerprint(T):
    """A hash of everything about the star setup that calc_probs reads: the star table (after calc_depths and any
    neighbours left out) and the set of field stars. Same fingerprint, same calculation."""
    h = hashlib.sha256()
    cols = [c for c in T.stars.columns]
    h.update(T.stars[cols].to_csv(index=False, float_format='%.17g').encode())
    bg = getattr(T, 'trilegal_fname', None)
    if isinstance(bg, str) and os.path.exists(bg):
        with open(bg, 'rb') as f:              # row order is not part of it: the Gaia archive returns the same
            lines = f.read().splitlines()       # field stars in any order (seen 5 Dec 2026), and the tool draws
        h.update(b'\n'.join(lines[:1] + sorted(lines[1:])))   # from them at random either way
    return h.hexdigest()[:20]


def _arr(a):
    return np.asarray(a, float).tolist()


def spec(tic, sectors, search_radius, depth, apertures, phases, args, setup=None):
    """phases: [(label, n_runs, neighbour IDs left out from this phase on, fingerprint of the main machine's setup
    for this phase)], in order. setup: the name (a SHA-256) of the main machine's own star setup in the store
    (ghstore, DIPLO 0.7.2), when it could be saved there; a helper then uses it instead of building its own."""
    a = dict(args)
    for k in ('time', 'flux_0'):
        a[k] = _arr(a[k])
    out = dict(v=1, tic=int(tic), sectors=[int(s) for s in sectors], search_radius=int(search_radius),
               depth=float(depth), apertures=[np.asarray(x).astype(int).tolist() for x in apertures],
               phases=[[str(lab), int(n), [str(d) for d in drop], str(fp)] for lab, n, drop, fp in phases], args=a)
    if setup:
        out['setup'] = str(setup)
    return out


def _setup_name(sha):
    return f'triceratops/setups/{sha}.pkl.gz'


def share_setup(T, store):
    """Save the main machine's star setup (after calc_depths) where helpers can read it: its name, or None.
    5 Dec 2026: helpers that built their own setup from the archives got a slightly different one 2 times in 4, and
    those answers could not be used. A shared copy makes every helper's setup the main machine's, byte for byte."""
    if store is None:
        return None
    import gzip, pickle
    from . import ghstore
    try:
        bg = getattr(T, 'trilegal_fname', None)
        background = None
        if isinstance(bg, str) and os.path.exists(bg):
            with open(bg, 'rb') as f:
                background = f.read()
        blob = gzip.compress(pickle.dumps(dict(target=T, background=background)), 6, mtime=0)
    except Exception as ex:
        print(f'TRICERATOPS setup not shared with helpers ({type(ex).__name__}: {ex})', file=__import__('sys').stderr)
        return None
    sha = hashlib.sha256(blob).hexdigest()
    return sha if ghstore.safe_put(store, _setup_name(sha), blob) else None


def shared_setup(sha, store):
    """The main machine's setup named `sha`, checked against its name: a target ready for calc_probs, or None."""
    if not sha or store is None:
        return None
    import gzip, pickle, tempfile
    from . import ghstore
    blob = ghstore.safe_get(store, _setup_name(sha))
    if not blob or hashlib.sha256(blob).hexdigest() != sha:     # missing or not the file the main machine meant
        return None
    saved = pickle.loads(gzip.decompress(blob))
    T = saved['target']
    if saved.get('background') is not None:
        d = tempfile.mkdtemp(prefix='diplo-triceratops-')
        T.trilegal_fname = os.path.join(d, 'gaia_background.csv')
        with open(T.trilegal_fname, 'wb') as f:
            f.write(saved['background'])
    return T


def shares(n, machines):
    """Split n runs over `machines` (the main machine is the last share): as even as possible."""
    base, extra = divmod(int(n), int(machines))
    return [base + (1 if i < extra else 0) for i in range(machines)]


# ---- the helper side ----

def helper(spec_text, index, helpers):
    """Run this helper's share of each phase and print the answers on one line. Returns the answer dict."""
    from . import vetters
    import contextlib, io
    sp = unpack(spec_text)
    out = dict(index=int(index), phases=[], error=None)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            vetters._patch_triceratops()
            import triceratops.triceratops as tr
            from . import ghstore
            T = shared_setup(sp.get('setup'), ghstore.backend())   # the main machine's own setup, when shared
            out['setup'] = 'shared' if T is not None else 'own'
            if T is None:                                          # as before: set the star up here
                T, _ = vetters.triceratops_target(tr, sp['tic'], sp['sectors'], sp['search_radius'])
                T.calc_depths(tdepth=sp['depth'], all_ap_pixels=[np.array(a) for a in sp['apertures']])
        args = dict(sp['args'])
        for k in ('time', 'flux_0'):
            args[k] = np.asarray(args[k], float)
        workers = vetters.triceratops_workers()
        for lab, n, drop, _ in sp['phases']:
            if drop:
                T.stars.loc[T.stars['ID'].astype(str).isin(drop), 'tdepth'] = 0.0
            mine = shares(n, helpers + 1)[int(index)]
            finger = fingerprint(T)
            with contextlib.redirect_stdout(io.StringIO()):
                runs = vetters.run_many(T, args, mine, workers)
            out['phases'].append([lab, finger, [[r[0], r[1], _arr(r[2]), r[3], r[4]] for r in runs]])
    except Exception as ex:
        out['error'] = f'{type(ex).__name__}: {ex}'[:300]
    print(MARK + pack(out), flush=True)
    return out


def parse(log_text):
    """The answers in a helper's log, or None."""
    for line in (log_text or '').splitlines():
        i = line.find(MARK)
        if i >= 0:
            return unpack(line[i + len(MARK):].strip())
    return None


def usable(ans, sp):
    """Runs from one helper's answer that may be used: {phase label: [(FPP, NFPP, probs, top, log)]}, or {}."""
    if not ans or ans.get('error'):
        return {}
    want = {lab: fp for lab, _, _, fp in sp['phases']}
    got = {}
    for lab, finger, runs in ans.get('phases', []):
        if want.get(lab) != finger:             # set up differently from the main machine: not used
            return {}
        got[lab] = [(float(r[0]), float(r[1]), np.asarray(r[2], float), r[3], r[4]) for r in runs]
    return got


# ---- GitHub Actions ----

class _NoAuthRedirect(urllib.request.HTTPRedirectHandler):
    """Log downloads redirect to a signed storage address that refuses our token: drop it on redirect."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None:
            new.remove_header('Authorization')
        return new


class GitHub:
    """Start triceratops-helpers.yml for one score and read its helpers' answers back from their job logs."""
    workflow = 'triceratops-helpers.yml'

    def __init__(self, repo=None, token=None, ref=None, api=None):
        self.repo = repo or os.environ.get('GITHUB_REPOSITORY')
        self.token = token or os.environ.get('GH_TOKEN') or os.environ.get('GITHUB_TOKEN')
        self.ref = ref or os.environ.get('DIPLO_TRICERATOPS_HELPER_REF') or os.environ.get('GITHUB_HEAD_REF') \
            or os.environ.get('GITHUB_REF_NAME') or 'main'
        self.sha = os.environ.get('GITHUB_SHA', '')
        self.api = api or os.environ.get('GITHUB_API_URL', 'https://api.github.com')
        self.opener = urllib.request.build_opener(_NoAuthRedirect())

    def ready(self):
        return bool(self.repo and self.token)

    def _call(self, method, path, body=None, raw=False):
        req = urllib.request.Request(self.api + path, method=method,
                                     data=None if body is None else json.dumps(body).encode(),
                                     headers={'Authorization': f'Bearer {self.token}',
                                              'Accept': 'application/vnd.github+json',
                                              'X-GitHub-Api-Version': '2022-11-28'})
        with self.opener.open(req, timeout=60) as r:
            data = r.read()
        if raw:
            return data.decode('utf-8', 'replace')
        return json.loads(data) if data else {}

    def start(self, spec_text, helpers):
        tag = uuid.uuid4().hex[:12]
        self._call('POST', f'/repos/{self.repo}/actions/workflows/{self.workflow}/dispatches',
                   dict(ref=self.ref, inputs=dict(spec=spec_text, helpers=str(int(helpers)), tag=tag, sha=self.sha)))
        return dict(tag=tag, run=None, started=time.time())

    def _find_run(self, h):
        runs = self._call('GET', f'/repos/{self.repo}/actions/workflows/{self.workflow}/runs?event=workflow_dispatch'
                                 f'&per_page=30')['workflow_runs']
        for r in runs:
            if h['tag'] in (r.get('display_title') or r.get('name') or ''):
                return r['id']
        return None

    def collect(self, h, deadline):
        """Wait (until `deadline`, a time.time()) for the helpers' run to finish; their answers (any may be None)."""
        while time.time() < deadline:
            try:
                if h['run'] is None:
                    h['run'] = self._find_run(h)
                if h['run'] is not None:
                    run = self._call('GET', f'/repos/{self.repo}/actions/runs/{h["run"]}')
                    if run.get('status') == 'completed':
                        jobs = self._call('GET', f'/repos/{self.repo}/actions/runs/{h["run"]}/jobs?per_page=100')['jobs']
                        out = []
                        for j in jobs:
                            try:
                                out.append(parse(self._call('GET', f'/repos/{self.repo}/actions/jobs/{j["id"]}/logs',
                                                            raw=True)))
                            except (urllib.error.URLError, OSError, ValueError):
                                out.append(None)
                        return out
            except (urllib.error.URLError, OSError, ValueError, KeyError):
                pass
            time.sleep(20)
        return []

    def cancel(self, h):
        try:
            if h.get('run') is None:
                h['run'] = self._find_run(h)
            if h.get('run') is not None:
                self._call('POST', f'/repos/{self.repo}/actions/runs/{h["run"]}/cancel')
        except Exception:
            pass


def backend():
    """The helper service named by DIPLO_TRICERATOPS_FANOUT and its helper count, or (None, 0)."""
    kind = os.environ.get('DIPLO_TRICERATOPS_FANOUT', '').strip().lower()
    n = int(os.environ.get('DIPLO_TRICERATOPS_HELPERS', '4') or 0)
    if kind == 'github' and n > 0:
        gh = GitHub()
        if gh.ready():
            return gh, n
    return None, 0


if __name__ == '__main__':          # a helper machine: python -m transit.fanout <index> <helpers>, spec in $SPEC
    import sys
    ans = helper(os.environ['SPEC'], int(sys.argv[1]), int(sys.argv[2]))
    print('helper', ans['index'], 'error:', ans['error'] or 'none', '| setup:', ans.get('setup'),
          '| runs:', {lab: len(runs) for lab, _, runs in ans['phases']}, file=sys.stderr)
