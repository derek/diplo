#!/usr/bin/env python3
"""Reuse a finished deep scorecard when the science is the same (docs/RELEASING.md, "Speed").

First job of scorecard.yml. It gets the science fingerprint of the commit to score (scripts/science_fingerprint.py) and
looks at the earlier scorecard runs of this repository:

  * one finished and passed on a commit with the same fingerprint -> copy its record to this commit and stop (about
    2 minutes instead of about an hour); the numbers are the earlier run's, which is exact: same code, same cutoffs,
    same Transit Trials scorecard and baseline.
  * one still running for the same fingerprint -> wait for it and take its result (a push to main used to cancel the
    release candidate's scorecard and start it again from zero; 0.7.1 lost 3 hours that way on 5 Dec 2026).
  * none -> run the scorecard as before.

Before any of that it lets the branch settle (Derek, 6 Dec 2026): until the commit is SETTLE_MINUTES old it waits, and
if a newer push replaces the commit on its branch meanwhile, this run cancels itself before any slice starts (the
newer commit gets its own scorecard). In the 18 hours after the 5 Dec merge freeze, five scorecards (about 1,400 runner
minutes) were cancelled part-way by a push that came a few minutes later.

Never a pass unmeasured: an earlier run that failed, was cancelled, could not be measured or whose record has expired is
not reused; a waiting job that sees its run end any other way than passed runs the scorecard itself.

The fingerprint travels in the "deep scorecard" status text of every scored commit as `[fp 0123456789abcdef]`.
"""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import time

CONTEXT = 'deep scorecard'
FP_RE = re.compile(r'\[fp ([0-9a-f]{16})\]')
MAX_CANDIDATES = 60
SETTLE_MINUTES = 20        # a commit this old with no newer push on its branch is scored


def gh(path, method='GET', fields=None, raw=False):
    cmd = ['gh', 'api', '-X', method, path]
    for k, v in (fields or {}).items():
        cmd += ['-f', f'{k}={v}']
    r = subprocess.run(cmd, capture_output=True, text=not raw, timeout=300)
    if r.returncode != 0:
        raise RuntimeError(f'gh api {path}: {(r.stderr if not raw else r.stderr.decode())[:300]}')
    return r.stdout if raw else (json.loads(r.stdout) if r.stdout.strip() else None)


def parse_fp(description):
    m = FP_RE.search(description or '')
    return m.group(1) if m else None


def classify(description, state, run_finished, fp):
    """'done' (passed, same science), 'running' (an owner still working on the same science) or None."""
    if parse_fp(description) != fp:
        return None
    if state == 'success':
        return 'done'
    if state == 'pending' and not run_finished and not (description or '').startswith(('waiting', 'looking')):
        return 'running'
    return None


def status_text(kind, fp, other=''):
    """The status description (GitHub keeps 140 characters), ending in the fingerprint tag."""
    text = {'passed': 'nothing worse than the Transit Trials baseline',
            'reused': f'nothing worse than the Transit Trials baseline (same science as {other})',
            'waiting': f'waiting for the scorecard of {other}: same science',
            'running': 'Transit Trials deep scorecard against this commit: running',
            'looking': 'looking for an earlier scorecard of the same science',
            'settling': f'waiting until the branch has had no new push for {other} minutes',
            'replaced': 'not run: a newer commit replaced this one before its scorecard started'}[kind]
    tag = f' [fp {fp}]'
    return text[:139 - len(tag)] + tag


def set_status(repo, sha, state, text, url):
    gh(f'repos/{repo}/statuses/{sha}', 'POST', dict(state=state, context=CONTEXT, description=text, target_url=url))


def sha_of(title):
    m = re.fullmatch(r'deep scorecard ([0-9a-f]{40})', title or '')
    return m.group(1) if m else None


def scan(repo, my_sha, my_run, fp):
    """('done', sha, run_id) | ('running', sha, run_id) | (None, None, None): the best earlier run for this fingerprint."""
    runs = gh(f'repos/{repo}/actions/workflows/scorecard.yml/runs?per_page=100')['workflow_runs']
    seen, running = set(), None
    for r in runs:
        sha = sha_of(r['display_title'])
        if not sha or sha == my_sha or r['id'] == my_run or sha in seen:
            continue
        seen.add(sha)
        if len(seen) > MAX_CANDIDATES:
            break
        status = next((s for s in gh(f'repos/{repo}/commits/{sha}/statuses?per_page=100') or [] if s['context'] == CONTEXT), None)
        if not status:
            continue
        # a scorecard's runs are one run per part: the newest of them says whether the commit is still being scored
        finished = all(x['status'] == 'completed' for x in runs if sha_of(x['display_title']) == sha)
        kind = classify(status.get('description'), status['state'], finished, fp)
        if kind == 'done':
            ok = next((x['id'] for x in runs if sha_of(x['display_title']) == sha and x['conclusion'] == 'success'), None)
            if ok:
                return 'done', sha, ok
        if kind == 'running' and running is None:
            running = ('running', sha, r['id'])
    return running or (None, None, None)


