"""The release bot: merges green pull requests and moves releases along by itself (Derek, 2 Dec 2026).

Think of Lighthouse CI with a performance budget: a build that stays inside the budget ships without anyone
clicking deploy, and a build that breaks it waits for a person. Here the budget is the Transit Trials deep
scorecard's "never get worse" rule (docs/RELEASING.md).

    python3 scripts/release_bot.py sweep          # what .github/workflows/release-bot.yml runs
    python3 scripts/release_bot.py sweep --dry-run

One sweep does, in order:
1. Release train. When release-please proposes an official version that has had no release candidate yet, it pushes
   the "start the release candidates" commit (Release-As: X.Y.Z-rc1). When the newest release is a candidate that is
   on PyPI and nothing new is waiting, it pushes the "official release" commit (no wait for a nightly run since
   5 Dec 2026; the official release pull request runs every check itself) (Release-As: X.Y.Z). Never for 1.0 or later: those stay Derek's.
2. Each open pull request from this repository that is not a draft and has no `hold` label:
   - ordinary pull request: the tests workflow passed on its newest commit; if it touches code, cutoffs or
     dependencies, the deep scorecard passed on that commit too (the bot starts it once the tests are green);
     if it is a science change (a new calibration file or a shipped config), no other science change has merged
     since the last official release ("one science change per release");
   - release-please's pull request: the "release checks" passed; a release candidate also needs the latest nightly
     run on main not to have failed; an official version needs a release candidate of it, the deep scorecard on the
     release commit, and a version below 1.0.
   Then it squash-merges exactly the commit that was checked and starts release-please on main.

Nothing is counted as a pass that was not measured: a missing check, a check still running or a scorecard that could
not finish all mean "wait". The repository variable RELEASE_BOT=off stops the bot entirely.
"""
import argparse
import base64
import datetime
import json
import os
import re
import subprocess
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

REPO = os.environ.get('GITHUB_REPOSITORY', 'derek/diplo')
RELEASE_BRANCH = 'release-please--'
SCORECARD_STATUS = 'deep scorecard'
SCIENCE_STATUS = 'one science change per release'
REVIEW_STATUS = 'fable review'            # a science change also needs Claude Fable's review (docs/FABLE_REVIEW.md)
REVIEW_ANSWERED = 'review-answered'       # label: Derek has read a blocking review and answers it
RELEASE_STATUS = 'release checks'
TRACKWAY_STATUS = 'trackway'               # set by trackway.yml on the release branch: science numbers not worse (Derek, 5 Dec 2026)

# A change to any of these can move a result, so it needs the deep scorecard before it merges.
SCORECARD_PATHS = ('tools/', 'calibration/', 'pyproject.toml')
# These switch on new science (AGENTS.md: "switched on only through a new frozen cutoff file and a new shipped
# config version"), so only one of them may land per release.
CONFIG_DIR = 'tools/transit/configs/'


# ---------------------------------------------------------------- pure rules (tested in tests/test_release_bot.py)

def parse_version(v):
    """'0.5.0-rc1' or 'v0.5.0rc1' -> (0, 5, 0, 1); an official version sorts after its candidates (rc = inf)."""
    m = re.fullmatch(r'v?(\d+)\.(\d+)\.(\d+)(?:-?rc(\d+))?', v.strip())
    if not m:
        return None
    a, b, c, rc = m.groups()
    return int(a), int(b), int(c), (int(rc) if rc else float('inf'))


def is_rc(v):
    p = parse_version(v)
    return bool(p) and p[3] != float('inf')


def base_version(v):
    a, b, c, _ = parse_version(v)
    return f'{a}.{b}.{c}'


def pypi_name(v):
    """release-please's '0.5.0-rc1' is '0.5.0rc1' on PyPI."""
    return v.replace('-rc', 'rc')


def needs_scorecard(files):
    return any(f['filename'].startswith(SCORECARD_PATHS) for f in files)


def science_files(files):
    """The files in a change that switch on new science: a new cutoff file or a changed shipped config."""
    out = []
    for f in files:
        name, status = f['filename'], f.get('status', 'modified')
        if name.startswith('calibration/') and name.endswith('.yaml') and status == 'added':
            out.append(name)
        elif name.startswith(CONFIG_DIR):
            out.append(name)
    return out


