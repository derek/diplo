"""Trackway, the release benchmark (scripts/trackway.py, docs/TRACKWAY.md): the scoring and the budgets, on made-up
rows (no download, no DIPLO run). Each budget is made to fire once on purpose."""
import importlib.util
import os
import time

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
SPEC = importlib.util.spec_from_file_location('trackway', os.path.join(HERE, '..', 'scripts', 'trackway.py'))
tw = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(tw)


def sig(P, above=True, outcomes=('pass', 'pass')):
    return dict(P=P, above_cut=above, checks=[(f'test{i}', o, 1.0) for i, o in enumerate(outcomes)])


def row(kind, tic, secs=10.0, measured=True, **k):
    r = dict(id=f'{kind}-{tic}', kind=kind, tic=tic, version='9.9.9', measured=measured, result='measured',
             seconds=dict(download=5.0, search=secs, quick=1.0), seconds_total=5.0 + secs + 1.0, signals=[])
    r.update(k)
    return r


def base_rows(search_secs=10.0):
    return [row('planet', 1, search_secs, expect='within', found=True, within=True, outside=False),
            row('planet', 2, search_secs, expect='within', found=True, within=False, outside=True),
            row('planet', 3, search_secs, expect='outside', found=True, within=False, outside=True),
            row('upside_down', 4, search_secs, false_alarms=0),
            row('fake', 4, search_secs, found=True, within=True)]


def test_summary_counts_and_out_of():
    s = tw.summarize(base_rows(), 'a', 1)
    assert s['metrics'] == dict(planets_found=2, planets_within=1, false_positives_caught=1,
                                upside_down_false_alarms=0, fakes_found=1, fakes_within=1)
    assert s['out_of']['planets_found'] == 2 and s['out_of']['fakes_found'] == 1
    assert s['timing']['median_star_seconds'] == 11.0          # download left out


def test_not_measured_never_counts_as_a_pass():
    rows = base_rows()
    rows[0] = row('planet', 1, measured=False, expect='within', found=True, within=True)
    s = tw.summarize(rows, 'a', 1)
    assert s['metrics']['planets_within'] == 0 and s['unmeasured'] == ['planet-1']
    c = tw.compare(tw.summarize(base_rows(), 'a', 1), s)
    assert any(f.startswith('not measured') for f in c['flags'])


def test_all_within_needs_above_cut_and_every_test_passing():
    assert tw._all_within(sig(1.0))
    assert not tw._all_within(sig(1.0, above=False))
    assert not tw._all_within(sig(1.0, outcomes=('pass', 'unmeasured')))    # not measured is never a pass
    assert not tw._all_within(sig(1.0, outcomes=()))
    assert tw._all_within(sig(1.0, outcomes=('pass', 'info')))


def test_identical_runs_have_no_flags():
    a, b = tw.summarize(base_rows(), 'a', 1), tw.summarize(base_rows(), 'b', 1)
    c = tw.compare(a, b)
    assert c['flags'] == [] and c['changed_stars'] == []
    assert 'identical results' in tw.markdown(c)


def test_go_red_science_worse():
    worse = base_rows(); worse[4] = row('fake', 4, found=False, within=False)
    c = tw.compare(tw.summarize(base_rows(), 'a', 1), tw.summarize(worse, 'b', 1))
    assert any('planted fake planets found' in f for f in c['flags'])


def test_go_red_more_false_alarms():
    worse = base_rows(); worse[3] = row('upside_down', 4, false_alarms=2)
    c = tw.compare(tw.summarize(base_rows(), 'a', 1), tw.summarize(worse, 'b', 1))
    assert any('false alarms' in f for f in c['flags'])


def test_go_red_slower():
    c = tw.compare(tw.summarize(base_rows(10.0), 'a', 1), tw.summarize(base_rows(20.0), 'b', 1))
    assert any('median time per star' in f for f in c['flags'])
    assert any('step "search"' in f for f in c['flags'])


