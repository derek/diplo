"""Trackway, the release benchmark (scripts/trackway.py, docs/TRACKWAY.md): the scoring and the budgets, on made-up
rows (no download, no DIPLO run). Each budget is made to fire once on purpose."""
import importlib.util
import os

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
def test_frozen_set_has_every_part(kind):
    bench = tw._load_set(tw.DEFAULT_SET)
    assert bench['version'] == 1 and bench[kind]


def test_strata_web_page_carries_every_layer(tmp_path):
    import json
    paths = []
    for label in ('0.1.0', '0.2.0'):
        s = tw.summarize(base_rows(), label, 1)
        p = tmp_path / f'{label}.json'; p.write_text(json.dumps(s)); paths.append(str(p))
    page = tw.strata_html(paths)
    assert page.startswith('<!doctype html>') and '__DATA__' not in page
    data = json.loads(page.split('const D = ', 1)[1].split(', W = ', 1)[0])
    assert [d['label'] for d in data] == ['0.1.0', '0.2.0'] and data[0]['median'] == 11.0
    assert 'download' not in data[0]['steps']                   # archive lookups stay out of the speed chart
