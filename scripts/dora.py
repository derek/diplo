"""DORA delivery numbers for DIPLO, drawn on the Strata page (docs/DORA.md).

DORA ("DevOps Research and Assessment") is the standard way to ask how well a team ships software with four numbers.
For DIPLO a "deployment" is an official release reaching PyPI. Everything comes from data this repository already
has: git history and tags, GitHub pull requests and workflow runs, and the upload times PyPI records.

    python3 scripts/dora.py collect --out dora/events.json [--keep old/events.json]   # needs `gh` and network
    python3 scripts/dora.py metrics dora/events.json --out dora/dora.json             # no network

`collect` writes what happened (raw events, merged with an older copy so history outlives GitHub's 90 days of
workflow-run records). `metrics` turns the events into the numbers (pure, tested in tests/test_dora.py).
Not measured is never a pass: anything missing is left out and listed under `left_out`.
"""
import argparse
import datetime
import json
import math
import os
import re
import subprocess
import sys
import urllib.request

REPO = os.environ.get('GITHUB_REPOSITORY', 'derek/diplo')
CHECK_WORKFLOWS = ('tests', 'trackway')          # the workflows that run on a release pull request and can block it
BLOCKING = ('failure', 'timed_out')              # cancelled = replaced by a newer push, startup_failure = GitHub, not a block
# release-please's pull requests and the bot's "start the candidates" / "official release" commits are the release
# itself, not changes waiting for one
RELEASE_TRAIN = re.compile(r'chore(\(main\))?: (release|start the)\b')
CONFIG_DIR = 'tools/transit/configs/'            # same rule as scripts/release_bot.py: what switches on new science


# ------------------------------------------------------------------------------------------------ small helpers
def parse_time(s):
    return datetime.datetime.fromisoformat(s.replace('Z', '+00:00'))


def hours(a, b):
    return (parse_time(b) - parse_time(a)).total_seconds() / 3600.0


def median(xs):
    xs = sorted(xs)
    if not xs:
        return None
    m = len(xs) // 2
    return xs[m] if len(xs) % 2 else (xs[m - 1] + xs[m]) / 2


def wilson(k, n, z=1.96):
    """95% range for a fraction k/n (Wilson), as the rest of the project quotes them (AGENTS.md)."""
    if not n:
        return None
    p = k / n
    d = 1 + z * z / n
    m = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [max(0.0, m - h), min(1.0, m + h)]


def norm_version(v):
    """'0.7.0-rc3' / 'v0.7.0rc3' -> '0.7.0rc3' (how PyPI spells it)."""
    return re.sub(r'^v', '', v.strip()).replace('-rc', 'rc')


def version_parts(v):
    m = re.fullmatch(r'(\d+)\.(\d+)\.(\d+)(?:rc(\d+))?', norm_version(v))
    if not m:
        return None
    a, b, c, rc = m.groups()
    return int(a), int(b), int(c), (int(rc) if rc else None)


def is_official(v):
    p = version_parts(v)
    return bool(p) and p[3] is None


def sort_key(v):
    a, b, c, rc = version_parts(v)
    return a, b, c, (10 ** 6 if rc is None else rc)


def is_science(files):
    """files = [(status, path)]. A new cutoff file in calibration/ or any change to a shipped config."""
    return any(p.startswith(CONFIG_DIR) or (p.startswith('calibration/') and s == 'A' and not p.endswith('REGISTRY.csv'))
               for s, p in files)