def train_step(tags, proposed, pending_release_as, publish_failed):
    """What the release train should push next, or None.

    tags: every release tag (v0.5.0-rc1, v0.5.0, ...); proposed: the version on release-please's open pull request,
    or None; pending_release_as: a Release-As commit is already on main since the last release (wait for
    release-please); publish_failed: the newest release's PyPI upload (its publish workflow, which re-runs the install tests first) ended in failure. The bot assumes that re-test will pass and does not wait for the upload (Derek, 5 Dec 2026: "assume it will pass and get the next release rolling"); a failure stops the next step instead. (Until 5 Dec 2026 a
    passing nightly run that included the candidate was needed too, which could cost a day; Derek: "Let's absolutely
    get rid of" it. The official release pull request runs every check itself, so nothing is skipped.)
    Returns ('start-rc', '0.6.0-rc1') or ('promote', '0.5.0') or None.
    """
    if pending_release_as:
        return None
    versions = sorted((t for t in tags if parse_version(t)), key=parse_version)
    if proposed and not is_rc(proposed):
        x = base_version(proposed)
        if parse_version(x)[0] >= 1:
            return None                                     # 1.0 and later: Derek
        if not any(is_rc(t) and base_version(t) == x for t in versions):
            return ('start-rc', f'{x}-rc1')
        return None                                         # already promoted: the release PR handles it
    if proposed:                                            # a newer candidate is still waiting to be released
        return None
    if not versions or not is_rc(versions[-1]):
        return None
    x = base_version(versions[-1])
    if parse_version(x)[0] >= 1 or publish_failed:
        return None
    return ('promote', x)


FREEZE_PASS_LABEL = 'release-fix'          # a pull request carrying this label may merge while a release is frozen


def freeze_reason(tags, proposed, release_pr_held=False, freeze_on=True):
    """Why ordinary merges must wait right now, or None.

    A release is "in flight" from the moment the bot starts its release candidates until the official version is
    tagged: release-please proposes a candidate (X.Y.Z-rcN), or the newest release is a candidate that has not become
    official yet (the bot promotes it, and the official release pull request merges). Every merge to main in that
    window rebuilds the pull request and starts the checks again (0.7 reached rc4 that way, 5 Dec 2026), so other pull
    requests queue for the next release instead (Derek, 5 Dec 2026: yes). A pull request that fixes the release itself
    carries the label `release-fix`; setting RELEASE_FREEZE=off lifts the rule; a draft or `hold` on the release pull
    request (a person has taken over) lifts it too, so a stuck release can never lock the repository."""
    if not freeze_on or release_pr_held:
        return None
    versions = sorted((t for t in tags if parse_version(t)), key=parse_version)
    if proposed and is_rc(proposed):
        return f'release candidate {proposed} is being checked: other merges wait for the next release'
    if versions and is_rc(versions[-1]) and parse_version(base_version(versions[-1]))[0] < 1:
        return f'{versions[-1]} is not official yet: other merges wait for the next release'
    return None


def ordinary_pr_verdict(pr, files, tests_ok, scorecard_state, other_science_since_release, review_state='success',
                        frozen=None):
    """('merge' | 'wait' | 'start-scorecard', why) for a pull request that is not release-please's.

    review_state is the "fable review" status; only a science change needs it (a person's `review-answered` label
    also lifts a blocking review). The default means "not asked for", so callers that never pass it are unchanged."""
    if pr.get('draft'):
        return 'wait', 'draft'
    if any(lb['name'] == 'hold' for lb in pr.get('labels', [])):
        return 'wait', 'labelled hold'
    if pr['head']['repo'] is None or pr['head']['repo']['full_name'] != REPO:
        return 'wait', 'from a fork: a person merges it'
    if pr['head']['ref'].startswith(RELEASE_BRANCH):
        return 'wait', 'release pull request'
    if tests_ok is None:
        return 'wait', 'tests not finished (or not run) on the newest commit'
    if not tests_ok:
        return 'wait', 'tests failed'
    sci = science_files(files)
    if sci and other_science_since_release:
        return 'wait', (f'science change ({", ".join(sci)}) but {other_science_since_release} already merged since '
                        'the last official release: one science change per release')
    if needs_scorecard(files):
        if scorecard_state is None:
            return 'start-scorecard', 'touches code, cutoffs or dependencies: deep scorecard needed'
        if scorecard_state != 'success':
            return 'wait', f'deep scorecard {scorecard_state}'
    if sci and review_state != 'success' and not any(lb['name'] == REVIEW_ANSWERED for lb in pr.get('labels', [])):
        return 'wait', f'fable review {review_state or "not started"}'
    if frozen and not any(lb['name'] == FREEZE_PASS_LABEL for lb in pr.get('labels', [])):
        return 'wait', f'frozen: {frozen}'
    return 'merge', 'every check passed'