def test_changed_stars_listed():
    other = base_rows(); other[3]['signals'] = [sig(2.5)]
    c = tw.compare(tw.summarize(base_rows(), 'a', 1), tw.summarize(other, 'b', 1))
    assert c['changed_stars'] == ['upside_down-4']


def test_strata_newest_on_top(tmp_path):
    import json
    paths = []
    for label in ('0.2.0', '0.10.0', '0.2.1'):
        s = tw.summarize(base_rows(), label, 1)
        p = tmp_path / f'{label}.json'; p.write_text(json.dumps(s)); paths.append(str(p))
    md = tw.strata(paths)
    rows = [l.split('|')[1].strip() for l in md.splitlines() if l.startswith('| 0.')]
    assert rows == ['0.10.0', '0.2.1', '0.2.0']
    assert 'x-axis ["0.2.0", "0.2.1", "0.10.0"]' in md


@pytest.mark.parametrize('kind', ['planets', 'upside_down', 'fakes'])
@pytest.mark.parametrize('version', [1, 2])
def test_frozen_set_has_every_part(kind, version):
    bench = tw._load_set(tw.SETS[version])
    assert bench['version'] == version and bench[kind]


def test_set_v2_is_the_planned_100_runs():
    bench = tw._load_set(tw.SETS[2])
    js = tw.jobs(bench)
    ids = [tw._job_id(j) for j in js]
    assert len(js) == 100 and len(set(ids)) == 100                  # every run has its own id
    assert len(bench['planets']) == 22 and len(bench['long_orbits']) == 6
    assert len(bench['upside_down']) == 40 and len(bench['fakes']) == 32
    assert sum(p['expect'] == 'outside' for p in bench['planets']) == 8
    assert set(bench['speed_subset']) <= set(ids) and len(bench['speed_subset']) == 8
    assert {f['snr'] for f in bench['fakes']} == {6, 8, 11, 16}
    assert tw.DEFAULT_SET == tw.SETS[2] and tw.TRACKWAY_VERSION == 6


def test_long_orbits_have_their_own_line():
    rows = base_rows() + [row('long', 9, 10.0, found=True, within=False), row('long', 10, 10.0, found=False, within=False)]
    s = tw.summarize(rows, 'a', 2)
    assert s['metrics']['long_found'] == 1 and s['out_of']['long_found'] == 2 and s['metrics']['long_within'] == 0
    assert 'long_found' not in tw.summarize(base_rows(), 'a', 1)['metrics']     # set v1: no line, not a zero


def test_one_star_moving_in_a_big_line_is_noise_but_a_big_drop_blocks():
    assert not tw._beyond_noise('fakes_found', 23, 22, 32)          # one star of 32: inside the 95% range
    assert tw._beyond_noise('fakes_found', 23, 10, 32)              # a big drop: outside it
    assert tw._beyond_noise('false_positives_caught', 8, 7, 8)      # small lines keep the strict rule


def test_speed_from_the_subset_science_from_the_saved_result():
    before = tw.summarize(base_rows(), 'a', 2); before['run'] = 'old'
    after = tw.summarize(base_rows(20.0), 'b', 2); after['run'] = 'r1'
    sub = tw.summarize(base_rows()[:2], 'a', 2); sub['run'] = 'r1'
    c = tw.compare(before, after, sub)
    assert c['same_machines']                                       # the subset ran in the same run
    assert c['timing'][0]['before'] == sub['timing']['median_star_seconds']
    assert tw.gate(c)[0] == 'failure'                               # 2x slower on the subset
    assert not any(f.startswith('science') for f in c['flags'])     # science from the saved result: unchanged


def test_merge_reports_a_machine_that_stopped_early():
    p = tw.summarize(base_rows()[:1], 'a', 2)
    p = tw._tag(p, (0, 1), ['planet-1', 'planet-2'])
    m = tw.merge([p])
    assert 'planet-2' in m['unmeasured']