# ------------------------------------------------------------------------------------------------ the numbers
def compute(ev, now=None):
    """Events (see collect) -> the DORA numbers. Pure: no network, no clock unless `now` is None."""
    now = now or ev.get('fetched_utc') or datetime.datetime.now(datetime.timezone.utc).isoformat()
    left_out = []
    pypi = {norm_version(v): t for v, t in ev.get('pypi', {}).items() if version_parts(v)}
    versions = sorted(pypi, key=sort_key)
    official = [v for v in versions if is_official(v)]

    # 1. deployment frequency: official releases on PyPI
    gaps = [dict(label=official[i], days=round(hours(pypi[official[i - 1]], pypi[official[i]]) / 24, 2))
            for i in range(1, len(official))]
    deploy = dict(official=len(official), candidates=len(versions) - len(official), gaps=gaps)
    if len(official) >= 2:
        span_days = max(hours(pypi[official[0]], now) / 24, 1e-9)
        deploy['per_week'] = round((len(official) - 1) / (hours(pypi[official[0]], pypi[official[-1]]) / 24) * 7, 2) \
            if hours(pypi[official[0]], pypi[official[-1]]) > 0 else None
        deploy['first'] = pypi[official[0]]
        deploy['last'] = pypi[official[-1]]
        deploy['span_days'] = round(span_days, 1)
    else:
        deploy['per_week'] = None
        left_out.append('deployment frequency: fewer than two official releases on PyPI')

    # 2. lead time for changes: a change merging -> that change on PyPI
    per_release, waiting = {}, []
    first_upload = min(pypi.values(), default=None)
    for c in ev.get('changes', []):
        if first_upload and parse_time(c['merged']) < parse_time(first_upload):
            continue                      # built before DIPLO was on PyPI at all: not a change waiting for a release
        tags = [norm_version(t) for t in c.get('tags', []) if version_parts(t) and norm_version(t) in pypi]
        offs = sorted((t for t in tags if is_official(t)), key=lambda t: pypi[t])
        anyv = sorted(tags, key=lambda t: pypi[t])
        if not offs:
            waiting.append(c)
        if not anyv:
            continue
        if offs:
            r = per_release.setdefault(offs[0], dict(label=offs[0], to_official=[], to_first_pypi=[], science=[]))
            r['to_official'].append(hours(c['merged'], pypi[offs[0]]))
            r['to_first_pypi'].append(hours(c['merged'], pypi[anyv[0]]))
            if c.get('science'):
                r['science'].append(hours(c['merged'], pypi[offs[0]]))
    rel_rows = []
    for v in sorted(per_release, key=sort_key):
        r = per_release[v]
        rel_rows.append(dict(label=v, changes=len(r['to_official']), median_h=round(median(r['to_official']), 1),
                             max_h=round(max(r['to_official']), 1), first_pypi_median_h=round(median(r['to_first_pypi']), 1),
                             science_changes=len(r['science']),
                             science_median_h=round(median(r['science']), 1) if r['science'] else None))
    allx = [x for r in per_release.values() for x in r['to_official']]
    sci = [x for r in per_release.values() for x in r['science']]
    lead = dict(per_release=rel_rows, median_h=round(median(allx), 1) if allx else None, changes=len(allx),
                science_median_h=round(median(sci), 1) if sci else None, science_changes=len(sci),
                waiting=dict(changes=len(waiting),
                             oldest_h=round(max(hours(c['merged'], now) for c in waiting), 1) if waiting else 0,
                             science=sum(1 for c in waiting if c.get('science'))))
    if not allx:
        left_out.append('lead time: no change is on an official release yet')

    # 3. change failure rate: release pull requests (candidates and official) blocked by a failed check
    runs = [r for r in ev.get('runs', []) if r.get('name') in CHECK_WORKFLOWS and r.get('conclusion') in BLOCKING]
    attempts = []
    for a in sorted(ev.get('attempts', []), key=lambda a: a['created']):
        v = norm_version(a['version'])
        if not version_parts(v):
            continue
        fails = [r for r in runs if r.get('branch') == a.get('branch') and a['created'] <= r['created'] <= a['closed']]
        first = min((r['created'] for r in fails), default=None)
        attempts.append(dict(label=v, blocked=bool(fails), failed_runs=len(fails), first_failure=first,
                             on_pypi=pypi.get(v)))
    base = lambda v: '.'.join(v.split('rc')[0].split('.'))
    lines = {}
    for a in attempts:
        r = lines.setdefault(base(a['label']), dict(label=base(a['label']), attempts=0, blocked=0))
        r['attempts'] += 1
        r['blocked'] += a['blocked']
    nb, na = sum(a['blocked'] for a in attempts), len(attempts)
    # official versions that needed a later patch (same major.minor, higher patch number, rc or official)
    patched, patches = [], []
    for v in official:
        p = version_parts(v)
        later = [w for w in versions if version_parts(w)[:2] == p[:2] and version_parts(w)[2] > p[2]]
        if later:
            first = min(later, key=lambda w: pypi[w])
            patched.append(v)
            patches.append(dict(label=f'{v} -> {first}', hours=round(hours(pypi[v], pypi[first]), 1), kind='patched after release'))
    failure = dict(attempts=na, blocked=nb, rate=round(nb / na, 3) if na else None, range=wilson(nb, na),
                   per_release=list(lines.values()), official=len(official), patched=len(patched), patched_versions=patched)
    if not na:
        left_out.append('change failure rate: no release pull requests with run records')
    left_out.append('change failure rate counts the "tests" and "trackway" workflows on release pull requests; '
                    'the deep scorecard and "fable review" are commit statuses that GitHub keeps only for the latest commit, '
                    'so a block by them alone is not counted')

    # 4. time to restore: first blocking failure -> that release on PyPI; or a broken official release -> its patch
    incidents = []
    for a in attempts:
        if a['blocked']:
            if a['on_pypi']:
                incidents.append(dict(label=a['label'], hours=round(hours(a['first_failure'], a['on_pypi']), 1),
                                      kind='blocked before release'))
            else:
                left_out.append(f"time to restore: {a['label']} was blocked but is not on PyPI, so its restore time is not measured")
    incidents += patches
    restore = dict(incidents=incidents, median_h=round(median([i['hours'] for i in incidents]), 1) if incidents else None)

    left_out.append('"how long a found signal waits for a release" is left out: no record says which signals were '
                    'held up for a DIPLO fix, so it cannot be measured honestly yet')
    return dict(as_of=now, repo=ev.get('repo', REPO), deploy=deploy, lead=lead, failure=failure, restore=restore,
                left_out=left_out)