def release_pr_verdict(pr, version, release_state, scorecard_state, nightly, tags, trackway_state='success',
                      publish_failed=False):
    """('merge' | 'wait' | 'start-scorecard', why) for release-please's pull request."""
    if pr.get('draft'):
        return 'wait', 'draft'
    if any(lb['name'] == 'hold' for lb in pr.get('labels', [])):
        return 'wait', 'labelled hold'
    if parse_version(version) is None:
        return 'wait', f'cannot read the version {version!r}'
    if publish_failed:
        return 'wait', 'the previous release failed to publish to PyPI: look at it first (an issue was opened)'
    if parse_version(version)[0] >= 1:
        return 'wait', f'{version} is 1.0 or later: Derek merges it after professional review'
    if release_state != 'success':
        return 'wait', f'release checks {release_state or "not started"}'
    if trackway_state is None:
        return 'start-trackway', 'Trackway (the release benchmark) has not run on this commit'
    if trackway_state != 'success':
        return 'wait', f'trackway {trackway_state}: a science number is worse or a star was not measured, or it is still running'
    if is_rc(version):
        if nightly not in ('success', 'none'):
            return 'wait', f"the latest nightly run on main ended '{nightly}': fix it before a release candidate merges"
        return 'merge', 'release candidate: every release check passed'
    if not any(is_rc(t) and base_version(t) == version for t in tags):
        return 'wait', f'no release candidate of {version} yet'
    if scorecard_state is None:
        return 'start-scorecard', 'official release: deep scorecard on the release commit needed'
    if scorecard_state != 'success':
        return 'wait', f'deep scorecard {scorecard_state}'
    return 'merge', 'official release: release checks and deep scorecard passed'


def release_pr_starts(pr, version, scorecard_state, trackway_state, tags):
    """Which long checks to start on release-please's pull request right now, without waiting for the release checks
    (Derek, 5 Dec 2026: the release cycle is held back by waiting). The release checks (~75 min for an official
    version), Trackway (~40 min) and the deep scorecard (~80 min) used to run one after the other; they do not need
    each other, so they run side by side and the pull request merges when all have passed. Returns a list of
    'trackway' and/or 'scorecard'. Nothing is started for a draft, a `hold`, 1.0 or later, or an official version
    that has no release candidate yet (the bot first turns that into a candidate)."""
    if pr.get('draft') or any(lb['name'] == 'hold' for lb in pr.get('labels', [])):
        return []
    p = parse_version(version)
    if p is None or p[0] >= 1:
        return []
    out = []
    if trackway_state is None:
        out.append('trackway')
    if not is_rc(version) and scorecard_state is None and any(is_rc(t) and base_version(t) == version for t in tags):
        out.append('scorecard')
    return out


# ---------------------------------------------------------------- GitHub

def gh(path, method='GET', fields=None, raw=False):
    cmd = ['gh', 'api', '-X', method, path]
    for k, v in (fields or {}).items():
        cmd += ['-F' if isinstance(v, bool) else '-f', f'{k}={str(v).lower() if isinstance(v, bool) else v}']
    out = subprocess.run(cmd, capture_output=True, text=True)
    if out.returncode != 0:
        raise RuntimeError(f'gh api {method} {path}: {out.stderr.strip() or out.stdout.strip()}')
    return out.stdout if raw else (json.loads(out.stdout) if out.stdout.strip() else None)