def test_strata_web_page_carries_every_layer(tmp_path):
    import json
    paths = []
    for label in ('0.1.0', '0.2.0'):
        s = tw.summarize(base_rows(), label, 1)
        p = tmp_path / f'{label}.json'; p.write_text(json.dumps(s)); paths.append(str(p))
    page = tw.strata_html(paths)
    assert page.startswith('<!doctype html>') and '__DATA__' not in page
    data = json.loads(page.split('const ALL = ', 1)[1].split(', W = ', 1)[0])
    assert [d['label'] for d in data] == ['0.1.0', '0.2.0'] and data[0]['median'] == 11.0
    assert 'download' not in data[0]['steps']                   # archive lookups stay out of the speed chart


def _save(tmp_path, label, trackway=None, rows=None):
    import json
    s = tw.summarize(rows or base_rows(), label, 1)
    if trackway is None:
        s.pop('trackway')                                   # a result from before Trackway had versions
    else:
        s['trackway'] = trackway
    p = tmp_path / f'{label}-{trackway}.json'; p.write_text(json.dumps(s))
    return str(p), s


def test_results_record_the_trackway_version():
    assert tw.summarize(base_rows(), 'a', 1)['trackway'] == tw.TRACKWAY_VERSION >= 2
    assert tw.trackway_of({}) == 1                          # files from before versioning are Trackway 1
    assert set(tw.TRACKWAY_CHANGES) == set(range(1, tw.TRACKWAY_VERSION + 1))


def test_go_red_comparing_across_trackway_versions(tmp_path):
    _, old = _save(tmp_path, '0.2.0')
    _, new = _save(tmp_path, '0.2.1', trackway=2)
    c = tw.compare(old, new)
    assert any(f.startswith('benchmark changed') for f in c['flags'])
    assert 'benchmark changed' in tw.markdown(c)
    assert not any(f.startswith('benchmark changed') for f in tw.compare(new, new)['flags'])


def test_strata_keeps_older_trackway_versions_apart(tmp_path):
    import json
    paths = [_save(tmp_path, v)[0] for v in ('0.1.0', '0.2.0', '0.2.1')]
    paths += [_save(tmp_path, v, trackway=2)[0] for v in ('0.2.1', '0.3.0')]
    md = tw.strata(paths)
    top, older = md.split('## Older benchmark: Trackway 1')
    assert 'x-axis ["0.2.1", "0.3.0"]' in top and '0.1.0' not in top
    assert '| 0.1.0 |' in older
    page = tw.strata_html(paths)
    data = json.loads(page.split('const ALL = ', 1)[1].split(', W = ', 1)[0])
    assert sorted({d['trackway'] for d in data}) == [1, 2]


def test_vetting_is_taken_out_of_search_null(monkeypatch, tmp_path):
    """run_one times pipeline.triage_star on its own and takes it out of "search_null" (Trackway 2)."""
    import sys, types
    now = [1000.0]                     # a fake clock: real sleeps overshoot on slow runners (macOS Intel, PR #35)
    monkeypatch.setattr(time, 'time', lambda: now[0])

    def tick(s):
        now[0] += s

    class Progress:
        def __init__(self, enabled=True):
            self.step_start = time.time()

        def done(self, name, *a, **k):
            self.step_start = time.time()

    pipeline = types.SimpleNamespace(triage_star=lambda *a, **k: tick(0.2))
    pipeline.deep_periodic = None

    def run(tic, period=None, out=None, log=None, progress=None, config=None):
        progress.step_start = time.time()
        tick(0.1); progress.done('search')
        tick(0.1); pipeline.triage_star(); pipeline.triage_star(); progress.done('search_null')
        return dict(result='not found', signals=[])
    pkg = types.ModuleType('transit'); pkg.__version__ = '9.9.9'
    pkg.cli = types.SimpleNamespace(run=run); pkg.data = types.SimpleNamespace(); pkg.inject = None
    pkg.pipeline = pipeline; pkg.progress = types.SimpleNamespace(Progress=Progress)
    monkeypatch.setitem(sys.modules, 'transit', pkg)
    row = tw.run_one(dict(kind='planet', tic=1, period=1.0, expect='within'), str(tmp_path))
    s = row['seconds']
    assert s['vetting'] == pytest.approx(0.4) and s['search_null'] == pytest.approx(0.1)   # 0.4 s of vetting moved out of search_null


