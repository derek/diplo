"""The release bot's rules (scripts/release_bot.py, docs/RELEASING.md): what merges by itself and what waits."""
import importlib.util
import os

HERE = os.path.dirname(__file__)
SPEC = importlib.util.spec_from_file_location('release_bot', os.path.join(HERE, '..', 'scripts', 'release_bot.py'))
rb = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(rb)


def pr(ref='claude/x', draft=False, labels=(), fork=False):
    return dict(number=1, title='t', draft=draft, labels=[dict(name=n) for n in labels],
                head=dict(ref=ref, sha='abc', repo=dict(full_name='someone/diplo' if fork else rb.REPO)))


DOCS = [dict(filename='docs/GUIDE.md', status='modified')]
CODE = [dict(filename='tools/transit/periodic.py', status='modified')]
SCIENCE = [dict(filename='calibration/periodic_gates_v9.yaml', status='added'),
           dict(filename='tools/transit/configs/default.yaml', status='modified')]


def test_versions_sort_candidates_before_the_official_release():
    assert rb.parse_version('v0.5.0-rc2') < rb.parse_version('v0.5.0') < rb.parse_version('0.5.1-rc1')
    assert rb.is_rc('0.5.0-rc1') and not rb.is_rc('v0.5.0')
    assert rb.pypi_name('0.5.0-rc1') == '0.5.0rc1'
    assert rb.parse_version('not-a-version') is None


def test_science_means_a_new_cutoff_file_or_a_shipped_config():
    assert rb.science_files(SCIENCE) == ['calibration/periodic_gates_v9.yaml', 'tools/transit/configs/default.yaml']
    assert rb.science_files([dict(filename='calibration/REGISTRY.csv', status='modified')]) == []
    assert rb.science_files(CODE) == [] and rb.needs_scorecard(CODE) and not rb.needs_scorecard(DOCS)
    assert rb.needs_scorecard([dict(filename='pyproject.toml', status='modified')])   # dependencies can move results


def test_ordinary_pull_requests():
    v = rb.ordinary_pr_verdict
    assert v(pr(), DOCS, True, None, None)[0] == 'merge'
    assert v(pr(draft=True), DOCS, True, None, None)[0] == 'wait'
    assert v(pr(labels=['hold']), DOCS, True, None, None)[0] == 'wait'
    assert v(pr(fork=True), DOCS, True, None, None)[0] == 'wait'
    assert v(pr(), DOCS, None, None, None)[0] == 'wait'           # tests not finished: not measured, never a pass
    assert v(pr(), DOCS, False, None, None)[0] == 'wait'
    # code: the scorecard starts only after the tests passed, and only its success lets it through
    assert v(pr(), CODE, True, None, None)[0] == 'start-scorecard'
    assert v(pr(), CODE, False, None, None)[0] == 'wait'
    assert v(pr(), CODE, True, 'pending', None)[0] == 'wait'
    assert v(pr(), CODE, True, 'failure', None)[0] == 'wait'
    assert v(pr(), CODE, True, 'error', None)[0] == 'wait'
    assert v(pr(), CODE, True, 'success', None)[0] == 'merge'
    # one science change per release
    assert v(pr(), SCIENCE, True, 'success', None)[0] == 'merge'
    verdict, why = v(pr(), SCIENCE, True, 'success', 'calibration/single_transit_gates_v5.yaml (e1425ea)')
    assert verdict == 'wait' and 'one science change per release' in why