def gh_pages(path):
    out, page = [], 1
    sep = '&' if '?' in path else '?'
    while True:
        chunk = gh(f'{path}{sep}per_page=100&page={page}')
        items = chunk if isinstance(chunk, list) else next(v for v in chunk.values() if isinstance(v, list))
        out += items
        if len(items) < 100:
            return out
        page += 1


def status_of(sha, context):
    """The newest commit status with this name on the commit: 'success', 'pending', 'failure', 'error' or None."""
    for s in gh(f'repos/{REPO}/commits/{sha}/statuses?per_page=100') or []:   # newest first
        if s['context'] == context:
            return s['state']
    return None


def scorecard_stalled(sha, minutes=15, context=SCORECARD_STATUS, workflow='scorecard.yml', title='deep scorecard'):
    """The "deep scorecard" status on this commit says pending, but no scorecard run for it is queued or running and
    the status is older than `minutes` (a start that failed, or a run that died before reporting): start it again.
    The same rule serves the "fable review" status (context, workflow and title name it)."""
    for s in gh(f'repos/{REPO}/commits/{sha}/statuses?per_page=100') or []:
        if s['context'] == context:
            if s['state'] != 'pending':
                return False
            age = datetime.datetime.now(datetime.timezone.utc) - datetime.datetime.fromisoformat(
                s['updated_at'].replace('Z', '+00:00'))
            if age < datetime.timedelta(minutes=minutes):
                return False
            break
    else:
        return False
    runs = gh(f'repos/{REPO}/actions/workflows/{workflow}/runs?per_page=50')['workflow_runs']
    return not any(r['display_title'] == f'{title} {sha}' and r['status'] != 'completed' for r in runs)


def set_status(sha, context, state, text, url=None, dry=False):
    print(f'  status {context!r} -> {state}: {text}')
    if not dry:
        f = dict(state=state, context=context, description=text[:139])
        if url:
            f['target_url'] = url
        gh(f'repos/{REPO}/statuses/{sha}', 'POST', f)


REQUIRED_JOBS = ('install (', 'old-python-refused')   # the tests workflow's blocking jobs (archives only reports)


def tests_ok(sha):
    """True / False from the tests workflow's blocking jobs on this commit; None while any is missing or running.

    Read job by job (check runs), not from the run's overall result, because the run is still going (its last job
    wakes this bot) when the bot first looks."""
    runs = gh(f'repos/{REPO}/commits/{sha}/check-runs?per_page=100')['check_runs']
    req = [r for r in runs if r['name'].startswith(REQUIRED_JOBS)]
    newest = {}
    for r in sorted(req, key=lambda r: r['started_at'] or ''):
        newest[r['name']] = r                               # a re-run replaces the older result
    if len([n for n in newest if n.startswith('install (')]) < 3 or 'old-python-refused' not in newest:
        return None
    if any(r['status'] != 'completed' for r in newest.values()):
        return None
    return all(r['conclusion'] == 'success' for r in newest.values())


def nightly_state():
    """(result, commit) of the newest nightly run on main whose checks have finished; ('none', None) if there is none.

    The run's last job wakes this bot, so the newest run may still show as running: its result is then read from its
    finished jobs."""
    runs = gh(f'repos/{REPO}/actions/workflows/nightly.yml/runs?branch=main&per_page=5')['workflow_runs']
    for run in runs:
        if run['status'] == 'completed':
            return run['conclusion'], run['head_sha']
        jobs = [j for j in gh(f"repos/{REPO}/actions/runs/{run['id']}/jobs?per_page=100")['jobs']
                if j['name'] != 'wake-release-bot']
        if jobs and all(j['status'] == 'completed' for j in jobs):
            ok = all(j['conclusion'] in ('success', 'skipped') for j in jobs if not j['name'].endswith('/ archives'))
            return ('success' if ok else 'failure'), run['head_sha']
    return 'none', None


def tags():
    return [t['name'] for t in gh_pages(f'repos/{REPO}/tags')]