def test_info_lookup_values_are_not_a_changed_result():
    a, b = base_rows(), base_rows()
    a[0]['signals'] = [dict(P=1.0, above_cut=True, checks=[('known.ffi_tce', 'info', None), ('test0', 'pass', 1.0)])]
    b[0]['signals'] = [dict(P=1.0, above_cut=True, checks=[('known.ffi_tce', 'info', 0.0), ('test0', 'pass', 1.0)])]
    assert tw.compare(tw.summarize(a, 'a', 1), tw.summarize(b, 'b', 1))['changed_stars'] == []
    b[0]['signals'][0]['checks'][1] = ('test0', 'pass', 1.5)          # a real test value still counts
    assert tw.compare(tw.summarize(a, 'a', 1), tw.summarize(b, 'b', 1))['changed_stars'] == ['planet-1']


def test_speed_index_adjusts_for_a_slower_machine():
    ref = tw.CALIBRATION_REFERENCE
    assert tw.speed_index([ref, ref * 2, ref * 2]) == 0.5           # median: a machine twice as slow
    assert tw.speed_index([]) is None and tw.speed_index([None]) is None    # no numpy: not measured
    fast = tw.summarize(base_rows(10.0), 'a', 1, calibration=[ref] * 3)
    slow = tw.summarize(base_rows(20.0), 'b', 1, calibration=[ref * 2] * 3)   # same DIPLO, machine twice as slow
    c = tw.compare(fast, slow)
    assert c['adjusted'] and not any(f.startswith('speed') for f in c['flags'])
    assert 'Machine-speed index: 1.00 (a) and 0.50 (b)' in tw.markdown(c)


def test_go_red_slower_after_adjusting():
    ref = tw.CALIBRATION_REFERENCE
    a = tw.summarize(base_rows(10.0), 'a', 1, calibration=[ref])
    b = tw.summarize(base_rows(20.0), 'b', 1, calibration=[ref])          # same machine speed, really slower
    assert any('median time per star' in f for f in tw.compare(a, b)['flags'])


def test_without_index_both_sides_stay_raw():
    a = tw.summarize(base_rows(10.0), 'a', 1, calibration=[tw.CALIBRATION_REFERENCE])
    b = tw.summarize(base_rows(10.0), 'b', 1)
    c = tw.compare(a, b)
    assert not c['adjusted'] and c['timing'][0]['before'] == c['timing'][0]['after']
    assert 'no machine-speed index' in tw.markdown(c)


def test_calibration_runs():
    pytest.importorskip('numpy')
    t = tw.calibrate()
    assert t and 0.05 < t < 30


def test_stars_are_shared_fairly_and_completely():
    js = tw.jobs(tw._load_set(tw.DEFAULT_SET))
    shares = [tw.shard_jobs(js, i, 4) for i in range(4)]
    ids = [tw._job_id(j) for s in shares for j in s]
    assert sorted(ids) == sorted(tw._job_id(j) for j in js)          # every star exactly once
    w = dict(zip([tw._job_id(j) for j in js], tw.job_weights(js)))
    loads = [sum(w[tw._job_id(j)] for j in s) for s in shares]
    assert max(loads) / (sum(loads) / 4) < 1.1                           # no machine gets a much bigger share
    assert shares == [tw.shard_jobs(js, i, 4) for i in range(4)]       # the same answer every time


def _part(label, rows, shard, k, run='r1'):
    s = tw.summarize(rows, label, 1, calibration=[tw.CALIBRATION_REFERENCE / k])
    return tw._tag(s, (shard, 2)) | dict(run=run)