def test_release_pull_requests():
    v = rb.release_pr_verdict
    rel = pr(ref='release-please--branches--main--components--diplo')
    tags = ['v0.4.0', 'v0.5.0-rc1']
    assert v(rel, '0.5.0-rc2', 'success', None, 'success', tags)[0] == 'merge'
    assert v(rel, '0.5.0-rc2', 'success', None, 'none', tags)[0] == 'merge'
    assert v(rel, '0.5.0-rc2', 'success', None, 'failure', tags)[0] == 'wait'     # nightly failed
    assert v(rel, '0.5.0-rc2', 'pending', None, 'success', tags)[0] == 'wait'
    assert v(rel, '0.5.0-rc2', None, None, 'success', tags)[0] == 'wait'
    # official: needs a release candidate and the deep scorecard on the release commit
    assert v(rel, '0.5.0', 'success', None, 'success', tags)[0] == 'start-scorecard'
    assert v(rel, '0.5.0', 'success', 'pending', 'success', tags)[0] == 'wait'
    assert v(rel, '0.5.0', 'success', 'failure', 'success', tags)[0] == 'wait'
    assert v(rel, '0.5.0', 'success', 'success', 'success', tags)[0] == 'merge'
    assert v(rel, '0.6.0', 'success', 'success', 'success', tags)[0] == 'merge'   # no candidates below 1.0 (5 Dec 2026)
    # Trackway (the release benchmark) gates every 0.x release: its science numbers must not be worse
    assert v(rel, '0.5.0-rc2', 'success', None, 'success', tags, None)[0] == 'start-trackway'
    assert v(rel, '0.5.0-rc2', 'success', None, 'success', tags, 'pending')[0] == 'wait'
    assert v(rel, '0.5.0-rc2', 'success', None, 'success', tags, 'failure')[0] == 'wait'
    assert v(rel, '0.5.0', 'success', 'success', 'success', tags, 'failure')[0] == 'wait'
    # 1.0 waits for professional review and Derek, whatever the checks say
    assert v(rel, '1.0.0', 'success', 'success', 'success', tags + ['v1.0.0-rc1'])[0] == 'wait'
    assert v(rel, '1.0.0-rc1', 'success', None, 'success', tags)[0] == 'wait'
    assert v(pr(ref=rel['head']['ref'], labels=['hold']), '0.5.0-rc2', 'success', None, 'success', tags)[0] == 'wait'


def test_release_train():
    t = rb.train_step
    tags = ['v0.4.0', 'v0.5.0-rc1', 'v0.5.0']
    # a new official version proposed with no candidate yet: start the candidates
    assert t(tags, '0.5.1', False, False) is None                         # a patch: no candidates, its PR goes ahead
    assert t(tags, '0.6.0', False, False) is None                         # below 1.0: its official PR goes ahead
    assert t(tags, '0.6.0', True, False) is None                          # release-please has not caught up yet
    assert t(tags, '1.0.0', False, False) is None                         # never 1.0
    assert t(tags, '0.6.0-rc1', False, False) is None                     # already a candidate
    # newest release is a candidate, nothing waiting: promote as soon as PyPI has it (no nightly wait, 5 Dec 2026)
    rc = tags + ['v0.6.0-rc1', 'v0.6.0-rc2']
    assert t(rc, None, False, False) == ('promote', '0.6.0')              # no waiting for the upload itself
    assert t(rc, None, False, True) is None                               # its publish failed: a person looks first
    assert t(rc, '0.6.0-rc3', False, False) is None                        # a newer candidate is on its way
    assert t(rc, '0.6.0', False, False) is None                            # already promoted: release PR's turn
    assert t(rc, None, True, False) is None
    assert t(tags, None, False, False) is None                            # newest is official: nothing to do
    assert t(['v1.0.0-rc1'], None, False, False) is None


def test_long_checks_on_a_release_pr_start_beside_the_release_checks():
    # Trackway and the deep scorecard no longer wait for the release checks (5 Dec 2026)
    s = rb.release_pr_starts
    tags = ['v0.6.0', 'v0.7.0-rc1']
    assert s(pr(), '0.7.0-rc2', None, None, tags) == ['trackway']          # a candidate has no scorecard
    assert s(pr(), '0.7.0', None, None, tags) == ['trackway', 'scorecard']
    assert s(pr(), '0.7.0', 'pending', 'pending', tags) == []              # already running
    assert s(pr(), '0.8.0', None, 'success', tags) == ['scorecard']        # no candidates below 1.0: score it now
    assert s(pr(draft=True), '0.7.0', None, None, tags) == []
    assert s(pr(labels=['hold']), '0.7.0', None, None, tags) == []
    assert s(pr(), '1.0.0', None, None, tags + ['v1.0.0-rc1']) == []       # 1.0 is Derek's