def last_official_tag(all_tags):
    off = sorted((t for t in all_tags if parse_version(t) and not is_rc(t)), key=parse_version)
    return off[-1] if off else None


def science_since(tag):
    """The first science file merged on main since this tag, or None."""
    if not tag:
        return None
    cmp = gh(f'repos/{REPO}/compare/{tag}...main')
    for c in cmp.get('commits', []):
        files = gh(f"repos/{REPO}/commits/{c['sha']}").get('files', [])
        sci = science_files(files)
        if sci:
            return f"{sci[0]} ({c['sha'][:7]})"
    return None


def release_as_pending(all_tags):
    """A Release-As commit is on main since the newest release: release-please has not caught up yet."""
    vs = sorted((t for t in all_tags if parse_version(t)), key=parse_version)
    if not vs:
        return False
    cmp = gh(f'repos/{REPO}/compare/{vs[-1]}...main')
    return any('Release-As:' in c['commit']['message'] for c in cmp.get('commits', []))


def publish_failed(tag):
    """The newest publish run on this release tag ended in failure (its install tests or the upload). Not finished, or
    never started, is not a failure: the bot does not wait for the upload (5 Dec 2026)."""
    try:
        runs = gh(f'repos/{REPO}/actions/workflows/workflow.yml/runs?per_page=30')['workflow_runs']
    except Exception:
        return False                                        # cannot tell: carry on, the failure alert is the net
    for r in runs:                                          # newest first
        if r['head_branch'] == tag:
            return r['status'] == 'completed' and r['conclusion'] in ('failure', 'timed_out')
    return False


def manifest_version(ref):
    c = gh(f'repos/{REPO}/contents/.release-please-manifest.json?ref={ref}')
    return json.loads(base64.b64decode(c['content']))['.']


def dispatch(workflow, git_ref, dry=False, **inputs):
    """Start a workflow on git_ref (a branch). inputs are the workflow's own inputs, and may include one named "ref"
    (scorecard.yml's), which is why this argument is not called ref (bot crash, 3 Dec 2026)."""
    fields = dict(ref=git_ref, **{f'inputs[{k}]': v for k, v in inputs.items()})
    print(f'  start {workflow} on {git_ref} {inputs or ""}')
    if not dry:
        gh(f'repos/{REPO}/actions/workflows/{workflow}/dispatches', 'POST', fields)
    return fields


def review_on():
    """The repository variable FABLE_REVIEW=off stops the review being asked for (docs/FABLE_REVIEW.md)."""
    return os.environ.get('FABLE_REVIEW', '').lower() != 'off'


def review_wanted_off(pr):
    return any(lb['name'] == 'hold' for lb in pr.get('labels', [])) or pr['head']['repo'] is None \
        or pr['head']['repo']['full_name'] != REPO


def start_review(pr, sha, state, dry=False):
    """Start Claude Fable's review of this commit once (it runs beside the deep scorecard); return the status to use."""
    if state == 'pending' and not scorecard_stalled(sha, context=REVIEW_STATUS, workflow='fable-review.yml',
                                                    title='fable review'):
        return state
    if state not in (None, 'pending'):
        return state                                        # finished: success, failure or error
    try:
        dispatch('fable-review.yml', 'main', dry=dry, sha=sha, ref=pr['head']['ref'])
    except Exception as e:                                  # never let one pull request stop the sweep
        print(f'  could not start the Fable review: {e}')
        return state
    set_status(sha, REVIEW_STATUS, 'pending', 'queued (about 30 minutes)', dry=dry)
    return 'pending'


SAVED_DATA_ARTIFACTS = ('archive-data-real-star', 'archive-data-full-star')    # what the offline release checks replay


def saved_data_age_days():
    """Age in days of the newest unexpired nightly archive-data artifact, or None if there is none."""
    # Asked by name: the newest 100 artifacts of any kind can all be scorecard slices, Trackway and helper outputs
    # (5 Dec 2026: 749 artifacts, none of the 100 newest was archive data, so the poll said "none found").
    times = []
    for name in SAVED_DATA_ARTIFACTS:
        arts = gh(f'repos/{REPO}/actions/artifacts?name={name}&per_page=10')['artifacts']
        times += [a['created_at'] for a in arts if not a['expired']]
    if not times:
        return None
    t = datetime.datetime.fromisoformat(max(times).replace('Z', '+00:00'))
    return (datetime.datetime.now(datetime.timezone.utc) - t).total_seconds() / 86400