def test_merge_joins_each_machines_share():
    rows = base_rows()
    a, b = _part('0.2.0', rows[:2], 0, 1.0), _part('0.2.0', rows[2:], 1, 0.5)
    m = tw.merge([b, a])
    assert [r['id'] for r in m['stars']][:2] == ['planet-1', 'planet-2'] and m['metrics'] == tw.summarize(rows, 'x', 1)['metrics']
    sa, sb = a['timing']['total_without_lookups'], b['timing']['total_without_lookups']
    assert m['timing']['speed_index'] == round((sa * 1.0 + sb * 0.5) / (sa + sb), 4)
    with pytest.raises(ValueError):
        tw.merge([a, _part('0.2.1', rows[2:], 1, 1.0)])


def test_same_run_compares_as_measured_and_star_by_star():
    a = tw._tag(tw.summarize(base_rows(10.0), 'a', 1, calibration=[tw.CALIBRATION_REFERENCE]), (0, 1)) | dict(run='r1')
    b = tw._tag(tw.summarize(base_rows(20.0), 'b', 1, calibration=[tw.CALIBRATION_REFERENCE * 2]), (0, 1)) | dict(run='r1')
    c = tw.compare(a, b)
    assert c['same_machines'] and not c['adjusted']
    assert any('median time per star' in f for f in c['flags'])       # really slower: the index is not used
    star = [r for r in c['timing'] if r['step'].startswith('change star by star')][0]
    assert abs(star['change'] - (21.0 / 11.0 - 1)) < 1e-9             # each star 11 s -> 21 s (download left out)
    assert 'same machine' in tw.markdown(c)


def test_gate_blocks_on_science_and_median_speed():
    base = dict(before='0.1', after='0.2')
    assert tw.gate(dict(base, flags=[]))[0] == 'success'
    assert tw.gate(dict(base, flags=['speed: median time per star 30% slower (budget 20%)']))[0] == 'failure'
    assert tw.gate(dict(base, flags=['speed: step "pixels" 60% slower in total (budget 50%)']))[0] == 'success'
    assert tw.gate(dict(base, flags=['science: known planets found again went from 4 to 3']))[0] == 'failure'
    assert tw.gate(dict(base, flags=['not measured: 1 star run(s) (x)']))[0] == 'failure'


def test_wilson_range_is_wide_for_few_stars():
    lo, hi = tw.wilson(4, 4)
    assert round(lo, 2) == 0.51 and hi == 1.0          # a perfect 4 of 4 is only known to be 51% to 100%
    assert tw.wilson(0, 8)[0] == 0.0 and round(tw.wilson(0, 8)[1], 2) == 0.32
    assert tw.wilson(0, 0) is None


def _fake_result(scale):
    stars = [dict(id=f's{i}', measured=True, seconds={}, seconds_total=100.0 * scale * (1 + 0.01 * i)) for i in range(6)]
    return dict(stars=stars, timing=dict(steps={'search': 1000.0 * scale}, total_without_lookups=600.0 * scale))


def test_noise_between_two_identical_runs():
    n = tw.noise(_fake_result(1.0), _fake_result(1.1))
    assert n['stars'] == 6 and abs(n['median_change'] - 0.1) < 1e-9
    assert 'machine noise' in tw.noise_markdown(n)
    assert tw.noise(dict(stars=[], timing=dict(steps={}, total_without_lookups=1)), _fake_result(1.0)) is None


def test_known_gaps_names_the_unmeasured_checks():
    r = dict(stars=[dict(tic=1, expect='within', measured=True, within=False, why='17 tests within their cutoffs, 1 not measured (Dip is on this star)'),
                    dict(tic=2, expect='within', measured=True, within=True, why='18 tests within their cutoffs')])
    assert tw.known_gaps(r) == ['TIC 1 (1 not measured (Dip is on this star))']