def test_scorecard_start_passes_the_commit_and_its_branch():
    # scorecard.yml has an input called "ref"; it must not clash with the branch the workflow runs on (3 Dec 2026)
    f = rb.dispatch('scorecard.yml', 'main', dry=True, sha='abc', ref='claude/x')
    assert f == {'ref': 'main', 'inputs[sha]': 'abc', 'inputs[ref]': 'claude/x'}


def test_a_science_change_also_needs_the_fable_review():
    v = rb.ordinary_pr_verdict
    other = None
    # not asked for (default) leaves every other change as it was
    assert v(pr(), CODE, True, 'success', None)[0] == 'merge'
    # science: scorecard and review both needed; anything but success waits (not measured is never a pass)
    for state in (None, 'pending', 'failure', 'error'):
        verdict, why = v(pr(), SCIENCE, True, 'success', other, state)
        assert verdict == 'wait' and 'fable review' in why, state
    assert v(pr(), SCIENCE, True, 'success', other, 'success')[0] == 'merge'
    # a person's label lifts a blocking review, nothing else
    assert v(pr(labels=['review-answered']), SCIENCE, True, 'success', other, 'failure')[0] == 'merge'
    assert v(pr(labels=['review-answered']), SCIENCE, True, 'pending', other, 'failure')[0] == 'wait'
    # the review comes first (6 Dec 2026): no scorecard until it passes, so a fix it asks for costs no second scorecard
    for state in (None, 'pending', 'failure', 'error'):
        verdict, why = v(pr(), SCIENCE, True, None, other, state)
        assert verdict == 'wait' and 'fable review' in why, state
    assert v(pr(), SCIENCE, True, None, other, 'success')[0] == 'start-scorecard'
    assert v(pr(labels=['review-answered']), SCIENCE, True, None, other, 'failure')[0] == 'start-scorecard'
    # a scorecard already running or failed still holds a reviewed change
    assert v(pr(), SCIENCE, True, 'pending', other, 'success')[0] == 'wait'
    assert v(pr(), SCIENCE, True, 'failure', other, 'success')[0] == 'wait'
    # one science change per release still comes before both
    assert 'one science change' in v(pr(), SCIENCE, True, None, '#117', None)[1]
    # docs and plain code never wait for the review
    assert v(pr(), DOCS, True, None, None, 'error')[0] == 'merge'
    assert v(pr(), CODE, True, 'success', None, 'error')[0] == 'merge'


def test_merge_freeze_while_a_release_is_in_flight():
    f = rb.freeze_reason
    off = ['v0.6.0', 'v0.7.0-rc1']
    assert f(off, '0.7.0-rc2') and f(off, None) and f(off, '0.7.0')             # candidate being checked / promoted / official PR
    assert f(['v0.6.0'], None) is None                                          # nothing in flight
    assert f(['v0.6.0'], '0.7.0')                                               # its official PR is a release in flight
    assert f(['v0.6.0', 'v0.7.0-rc1', 'v0.7.0'], None) is None                  # the official one is out: unfrozen
    assert f(['v0.6.0', 'v0.7.0-rc1', 'v0.7.0'], '0.7.1')                       # ...until the next release PR exists
    assert f(off, '0.7.0-rc2', release_pr_held=True) is None                    # a person took over
    assert f(off, '0.7.0-rc2', freeze_on=False) is None                         # RELEASE_FREEZE=off
    assert f(['v1.0.0-rc1'], None) is None                                      # 1.0 is Derek's, not the bot's