def science_count_since(tag):
    """How many commits on main since this tag change science files (the Helmsman counts these)."""
    if not tag:
        return None
    n = 0
    for c in gh(f'repos/{REPO}/compare/{tag}...main').get('commits', []):
        if science_files(gh(f"repos/{REPO}/commits/{c['sha']}").get('files', [])):
            n += 1
    return n


def poll_extras(pr, version, all_tags):
    """What the four newer seats read: Fable spend, the roadmap section, the changelog text, Astrobot, science count.
    An input that cannot be read stays None, which the poll counts as No-Go (not measured)."""
    import go_no_go
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import release_notes
    x = dict(version=parse_version(version)[:3] if parse_version(version) else None, official=not is_rc(version))
    try:
        since = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=30)).strftime('%Y-%m-%dT%H:%M:%SZ')
        x['fable_spend'] = go_no_go.fable_spend(c['body'] for c in gh_pages(f'repos/{REPO}/issues/comments?since={since}'))
        x['fable_budget'] = float(os.environ.get('FABLE_BUDGET') or go_no_go.FABLE_BUDGET)
    except Exception as e:
        print(f'  poll: Fable spend not readable: {e}')
    try:
        sec = release_notes.roadmap_section(open('ROADMAP.md').read(), '.'.join(version.lstrip('v').split('.')[:2]))
        x['roadmap_body'] = sec[1] if sec else ''
        x['pr_body'] = pr.get('body') or ''
        last = last_official_tag(all_tags)
        lp = parse_version(last) if last else None
        x['next_minor'] = go_no_go.next_roadmap_minor(open('ROADMAP.md').read(), lp[:2]) if lp else None
    except Exception as e:
        print(f'  poll: roadmap not readable: {e}')
    try:
        x['science_count'] = science_count_since(last_official_tag(all_tags))
    except Exception as e:
        print(f'  poll: science count not readable: {e}')
    try:
        # with a User-Agent: Astrobot's host refuses Python's default one with 403 (5 Dec 2026), which read as "down"
        req = urllib.request.Request('https://astrobot.derek.io/how', headers={'User-Agent': 'diplo-release-bot'})
        with urllib.request.urlopen(req, timeout=15) as r:
            x['astrobot_up'] = r.status == 200
    except Exception:
        x['astrobot_up'] = False
    return x


def post_poll(pr, sha, sc_state, tw_state, nightly, dry=False, version=None, all_tags=()):
    """Show the Go/No-Go poll (docs/GO_NO_GO.md) as one comment on the release pull request, edited in place. It only
    reports; the merge rules above are unchanged. Never lets a comment failure stop the sweep."""
    try:
        import go_no_go
        tw = next((s['description'] for s in gh(f'repos/{REPO}/commits/{sha}/statuses?per_page=100') or []
                   if s['context'] == TRACKWAY_STATUS), '')
        held = bool(pr.get('draft')) or any(lb['name'] == 'hold' for lb in pr.get('labels', []))
        body = go_no_go.render(go_no_go.poll(
            release_state=status_of(sha, RELEASE_STATUS), scorecard_state=sc_state, trackway_state=tw_state,
            tests_ok=tests_ok(sha), nightly=nightly, saved_data_age_days=saved_data_age_days(),
            trackway_note=tw, held=held, extra=poll_extras(pr, version, all_tags) if version else None))
        mine = [c for c in gh_pages(f"repos/{REPO}/issues/{pr['number']}/comments") if go_no_go.MARKER in c['body']]
        if mine and mine[-1]['body'] == body:
            return
        print('  Go/No-Go poll:', body.splitlines()[1])
        if dry:
            return
        if mine:
            gh(f"repos/{REPO}/issues/comments/{mine[-1]['id']}", 'PATCH', dict(body=body))
        else:
            gh(f"repos/{REPO}/issues/{pr['number']}/comments", 'POST', dict(body=body))
    except Exception as e:
        print(f'  could not post the Go/No-Go poll: {e}')