def test_stars_are_shared_by_measured_seconds_so_machines_finish_together():
    """5 Dec 2026: sharing by a guess per kind left Trackway machines 1h46 to 3h10 apart."""
    bench = tw._load_set(tw.DEFAULT_SET)
    js = tw.jobs(bench)
    measured = tw._measured_seconds()
    assert measured, 'benchmarks/job_seconds_v2.json is missing'
    w = dict(zip([tw._job_id(j) for j in js], tw.job_weights(js)))
    for n in (4, 8):
        loads = [sum(w[tw._job_id(j)] for j in tw.shard_jobs(js, i, n)) for i in range(n)]
        assert max(loads) / (sum(loads) / n) < 1.1                       # slowest machine within 10% of the average
        assert sorted(tw._job_id(j) for i in range(n) for j in tw.shard_jobs(js, i, n)) == sorted(w)   # every star once
    assert tw.job_weights([dict(kind='fake', tic=1, period=1, depth=1)], {}) == [1]   # nothing measured: the old guess


# ---------------------------------------------------------------------------------------------- Trackway 6: saved data
def test_a_star_that_asked_the_network_is_data_missing_not_a_pass():
    rows = base_rows()
    tw.mark_missing_data(rows[0], [dict(host='mast.stsci.edu'), dict(host='mast.stsci.edu'), dict(host='gea.esac.esa.int')])
    assert rows[0]['measured'] is False and rows[0]['result'] == 'data missing'
    assert rows[0]['missing_data'] == ['gea.esac.esa.int', 'mast.stsci.edu'] and rows[0]['requests_refused'] == 3
    assert rows[0]['why'].endswith('was: measured')                  # what the run said before it was marked
    s = tw.summarize(rows, 'b', 1, data=dict(mode='snapshot', snapshot='123'))
    assert s['missing_data'] == ['planet-1'] and 'planet-1' in s['unmeasured']
    assert s['metrics']['planets_found'] == 1                 # never counted
    c = tw.compare(tw.summarize(base_rows(), 'a', 1, data=dict(mode='snapshot', snapshot='123')), s)
    assert c['flags'][0].startswith('data missing: 1 star run(s)')
    state, line = tw.gate(c)
    assert state == 'failure' and line.startswith('data missing')   # loud, and named apart from "not measured"
    assert 'saved snapshot 123' in tw.markdown(c)


def test_results_say_where_their_data_came_from(monkeypatch):
    monkeypatch.setenv('TRACKWAY_DATA', '4242'); monkeypatch.setenv('TRACKWAY_DATA_CREATED', '2026-12-06T03:00:00Z')
    assert tw.summarize(base_rows(), 'a', 1)['data'] == dict(mode='snapshot', snapshot='4242', created_utc='2026-12-06T03:00:00Z')
    monkeypatch.setenv('TRACKWAY_DATA', 'live')
    assert tw.summarize(base_rows(), 'a', 1)['data'] == dict(mode='live')
    # merge keeps the machines' data source, not the report machine's environment
    p = tw._tag(tw.summarize(base_rows(), 'a', 1, data=dict(mode='snapshot', snapshot='7')), (0, 1), [])
    assert tw.merge([p])['data'] == dict(mode='snapshot', snapshot='7')


def test_go_red_comparing_runs_on_different_snapshots():
    a = tw.summarize(base_rows(), 'a', 1, data=dict(mode='snapshot', snapshot='1'))
    b = tw.summarize(base_rows(), 'b', 1, data=dict(mode='snapshot', snapshot='2'))
    assert any(f.startswith('data: the two sides ran on different data') for f in tw.compare(a, b)['flags'])
    assert tw.gate(tw.compare(a, b))[0] == 'success'          # reported, not blocking
    assert not any(f.startswith('data:') for f in tw.compare(a, tw.summarize(base_rows(), 'b', 1, data=a['data']))['flags'])