def test_frozen_pull_request_waits_unless_it_fixes_the_release():
    v = lambda p, frozen: rb.ordinary_pr_verdict(p, DOCS, True, 'success', None, 'success', frozen)
    assert v(pr(), 'rc is being checked') == ('wait', 'frozen: rc is being checked')
    assert v(pr(labels=['release-fix']), 'rc is being checked')[0] == 'merge'
    assert v(pr(), None)[0] == 'merge'
    # go-red: a frozen code change still gets its scorecard started while it waits
    assert rb.ordinary_pr_verdict(pr(), CODE, True, None, None, 'success', 'rc')[0] == 'start-scorecard'


def test_a_failed_publish_stops_the_next_release_but_a_running_one_does_not():
    p = pr(ref=rb.RELEASE_BRANCH + 'x')
    tags = ['v0.6.0']
    ok = rb.release_pr_verdict(p, '0.7.0-rc1', 'success', None, 'success', tags, 'success', False)
    assert ok[0] == 'merge'                                                     # the previous upload may still be running
    bad = rb.release_pr_verdict(p, '0.7.0-rc1', 'success', None, 'success', tags, 'success', True)
    assert bad[0] == 'wait' and 'failed to publish' in bad[1]

def test_go_red_saved_archive_data_is_found_by_name_not_among_the_newest(monkeypatch):
    """5 Dec 2026: the poll read only the 100 newest artifacts (of 749), all scorecard and Trackway outputs, and said
    "no saved archive data found" while the nightly's data was 18 hours old."""
    import datetime

    fresh = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=18)).strftime('%Y-%m-%dT%H:%M:%SZ')
    noise = [dict(name=f'scorecard-slice-{i}', created_at=fresh, expired=False) for i in range(100)]

    def fake_gh(path, *a, **k):
        if 'name=archive-data-' in path:
            return dict(artifacts=[dict(name=path.split('name=')[1].split('&')[0], created_at=fresh, expired=False)])
        return dict(artifacts=noise)
    monkeypatch.setattr(rb, 'gh', fake_gh)
    age = rb.saved_data_age_days()
    assert age is not None and 0.7 < age < 0.8


def test_version_follows_the_roadmap_rule_not_commit_types():
    # 5 Dec 2026: release-please proposed 0.8.0 for a speed-up plus tooling (a feat: commit); the roadmap says 0.7.1
    p = rb.planned_version
    tags = ['v0.6.0', 'v0.7.0-rc1', 'v0.7.0']
    assert p(tags, '0.8.0', None) == '0.7.1'                             # no science change since 0.7.0: a patch
    assert p(tags, '0.7.1', 'calibration/x_v2.yaml (abc)') == '0.8.0'    # a science change: the next minor
    assert p(tags + ['v0.7.1-rc1'], '0.8.0', None) == '0.7.1'            # a candidate of the plan exists: still the plan
    assert p(tags + ['v0.7.1'], '0.7.2', None) == '0.7.2'                # the plan is already out: never go backwards
    assert p(tags + ['v0.8.0-rc1'], '0.8.0', None) == '0.8.0'            # a later version was started: keep it
    assert p([], '0.1.0', None) == '0.1.0'                               # no official release yet: release-please's
    assert p(tags, None, None) is None
    t = rb.train_step
    assert t(tags, '0.8.0', False, False, '0.7.1') == ('official', '0.7.1')     # the roadmap's number, no candidates
    assert t(tags, '0.7.1', False, False, '0.8.0') == ('official', '0.8.0')     # a science change: the next minor
    assert t(tags, '0.8.0', False, False) is None                         # no plan: release-please's number stands
    assert t(tags, '1.0.0', False, False, '0.7.1') is None                # 1.0 stays Derek's, whatever the plan says


def test_merge_freeze_shows_on_every_waiting_pull_request():
    s = rb.freeze_status
    assert s(pr(), None)[0] == 'success'
    assert s(pr(), 'release candidate 0.7.1-rc1 is being checked')[0] == 'pending'
    assert s(pr(labels=['release-fix']), 'rc')[0] == 'success'


