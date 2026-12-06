"""DORA delivery numbers (scripts/dora.py): the arithmetic on made-up events (no network, no git). Each rule is
made to fire once on purpose."""
import importlib.util
import os

HERE = os.path.dirname(os.path.abspath(__file__))
SPEC = importlib.util.spec_from_file_location('dora', os.path.join(HERE, '..', 'scripts', 'dora.py'))
dora = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(dora)

BR = 'release-please--branches--main'


def ev(**k):
    base = dict(
        pypi={'0.1.0rc1': '2026-12-01T00:00:00Z', '0.1.0': '2026-12-01T10:00:00Z', '0.2.0': '2026-12-02T10:00:00Z',
              '0.2.1': '2026-12-02T16:00:00Z'},
        changes=[], attempts=[], runs=[], fetched_utc='2026-12-03T00:00:00Z')
    base.update(k)
    return base


def change(merged, tags, science=False):
    return dict(sha=merged, pr=1, title='x', merged=merged, science=science, tags=tags)


def attempt(version, created, closed):
    return dict(pr=1, version=version, created=created, closed=closed, branch=BR)


def run(name, conclusion, created):
    return dict(id=created, name=name, conclusion=conclusion, created=created, branch=BR)


def test_versions_are_normalised_and_ordered():
    assert dora.norm_version('v0.7.0-rc3') == '0.7.0rc3'
    assert dora.is_official('0.7.0') and not dora.is_official('0.7.0rc3')
    assert dora.sort_key('0.7.0rc9') < dora.sort_key('0.7.0')


def test_deployment_frequency_counts_only_official_releases():
    d = dora.compute(ev())['deploy']
    assert d['official'] == 3 and d['candidates'] == 1
    assert d['gaps'][0] == dict(label='0.2.0', days=1.0)
    assert d['per_week'] == 11.2           # 2 gaps over 1.25 days = 1.6 a day


def test_deployment_frequency_unmeasured_with_one_release():
    r = dora.compute(ev(pypi={'0.1.0': '2026-12-01T10:00:00Z'}))
    assert r['deploy']['per_week'] is None
    assert any('deployment frequency' in x for x in r['left_out'])


def test_lead_time_runs_to_the_official_release_and_to_the_first_pypi_upload():
    pypi = ev()['pypi'] | {'0.1.0rc1': '2026-11-30T20:00:00Z', '0.0.1rc1': '2026-11-29T00:00:00Z'}
    c = [change('2026-12-01T06:00:00Z', ['v0.1.0', 'v0.2.0']),                         # first on PyPI in 0.1.0, 4 h later
         change('2026-11-30T19:00:00Z', ['v0.1.0-rc1', 'v0.1.0', 'v0.2.0'], science=True)]   # in rc1 after 1 h, official after 15 h
    lead = dora.compute(ev(changes=c, pypi=pypi))['lead']
    row = lead['per_release'][0]
    assert row['label'] == '0.1.0' and row['changes'] == 2
    assert row['median_h'] == 9.5 and row['max_h'] == 15.0
    assert row['first_pypi_median_h'] == 2.5
    assert row['science_changes'] == 1 and row['science_median_h'] == 15.0


def test_a_change_without_an_official_release_is_waiting_not_counted_as_done():
    c = [change('2026-12-02T20:00:00Z', []), change('2026-12-02T23:00:00Z', [], science=True)]
    lead = dora.compute(ev(changes=c))['lead']
    assert lead['changes'] == 0 and lead['median_h'] is None
    assert lead['waiting'] == dict(changes=2, oldest_h=4.0, science=1)
    assert any('lead time' in x for x in dora.compute(ev(changes=c))['left_out'])


def test_changes_from_before_diplo_was_on_pypi_are_ignored():
    c = [change('2026-11-20T00:00:00Z', ['v0.1.0'])]
    assert dora.compute(ev(changes=c))['lead']['changes'] == 0