def supersede(repo, my_sha, my_run):
    """Cancel scorecard runs for commits that no open pull request has as its head any more (a newer push replaced
    them): they used to be cancelled by the workflow's concurrency rule, which is now per commit so that a run is not
    killed when the newer commit has the same science. The caller runs this only when it is not waiting for one."""
    heads = {p['head']['sha'] for p in gh_pages(f'repos/{repo}/pulls?state=open') or []}
    for r in gh(f'repos/{repo}/actions/workflows/scorecard.yml/runs?per_page=100')['workflow_runs']:
        sha = sha_of(r['display_title'])
        if not sha or sha == my_sha or sha in heads or r['id'] == my_run or r['status'] == 'completed':
            continue
        print(f'Cancelling run {r["id"]} for {sha[:7]}: no open pull request has it as its head any more.')
        try:
            gh(f"repos/{repo}/actions/runs/{r['id']}/cancel", 'POST')
            set_status(repo, sha, 'error', 'cancelled: a newer commit replaced it', r['html_url'])
        except Exception as e:
            print(f'  could not cancel: {e}')


def _age_minutes(repo, sha, now=None):
    d = gh(f'repos/{repo}/commits/{sha}')['commit']['committer']['date']
    t = datetime.datetime.fromisoformat(d.replace('Z', '+00:00'))
    return ((now or datetime.datetime.now(datetime.timezone.utc)) - t).total_seconds() / 60


def _branch_head(repo, ref):
    return gh(f'repos/{repo}/branches/{ref}')['commit']['sha']


def settle(repo, sha, ref, minutes=SETTLE_MINUTES, poll_seconds=60, age=None, head=None, sleep=time.sleep, say=print):
    """Wait until the commit is `minutes` old. Returns 'replaced' if its branch moved to a newer commit meanwhile,
    else 'settled'. Anything that cannot be read counts as settled: then the scorecard runs, as before (never a pass)."""
    age = age or (lambda: _age_minutes(repo, sha))
    head = head or (lambda: _branch_head(repo, ref))
    told = False
    while True:
        try:
            if ref and head() != sha:
                return 'replaced'
            left = minutes - age()
        except Exception as e:
            say(f'Could not check the branch ({e}): scoring this commit now.')
            return 'settled'
        if left <= 0:
            return 'settled'
        if not told:
            say(f'The commit is {minutes - left:.0f} minutes old: waiting up to {left:.0f} more for a newer push.')
            told = True
        sleep(min(poll_seconds, max(left * 60, 1)))


def cancel_self(repo, sha, run_id, run_url, fp):
    """A newer commit replaced this one: say so on this commit and cancel this run before any slice starts."""
    set_status(repo, sha, 'error', status_text('replaced', fp), run_url)
    gh(f'repos/{repo}/actions/runs/{run_id}/cancel', 'POST')
    time.sleep(300)                                       # let the cancel land (if it does not, the run goes on as before)
    raise SystemExit('cancelled: a newer commit replaced this one')


def gh_pages(path):
    out, page = [], 1
    while True:
        items = gh(f'{path}&per_page=100&page={page}') or []
        out += items
        if len(items) < 100:
            return out
        page += 1


def record_of(repo, sha, outdir):
    """Download the 'deep-scorecard' record of the newest successful run on this commit. Returns the folder or None."""
    runs = gh(f'repos/{repo}/actions/workflows/scorecard.yml/runs?per_page=100')['workflow_runs']
    for r in runs:
        if sha_of(r['display_title']) != sha or r['conclusion'] != 'success':
            continue
        arts = gh(f"repos/{repo}/actions/runs/{r['id']}/artifacts")['artifacts']
        art = next((a for a in arts if a['name'] == 'deep-scorecard' and not a['expired']), None)
        if not art:
            continue
        zpath = os.path.join(outdir, 'ref.zip')
        os.makedirs(outdir, exist_ok=True)
        open(zpath, 'wb').write(gh(f"repos/{repo}/actions/artifacts/{art['id']}/zip", raw=True))
        subprocess.run(['unzip', '-q', '-o', zpath, '-d', os.path.join(outdir, 'ref')], check=True)
        return os.path.join(outdir, 'ref'), r
    return None, None