def _fake_github(monkeypatch, prs, all_tags, statuses=None):
    """Stand-ins for every GitHub call the sweep makes; returns the list of actions it took."""
    done = []
    monkeypatch.setattr(rb, 'tags', lambda: list(all_tags))
    monkeypatch.setattr(rb, 'gh_pages', lambda path: prs if path.endswith('pulls?state=open') else DOCS)
    monkeypatch.setattr(rb, 'manifest_version', lambda ref: '0.7.1')
    monkeypatch.setattr(rb, 'nightly_state', lambda: ('success', None))
    monkeypatch.setattr(rb, 'publish_failed', lambda tag: False)
    monkeypatch.setattr(rb, 'release_as_pending', lambda t: False)
    monkeypatch.setattr(rb, 'tests_ok', lambda sha: True)
    monkeypatch.setattr(rb, 'status_of', lambda sha, ctx: (statuses or {}).get(ctx))
    monkeypatch.setattr(rb, 'set_status', lambda sha, ctx, state, text, url=None, dry=False: done.append(('status', ctx, state)))
    monkeypatch.setattr(rb, 'merge', lambda p, why, dry=False: done.append(('merge', p['number'])))
    monkeypatch.setattr(rb, 'dispatch', lambda wf, ref, dry=False, **kw: done.append(('dispatch', wf)))
    monkeypatch.setattr(rb, 'science_since', lambda tag: None)
    monkeypatch.setattr(rb, 'post_poll', lambda *a, **k: None)
    monkeypatch.setattr(rb, 'push_release_as', lambda kind, v, dry=False: done.append(('push', kind, v)))
    monkeypatch.setattr(rb, 'releasable_since_release', lambda t: True)
    return done


def _pr(n, ref='claude/x'):
    p = pr(ref=ref)
    p['number'], p['head']['sha'] = n, f'sha{n}'
    return p


def test_every_ready_pull_request_merges_in_one_sweep_and_release_please_runs_once(monkeypatch):
    done = _fake_github(monkeypatch, [_pr(1), _pr(2), _pr(3)], ['v0.7.0-rc1', 'v0.7.0'])
    rb.sweep()
    assert [d for d in done if d[0] == 'merge'] == [('merge', 1), ('merge', 2), ('merge', 3)]
    assert [d for d in done if d[0] == 'dispatch'] == [('dispatch', 'release-please.yml'), ('dispatch', 'pages.yml')]


def test_go_red_frozen_pull_requests_do_not_merge_and_show_the_freeze(monkeypatch):
    rel = _pr(3, ref=rb.RELEASE_BRANCH + 'main')                      # 0.7.1-rc2 being checked, nothing green yet
    done = _fake_github(monkeypatch, [_pr(1), _pr(2), rel], ['v0.7.0', 'v0.7.1-rc1'])
    monkeypatch.setattr(rb, 'manifest_version', lambda ref: '0.7.1-rc2')
    rb.sweep()
    assert not [d for d in done if d[0] in ('merge', 'push')]
    assert done.count(('status', rb.FREEZE_STATUS, 'pending')) == 2


def test_a_release_pull_request_never_merges_after_main_moved_in_the_same_sweep(monkeypatch):
    fix = _pr(1)
    fix['labels'] = [dict(name='release-fix')]
    rel = _pr(2, ref=rb.RELEASE_BRANCH + 'main')
    ok = {rb.RELEASE_STATUS: 'success', rb.TRACKWAY_STATUS: 'success', rb.SCORECARD_STATUS: 'success'}
    done = _fake_github(monkeypatch, [fix, rel], ['v0.7.0', 'v0.7.1-rc1'], ok)
    monkeypatch.setattr(rb, 'manifest_version', lambda ref: '0.7.1-rc2')
    rb.sweep()
    assert [d for d in done if d[0] == 'merge'] == [('merge', 1)]