def test_find_snapshot_takes_the_newest_complete_young_one():
    from datetime import datetime, timezone
    now = datetime(2026, 12, 20, tzinfo=timezone.utc)
    ready = [dict(workflow_run=dict(id=1), created_at='2026-12-01T00:00:00Z', expired=False),
             dict(workflow_run=dict(id=2), created_at='2026-12-10T00:00:00Z', expired=False),   # a part expired
             dict(workflow_run=dict(id=3), created_at='2026-12-19T00:00:00Z', expired=True)]
    parts = {1: [tw.part_name(i, 3) for i in range(3)] + ['trackway-1-0'], 2: [tw.part_name(0, 2)], 3: []}
    got = tw.find_snapshot(ready, lambda r: parts[r], now)
    assert got == dict(run='1', created_utc='2026-12-01T00:00:00Z', parts=3)
    assert tw.find_snapshot(ready, lambda r: parts[r], now, max_age_days=10) is None   # too old: fetch live
    assert tw.find_snapshot([], lambda r: [], now) is None


def test_freshen_makes_old_copies_look_new_and_keeps_which_is_newest(tmp_path):
    import sqlite3
    lst = tmp_path / 'root' / 'lists' / 'exofop_toi'; lst.mkdir(parents=True)
    f = lst / '2026-11-01.csv'; f.write_text('toi\n')
    os.utime(f, (1e9, 1e9))
    packs = tmp_path / 'root' / 'packs' / 'sectors'; packs.mkdir(parents=True)
    for name, ts in (('part-a.sqlite', 1000.0), ('part-b.sqlite', 2000.0)):
        c = sqlite3.connect(packs / name)
        c.execute('CREATE TABLE kv (k TEXT PRIMARY KEY, ts REAL NOT NULL, v BLOB NOT NULL)')
        c.execute('INSERT INTO kv VALUES (?,?,?)', ('1', ts, b'x')); c.commit(); c.close()
    now = 5e9
    n, rows = tw.freshen([str(tmp_path / 'root')], now=now)
    assert n == 3 and rows == 2 and os.path.getmtime(f) == now
    ts = {p.name: sqlite3.connect(p).execute('SELECT ts FROM kv').fetchone()[0] for p in packs.iterdir()}
    assert ts == {'part-a.sqlite': now - 1000.0, 'part-b.sqlite': now}