def merge(pr, why, dry=False):
    print(f"  MERGE #{pr['number']} ({why})")
    if dry:
        return
    gh(f"repos/{REPO}/pulls/{pr['number']}/merge", 'PUT',
       dict(merge_method='squash', sha=pr['head']['sha']))   # only the exact commit that was checked
    dispatch('release-please.yml', 'main')                    # a merge by the built-in token starts nothing itself
    try:                                                      # ...so the website (pages.yml) is rebuilt the same way: after
        dispatch('pages.yml', 'main')                         # the #78 merge, Strata stayed old until someone dispatched it
    except Exception as e:                                    # never let a website rebuild undo a merge that happened
        print(f'  could not rebuild the website: {e}')


def push_release_as(kind, version, dry=False):
    """Commit the release-please setting and the Release-As footer straight to main (one commit, so it keeps the
    footer), the same commit a person made by hand before (#38, #47, #48)."""
    prerelease = kind == 'start-rc'
    if kind == 'start-rc':
        title = f'chore: start the {base_version(version)} release candidates ({version})'
        body = ('Opened by the release bot (docs/RELEASING.md): release-please proposed an official version that '
                'has had no release candidate yet.')
    else:
        title = f'chore: release {version} (official, not a release candidate)'
        body = ('Pushed by the release bot (docs/RELEASING.md): the newest release candidate is on PyPI and nothing '
                'new is waiting. The official release pull request runs every check itself.')
    print(f'  push to main: {title} / Release-As: {version}')
    if dry:
        return
    cfg = json.load(open('release-please-config.json'))
    cfg['packages']['.']['prerelease'] = prerelease
    with open('release-please-config.json', 'w') as f:
        json.dump(cfg, f, indent=2)
        f.write('\n')
    run = lambda *a: subprocess.run(a, check=True)
    run('git', 'add', 'release-please-config.json')
    run('git', '-c', 'user.name=github-actions[bot]', '-c', 'user.email=41898282+github-actions[bot]@users.noreply.github.com',
        'commit', '--allow-empty', '-m', title, '-m', body, '-m', f'Release-As: {version}')
    run('git', 'push', 'origin', 'HEAD:main')
    dispatch('release-please.yml', 'main')


# ---------------------------------------------------------------- the sweep