def test_no_release_candidates_below_1_0():
    # Derek, 5 Dec 2026: patches first, then minor versions too; the official pull request runs every check
    rel = pr(ref=rb.RELEASE_BRANCH + 'main')
    tags = ['v0.7.0-rc1', 'v0.7.0']
    v = rb.release_pr_verdict
    for ver in ('0.7.1', '0.8.0'):
        assert v(rel, ver, 'success', None, 'success', tags)[0] == 'start-scorecard'
        assert v(rel, ver, 'success', 'success', 'success', tags)[0] == 'merge'
        assert v(rel, ver, 'pending', 'success', 'success', tags)[0] == 'wait'
        assert v(rel, ver, 'success', 'success', 'success', tags, 'failure')[0] == 'wait'   # Trackway still gates
        assert rb.release_pr_starts(rel, ver, None, None, tags) == ['trackway', 'scorecard']
        assert rb.freeze_reason(tags, ver)                                       # other merges wait for it
    assert v(rel, '1.0.0', 'success', 'success', 'success', tags)[0] == 'wait'   # go-red: 1.0 stays Derek's
    # a candidate already in flight under the old rule is still promoted
    assert rb.train_step(tags + ['v0.7.1-rc1'], None, False, False) == ('promote', '0.7.1')
    assert rb.no_candidates('0.8.0') and not rb.no_candidates('1.0.0')


def test_docs_ci_chore_or_test_alone_are_not_worth_a_release():
    r = rb.releasable
    assert not r(['docs: renumber the roadmap (#111)', 'ci: skip installs on docs (#112)', 'chore: tidy', 'test: x'])
    assert r(['docs: x', 'fix: TRICERATOPS retry (#100)'])
    assert r(['perf: faster (#92)']) and r(['feat(bot)!: y']) and r(['deps: bump numpy'])
    assert r(['chore: start the 0.8.0 release\n\nRelease-As: 0.8.0'])           # the bot's own number commit
    assert not r([])
    assert r(['Revert "feat: a bad gate (#120)"'])                               # GitHub's revert button
    assert not r(['docs: Revert the roadmap order'])


def test_a_release_pull_request_with_only_docs_waits_and_freezes_nothing(monkeypatch):
    rel = _pr(2, ref=rb.RELEASE_BRANCH + 'main')
    ok = {rb.RELEASE_STATUS: 'success', rb.TRACKWAY_STATUS: 'success', rb.SCORECARD_STATUS: 'success'}
    done = _fake_github(monkeypatch, [_pr(1), rel], ['v0.7.0-rc1', 'v0.7.0'], ok)
    monkeypatch.setattr(rb, 'releasable_since_release', lambda t: False)
    rb.sweep()
    assert [d for d in done if d[0] == 'merge'] == [('merge', 1)]               # the docs PR merges; no release
    assert ('status', rb.FREEZE_STATUS, 'pending') not in done
    monkeypatch.setattr(rb, 'releasable_since_release', lambda t: True)          # go-red: a real change releases
    done.clear()
    rb.sweep()
    assert ('merge', 2) in done