def test_offline_proxy_refuses_and_logs_every_request(tmp_path):
    import threading, urllib.request, urllib.error
    spec = importlib.util.spec_from_file_location('offline_proxy', os.path.join(HERE, '..', 'scripts', 'offline_proxy.py'))
    op = importlib.util.module_from_spec(spec); spec.loader.exec_module(op)
    log = tmp_path / 'req.jsonl'
    srv = op.Server(('127.0.0.1', 0), op.make_handler(str(log)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        proxy = f'http://127.0.0.1:{srv.server_address[1]}'
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({'http': proxy, 'https': proxy}))
        for url in ('http://archive.example/a?x=1', 'https://mast.stsci.edu/tesscut/api'):
            with pytest.raises((urllib.error.URLError, OSError)):
                opener.open(url, timeout=10)
    finally:
        srv.shutdown(); srv.server_close()
    rows, at = op.read_log(str(log))
    assert [(r['host'], r['method']) for r in rows] == [('archive.example', 'GET'), ('mast.stsci.edu', 'CONNECT')]
    assert op.read_log(str(log), at) == ([], at)           # only what came after
    assert op.host_of('CONNECT', 'gea.esac.esa.int:443') == 'gea.esac.esa.int'


def test_run_many_marks_a_star_that_asked_the_network(monkeypatch, tmp_path):
    # a stand-in "DIPLO" that writes one request to the log for one star, as the offline proxy would
    log = tmp_path / 'req.jsonl'; log.write_text('')
    monkeypatch.setenv('TRACKWAY_OFFLINE_LOG', str(log))
    bench = tmp_path / 'set.yaml'
    bench.write_text('version: 1\nplanets: []\nupside_down: [11, 12]\nfakes: []\n')
    fake = tmp_path / 'fake_python'
    fake.write_text(f'''#!/bin/sh
job="$4"; out="$8"
case "$job" in *12*) echo '{{"host": "mast.stsci.edu"}}' >> {log} ;; esac
echo '{{"id": "x", "kind": "upside_down", "tic": 1, "measured": true, "result": "measured", "seconds": {{}}, "seconds_total": 1.0, "signals": [], "false_alarms": 0, "version": "9"}}' > "$out"
''')
    fake.chmod(0o755)
    monkeypatch.setattr(tw, 'calibrate', lambda: 1.0)
    path, = tw.run_many([('v', str(fake))], str(bench), str(tmp_path / 'out'))
    import json
    res = json.load(open(path))
    assert [r.get('result') for r in res['stars']] == ['measured', 'data missing']
    assert res['missing_data'] == ['x'] and res['stars'][1]['missing_data'] == ['mast.stsci.edu']


def test_each_result_names_its_processor():
    # 0.8.1: two upside-down stars' signal lists followed the GitHub machine's processor model, not the DIPLO version,
    # so every result records the model and a star's science is compared like for like.
    m = tw.cpu_model()
    assert m is None or (isinstance(m, str) and m)
    import inspect
    assert 'cpu=cpu_model()' in inspect.getsource(tw)


def test_changed_stars_say_why():
    chk = lambda v: [['pixel.host', 'pass' if v is not None else 'unmeasured', v]]
    a = dict(id='x', result='measured', signals=[dict(P=3.9, checks=chk(165.1))], cpu='A')
    b = dict(a, signals=[dict(P=3.9, checks=chk(None))])
    assert 'outage' in tw.why_changed(a, b)
    c = dict(a, signals=[dict(P=3.91, checks=chk(165.1))], cpu='B')
    assert tw.why_changed(a, c).startswith('different processors')
    assert tw.why_changed(a, dict(c, cpu='A')) == 'numbers moved'


def test_prefetch_asks_for_every_cutout_and_cone_size_in_the_cutoff_files(monkeypatch, tmp_path):
    import sys, types
    (tmp_path / 'deep_tests_v1.yaml').write_text('pixel:\n  radius_arcsec: 60\n  cutout_size: 15\n  scene_radius_arcsec: 160\n')
    (tmp_path / 'deep_tests_v2.yaml').write_text('aperture:\n  cutout_size: 21\n  neighbour_radius_arcsec: 80\n')
    asked = []
    lc = types.SimpleNamespace(
        gaia_for_tic=lambda t: asked.append(('match', t)),
        tesscut=lambda t, size: asked.append(('cut', t, size)),
        gaia_cone=lambda t, radius_arcsec: (_ for _ in ()).throw(RuntimeError('down')) if radius_arcsec == 80
        else asked.append(('cone', t, radius_arcsec)),
        flush_packs=lambda: None)
    paths = types.SimpleNamespace(CAL_DIR=str(tmp_path))
    monkeypatch.setitem(sys.modules, 'lccache', lc)
    monkeypatch.setitem(sys.modules, 'transit', types.SimpleNamespace(paths=paths))
    monkeypatch.setitem(sys.modules, 'transit.paths', paths)
    js = [dict(kind='planet', tic=5), dict(kind='upside_down', tic=6), dict(kind='long', tic=7)]
    bad = tw.prefetch(js, log=lambda *_: None)
    assert bad == 2                                           # the 80" cone failed for both stars: logged, not fatal
    assert {a for a in asked if a[0] == 'cut'} == {('cut', t, s) for t in (5, 7) for s in (15, 21)}
    assert {a for a in asked if a[0] == 'cone'} == {('cone', t, r) for t in (5, 7) for r in (60.0, 160.0)}
    assert not any(a[1] == 6 for a in asked)                  # upside-down stars never reach the pixel tests