def sweep(dry=False):
    all_tags = tags()
    prs = gh_pages(f'repos/{REPO}/pulls?state=open')
    release_prs = [p for p in prs if p['head']['ref'].startswith(RELEASE_BRANCH)]
    proposed = manifest_version(release_prs[0]['head']['ref']) if release_prs else None
    nightly, _ = nightly_state()

    # 1. release train
    newest = sorted((t for t in all_tags if parse_version(t)), key=parse_version)
    newest = newest[-1] if newest else None
    failed_publish = publish_failed(newest) if newest else False
    if failed_publish:
        print(f'{newest} FAILED to publish to PyPI (publish workflow): no further release until a person looks at it')
    step = train_step(all_tags, proposed, release_as_pending(all_tags), failed_publish)
    print(f'release train: newest {newest}, proposed {proposed}, nightly {nightly} -> {step or "nothing to do"}')
    if step:
        push_release_as(*step, dry=dry)
        return                                              # release-please rewrites its PR; next sweep goes on

    # 2. pull requests
    held = bool(release_prs) and (release_prs[0].get('draft') or any(lb['name'] == 'hold' for lb in release_prs[0].get('labels', [])))
    frozen = freeze_reason(all_tags, proposed, held, os.environ.get('RELEASE_FREEZE', '').lower() != 'off')
    if frozen:
        print(f'merge freeze: {frozen}')
    official = last_official_tag(all_tags)
    other_science = None
    science_checked = False
    for pr in sorted(prs, key=lambda p: p['number']):
        sha = pr['head']['sha']
        print(f"#{pr['number']} {pr['title']} ({pr['head']['ref']} @ {sha[:7]})")
        if pr['head']['ref'].startswith(RELEASE_BRANCH):
            version = manifest_version(pr['head']['ref'])
            sc_state, tw_state = status_of(sha, SCORECARD_STATUS), status_of(sha, TRACKWAY_STATUS)
            for kind in release_pr_starts(pr, version, sc_state, tw_state, all_tags):
                print(f'  -> start {kind} now, beside the release checks')
                try:
                    if kind == 'trackway':
                        dispatch('trackway.yml', pr['head']['ref'], dry=dry)
                        set_status(sha, TRACKWAY_STATUS, 'pending', 'queued (about 40 minutes)', dry=dry)
                        tw_state = 'pending'
                    else:
                        dispatch('scorecard.yml', 'main', dry=dry, sha=sha, ref=pr['head']['ref'])
                        set_status(sha, SCORECARD_STATUS, 'pending', 'queued (about 1 hour)', dry=dry)
                        sc_state = 'pending'
                except Exception as e:
                    print(f'  could not start {kind}: {e}')
            verdict, why = release_pr_verdict(pr, version, status_of(sha, RELEASE_STATUS), sc_state, nightly,
                                              all_tags, tw_state, failed_publish)
            post_poll(pr, sha, sc_state, tw_state, nightly, dry, version, all_tags)
            if verdict == 'start-trackway':
                continue
        else:
            files = gh_pages(f"repos/{REPO}/pulls/{pr['number']}/files")
            if science_files(files) and not science_checked:
                other_science, science_checked = science_since(official), True
            sci = bool(science_files(files))
            tok = tests_ok(sha)
            review = status_of(sha, REVIEW_STATUS) if sci and review_on() else 'success'
            # once per release, not once per push (Derek, 5 Dec 2026): the Science Officer is asked only when the
            # change is in its final state, tests and deep scorecard already passed, so a fix-up push that fails
            # the tests costs nothing. A later push is a new final state and is reviewed again.
            if sci and review_on() and not pr.get('draft') and tok and not review_wanted_off(pr) \
                    and status_of(sha, SCORECARD_STATUS) == 'success':
                review = start_review(pr, sha, review, dry)
            verdict, why = ordinary_pr_verdict(pr, files, tok, status_of(sha, SCORECARD_STATUS),
                                               other_science if sci else None, review, frozen)
            if science_files(files) and not pr.get('draft'):
                state = 'pending' if 'one science change' in why else 'success'
                if status_of(sha, SCIENCE_STATUS) != state:
                    set_status(sha, SCIENCE_STATUS, state,
                               why if state == 'pending' else 'the only science change since the last official release',
                               dry=dry)
        print(f'  -> {verdict}: {why}')
        if verdict == 'wait' and why == 'deep scorecard pending' and scorecard_stalled(sha):
            verdict, why = 'start-scorecard', 'deep scorecard marked running, but no run is going: starting it again'
            print(f'  -> {verdict}: {why}')
        if verdict == 'start-scorecard':
            # always started on main with the commit to score: a branch made before scorecard.yml existed has no
            # such workflow, and GitHub refuses to start it there (#51, 3 Dec 2026)
            try:
                dispatch('scorecard.yml', 'main', dry=dry, sha=sha, ref=pr['head']['ref'])
            except Exception as e:                          # never let one pull request stop the sweep
                print(f'  could not start the deep scorecard: {e}')
                continue
            set_status(sha, SCORECARD_STATUS, 'pending', 'queued (about 3 hours)', dry=dry)
        elif verdict == 'merge':
            try:
                merge(pr, why, dry=dry)
            except RuntimeError as e:                       # a conflict, or the branch moved: try again next sweep
                print(f'  could not merge: {e}')
                continue
            return                                          # one merge per sweep: the others re-check against new main


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('command', choices=['sweep'])
    ap.add_argument('--dry-run', action='store_true', help='print what it would do, change nothing')
    a = ap.parse_args(argv)
    if os.environ.get('RELEASE_BOT', '').lower() == 'off':
        print('RELEASE_BOT=off: the release bot is switched off (repository variable)')
        return 0
    sweep(dry=a.dry_run)
    return 0


if __name__ == '__main__':
    sys.exit(main())