# ------------------------------------------------------------------------------------------------ collecting
def sh(*cmd):
    return subprocess.run(cmd, check=True, capture_output=True, text=True).stdout


def gh_json(path, **params):
    q = '&'.join(f'{k}={v}' for k, v in params.items())
    return json.loads(sh('gh', 'api', path + ('?' + q if q else '')))


def gh_pages(path, key, **params):
    out, page = [], 1
    while True:
        r = gh_json(path, per_page=100, page=page, **params)
        items = r[key] if key else r
        out += items
        if len(items) < 100:
            return out
        page += 1


def fetch_pypi(name='diplo'):
    with urllib.request.urlopen(f'https://pypi.org/pypi/{name}/json', timeout=30) as f:
        d = json.load(f)
    return {v: min(x['upload_time_iso_8601'] for x in files) for v, files in d['releases'].items() if files}


def collect(repo=REPO, keep=None, git_dir='.'):
    old = json.load(open(keep)) if keep and os.path.exists(keep) else {}
    ev = dict(old)
    ev['repo'] = repo
    ev['fetched_utc'] = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    pypi = dict(old.get('pypi', {}))
    pypi.update(fetch_pypi())
    ev['pypi'] = pypi

    # changes: every squash-merged pull request on main that is not a release commit, with the release tags that hold it
    if sh('git', '-C', git_dir, 'rev-parse', '--is-shallow-repository').strip() == 'true':
        sh('git', '-C', git_dir, 'fetch', '-q', '--unshallow', '--tags', 'origin', 'main')
    sh('git', '-C', git_dir, 'fetch', '-q', '--tags', 'origin', 'main')
    changes = {c['sha']: c for c in old.get('changes', [])}
    log = sh('git', '-C', git_dir, 'log', 'origin/main', '--first-parent', '--format=%H%x09%cI%x09%s').splitlines()
    for line in log:
        sha, when, subject = line.split('\t', 2)
        m = re.search(r'\(#(\d+)\)\s*$', subject)
        if RELEASE_TRAIN.match(subject):
            continue
        if sha not in changes or not changes[sha].get('science_known'):
            files = [tuple(x.split('\t', 1)) for x in
                     sh('git', '-C', git_dir, 'diff-tree', '--no-commit-id', '--name-status', '-r', sha).splitlines()]
            changes[sha] = dict(sha=sha, pr=int(m.group(1)) if m else None, title=subject, merged=when,
                                science=is_science(files), science_known=True)
        changes[sha]['tags'] = [t for t in sh('git', '-C', git_dir, 'tag', '--contains', sha).split() if version_parts(t)]
    ev['changes'] = sorted(changes.values(), key=lambda c: c['merged'])

    # release pull requests (one per candidate or official release) and the workflow runs that gated them
    prs = gh_pages('search/issues', 'items', q=f'repo:{repo}+is:pr+is:merged+%22chore(main):+release%22')
    attempts = {a['pr']: a for a in old.get('attempts', [])}
    for it in prs:
        n = it['number']
        m = re.search(r'release (\S+)$', it['title'])
        if not m or n in attempts:
            continue
        pr = gh_json(f'repos/{repo}/pulls/{n}')
        attempts[n] = dict(pr=n, version=m.group(1), created=it['created_at'], closed=pr['merged_at'] or it['closed_at'],
                           branch=pr['head']['ref'])
    ev['attempts'] = sorted(attempts.values(), key=lambda a: a['created'])
    runs = {r['id']: r for r in old.get('runs', [])}
    for branch in sorted({a['branch'] for a in ev['attempts']}):
        for r in gh_pages(f'repos/{repo}/actions/runs', 'workflow_runs', branch=branch):
            runs[r['id']] = dict(id=r['id'], name=r['name'], conclusion=r['conclusion'], created=r['created_at'], branch=branch)
    ev['runs'] = sorted(runs.values(), key=lambda r: r['created'])
    return ev


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    c = sub.add_parser('collect', help='gather the raw events (needs gh and network)')
    c.add_argument('--out', required=True)
    c.add_argument('--keep', help='an older events.json to merge with (history that GitHub no longer serves)')
    m = sub.add_parser('metrics', help='compute the numbers from events.json')
    m.add_argument('events')
    m.add_argument('--out', required=True)
    a = ap.parse_args(argv)
    if a.cmd == 'collect':
        ev = collect(keep=a.keep)
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        json.dump(ev, open(a.out, 'w'), indent=1)
        print('wrote', a.out)
    else:
        res = compute(json.load(open(a.events)))
        json.dump(res, open(a.out, 'w'), indent=1)
        print('wrote', a.out)


if __name__ == '__main__':
    sys.exit(main())