def test_sweep_asks_fable_before_starting_the_scorecard(monkeypatch):
    # 6 Dec 2026: on a science pull request with green tests and no scorecard yet, the sweep starts the review and
    # not the scorecard; once the review passes, the next sweep starts the scorecard
    statuses, started = {}, []
    sci_pr = pr()
    monkeypatch.setattr(rb, 'tags', lambda: ['v0.7.2'])
    monkeypatch.setattr(rb, 'gh_pages', lambda path: [sci_pr] if 'pulls?' in path else SCIENCE)
    monkeypatch.setattr(rb, 'nightly_state', lambda: ('success', None))
    monkeypatch.setattr(rb, 'publish_failed', lambda tag: False)
    monkeypatch.setattr(rb, 'release_as_pending', lambda tags: None)
    monkeypatch.setattr(rb, 'science_since', lambda tag: None)
    monkeypatch.setattr(rb, 'tests_ok', lambda sha: True)
    monkeypatch.setattr(rb, 'status_of', lambda sha, ctx: statuses.get(ctx))
    monkeypatch.setattr(rb, 'scorecard_stalled', lambda *a, **k: False)
    monkeypatch.setattr(rb, 'set_status', lambda sha, ctx, state, text, url=None, dry=False: statuses.__setitem__(ctx, state))
    monkeypatch.setattr(rb, 'dispatch', lambda wf, git_ref, dry=False, **kw: started.append(wf))
    monkeypatch.setattr(rb, 'merge', lambda *a, **k: started.append('merge'))
    monkeypatch.setattr(rb, 'after_merges', lambda dry=False: None)
    monkeypatch.delenv('FABLE_REVIEW', raising=False)
    rb.sweep()
    assert started == ['fable-review.yml'] and rb.SCORECARD_STATUS not in statuses
    rb.sweep()                                                  # review still running: nothing new
    assert started == ['fable-review.yml']
    statuses[rb.REVIEW_STATUS] = 'failure'                      # a blocking concern: no scorecard
    rb.sweep()
    assert started == ['fable-review.yml']
    statuses[rb.REVIEW_STATUS] = 'success'
    rb.sweep()
    assert started == ['fable-review.yml', 'scorecard.yml']
    statuses[rb.SCORECARD_STATUS] = 'success'
    rb.sweep()
    assert started[-1] == 'merge'


def _review_fakes(monkeypatch, files_changed, earlier_state='failure'):
    """A pull request with commits a (reviewed) and b (new); compare a...b lists files_changed."""
    calls = dict(dispatched=[], statuses=[])

    def fake_gh(path, method='GET', fields=None, raw=False):
        if '/pulls/7/commits' in path:
            return [dict(sha='a' * 40), dict(sha='b' * 40)]
        if path.endswith(f"commits/{'a' * 40}/statuses?per_page=100"):
            return [dict(context=rb.REVIEW_STATUS, state=earlier_state, target_url='https://example/run/1')]
        if '/compare/' in path:
            return dict(files=[dict(filename=f) for f in files_changed])
        if '/statuses/' in path and method == 'POST':
            calls['statuses'].append(fields)
            return {}
        if '/dispatches' in path:
            calls['dispatched'].append(fields)
            return None
        return []
    monkeypatch.setattr(rb, 'gh', fake_gh)
    return calls


def test_a_push_without_science_changes_keeps_the_earlier_review(monkeypatch):
    """6 Dec 2026: #117 was reviewed again ($1.16) after a push that touched only docs and scripts."""
    pr = dict(number=7, head=dict(ref='x'))
    calls = _review_fakes(monkeypatch, ['docs/FLATNESS.md', 'scripts/flatness_select.py', 'ROADMAP.md'])
    assert rb.start_review(pr, 'b' * 40, None) == 'failure'
    assert calls['dispatched'] == []
    assert calls['statuses'][0]['state'] == 'failure' and 'same science as aaaaaaa' in calls['statuses'][0]['description']


def test_go_red_a_push_that_changes_science_is_reviewed_again(monkeypatch):
    pr = dict(number=7, head=dict(ref='x'))
    calls = _review_fakes(monkeypatch, ['docs/STAR_DUST.md', 'tools/transit/star.py'], earlier_state='success')
    assert rb.start_review(pr, 'b' * 40, None) == 'pending'
    assert len(calls['dispatched']) == 1


def test_an_unmeasured_review_is_never_carried_over(monkeypatch):
    pr = dict(number=7, head=dict(ref='x'))
    calls = _review_fakes(monkeypatch, ['ROADMAP.md'], earlier_state='error')
    assert rb.start_review(pr, 'b' * 40, None) == 'pending'
    assert len(calls['dispatched']) == 1