def reuse(repo, sha, ref, run_id, run_url, fp, ref_sha, outdir):
    """Copy the earlier record to this commit. Returns True if it was usable (it passed, and every part is there)."""
    folder, r = record_of(repo, ref_sha, outdir)
    if not folder:
        return False
    try:
        meta = json.load(open(os.path.join(folder, 'meta.json')))
        table = open(os.path.join(folder, 'table.md')).read()
        json.load(open(os.path.join(folder, 'scorecard.json')))
    except (OSError, ValueError):
        return False
    if not meta.get('passed'):
        return False
    final = os.path.join(outdir, 'out')
    os.makedirs(final, exist_ok=True)
    for name in ('scorecard.json', 'table.md'):
        open(os.path.join(final, name), 'w').write(open(os.path.join(folder, name)).read())
    meta.update(diplo_sha=sha, diplo_ref=ref, run_id=str(run_id), run_url=run_url, reused_from=meta.get('reused_from') or dict(
        sha=meta.get('diplo_sha'), run_url=meta.get('run_url')), science_fingerprint=fp, passed=True)
    json.dump(meta, open(os.path.join(final, 'meta.json'), 'w'), indent=1)
    src = meta['reused_from']
    set_status(repo, sha, 'success', status_text('reused', fp, (src.get('sha') or '?')[:7]), run_url)
    n = None
    if ref:
        prs = gh(f"repos/{repo}/pulls?state=open&head={repo.split('/')[0]}:{ref}") or []
        n = prs[0]['number'] if prs else None
    if n:
        body = (f"**Deep scorecard: nothing worse than the Transit Trials baseline, reused** ([run]({run_url}), commit {sha[:7]}). "
                f"Everything that can move a number (code, cutoffs, Transit Trials' scorecard and baseline) is the same as on "
                f"commit {(src.get('sha') or '?')[:7]} ([its run]({src.get('run_url')})), so its finished result is this "
                f"commit's result; nothing was run again (fingerprint `{fp}`, docs/RELEASING.md).\n\n{table}\n\n---\n"
                "_Posted by the release bot's deep scorecard (docs/RELEASING.md)_")
        gh(f'repos/{repo}/issues/{n}/comments', 'POST', dict(body=body))
    return True


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--repo', required=True)
    ap.add_argument('--sha', required=True)
    ap.add_argument('--ref', default='')
    ap.add_argument('--run-id', required=True)
    ap.add_argument('--run-url', required=True)
    ap.add_argument('--fp', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--wait-minutes', type=int, default=330)
    ap.add_argument('--poll-seconds', type=int, default=120)
    ap.add_argument('--settle-minutes', type=int, default=SETTLE_MINUTES)
    a = ap.parse_args(argv)

    def say(msg):
        print(msg, flush=True)

    if a.settle_minutes > 0:
        try:
            set_status(a.repo, a.sha, 'pending', status_text('settling', a.fp, a.settle_minutes), a.run_url)
        except Exception as e:
            say(f'status not set: {e}')
        if settle(a.repo, a.sha, a.ref, a.settle_minutes, say=say) == 'replaced':
            say('A newer commit replaced this one on its branch: its own scorecard scores it. Cancelling this run.')
            cancel_self(a.repo, a.sha, a.run_id, a.run_url, a.fp)
    started, last = time.time(), None
    try:
        set_status(a.repo, a.sha, 'pending', status_text('looking', a.fp), a.run_url)
        while True:
            kind, ref_sha, ref_run = scan(a.repo, a.sha, int(a.run_id), a.fp)
            if kind == 'done':
                say(f'Same science as {ref_sha[:7]} (run {ref_run}), which passed.')
                if reuse(a.repo, a.sha, a.ref, a.run_id, a.run_url, a.fp, ref_sha, a.out):
                    say('Reused its record: nothing is run again.')
                    return emit(True)
                say('Its record could not be used (expired or incomplete): running the scorecard.')
                break
            if kind == 'running' and time.time() - started < a.wait_minutes * 60:
                if last != ref_sha:
                    say(f'Same science as {ref_sha[:7]}, whose scorecard is still running: waiting for it.')
                    set_status(a.repo, a.sha, 'pending', status_text('waiting', a.fp, ref_sha[:7]), a.run_url)
                    last = ref_sha
                time.sleep(a.poll_seconds)
                continue
            break
    except Exception as e:                                    # anything unexpected: run the scorecard, never a pass
        say(f'Could not look for an earlier scorecard ({e}): running the scorecard.')
    try:
        set_status(a.repo, a.sha, 'pending', status_text('running', a.fp), a.run_url)
        supersede(a.repo, a.sha, int(a.run_id))
    except Exception as e:
        say(f'status or cancel not done: {e}')
    return emit(False)


def emit(reused):
    out = os.environ.get('GITHUB_OUTPUT')
    if out:
        open(out, 'a').write(f"reused={'true' if reused else 'false'}\n")
    print(f'reused={reused}')


if __name__ == '__main__':
    main()