def test_failure_rate_counts_failed_checks_but_not_cancelled_or_other_branches():
    attempts = [attempt('0.1.0-rc1', '2026-11-30T20:00:00Z', '2026-12-01T00:00:00Z'),
                attempt('0.1.0', '2026-12-01T05:00:00Z', '2026-12-01T10:00:00Z')]
    runs = [run('tests', 'failure', '2026-11-30T21:00:00Z'),          # blocks rc1
            run('tests', 'cancelled', '2026-12-01T06:00:00Z'),        # replaced by a newer push: not a block
            run('docs', 'failure', '2026-12-01T07:00:00Z'),           # not a gate on release pull requests
            dict(run('tests', 'failure', '2026-12-01T08:00:00Z'), branch='some-other-branch')]
    f = dora.compute(ev(attempts=attempts, runs=runs))['failure']
    assert (f['attempts'], f['blocked']) == (2, 1)
    assert f['range'][0] < 0.5 < f['range'][1]                     # two attempts say very little
    assert [r['label'] for r in f['per_release']] == ['0.1.0'] and f['per_release'][0]['blocked'] == 1


def test_failure_rate_is_unmeasured_without_release_pull_requests():
    r = dora.compute(ev())
    assert r['failure']['rate'] is None
    assert any('change failure rate' in x for x in r['left_out'])


def test_a_patch_release_is_a_deploy_like_a_minor_one_and_not_a_failure():
    r = dora.compute(ev())
    assert r['deploy']['official'] == 3                               # 0.1.0, 0.2.0 and the patch 0.2.1
    assert [g['label'] for g in r['deploy']['gaps']] == ['0.2.0', '0.2.1']
    assert r['deploy']['candidates'] == 1                             # 0.1.0rc1
    assert not r['restore']['incidents']                              # 0.2.1 following 0.2.0 is not an incident
    assert 'patched' not in r['failure']


def test_a_patch_release_gets_its_own_lead_time():
    changes = [change('2026-12-02T12:00:00Z', ['v0.2.1'])]
    rows = dora.compute(ev(changes=changes))['lead']['per_release']
    assert rows == [dict(label='0.2.1', changes=1, median_h=4.0, max_h=4.0, first_pypi_median_h=4.0,
                         science_changes=0, science_median_h=None)]


def test_time_to_restore_runs_from_first_failure_to_the_release_on_pypi():
    attempts = [attempt('0.2.0', '2026-12-02T00:00:00Z', '2026-12-02T10:00:00Z')]
    runs = [run('tests', 'failure', '2026-12-02T03:00:00Z'), run('trackway', 'failure', '2026-12-02T05:00:00Z')]
    inc = dora.compute(ev(attempts=attempts, runs=runs))['restore']['incidents']
    assert dict(label='0.2.0', hours=7.0, kind='blocked before release') in inc


def test_a_blocked_attempt_that_never_reached_pypi_is_left_out_not_counted_as_restored():
    attempts = [attempt('0.9.0', '2026-12-02T00:00:00Z', '2026-12-02T10:00:00Z')]
    runs = [run('tests', 'failure', '2026-12-02T03:00:00Z')]
    r = dora.compute(ev(attempts=attempts, runs=runs))
    assert not [i for i in r['restore']['incidents'] if i['label'] == '0.9.0']
    assert any('0.9.0' in x for x in r['left_out'])


def test_science_files_are_recognised():
    assert dora.is_science([('A', 'calibration/deep_tests_v11.yaml')])
    assert dora.is_science([('M', 'tools/transit/configs/v10.yaml')])
    assert not dora.is_science([('M', 'calibration/REGISTRY.csv'), ('M', 'docs/X.md')])
    assert not dora.is_science([('M', 'calibration/deep_tests_v10.yaml')])     # editing a frozen file is not a new cutoff


def test_the_signal_wait_number_is_always_listed_as_left_out():
    assert any('signal waits' in x for x in dora.compute(ev())['left_out'])


def test_wilson_range():
    lo, hi = dora.wilson(7, 26)
    assert 0.13 < lo < 0.14 and 0.45 < hi < 0.47
    assert dora.wilson(0, 0) is None


def test_strata_page_carries_the_delivery_numbers_or_says_they_are_not_measured():
    spec = importlib.util.spec_from_file_location('trackway', os.path.join(HERE, '..', 'scripts', 'trackway.py'))
    tw = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tw)
    none = tw.strata_html([])
    assert 'const DORA = null;' in none and 'not measured yet' in none
    page = tw.strata_html([], dora.compute(ev()))
    assert '"per_week": 11.2' in page and '__DORA__' not in page
