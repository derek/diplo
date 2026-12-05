import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'scripts'))
import go_no_go as g

OK = dict(release_state='success', scorecard_state='success', trackway_state='success', tests_ok=True,
          nightly='success', saved_data_age_days=1.0)


def calls(**kw):
    return {n: c for n, c, _ in g.poll(**{**OK, **kw})}


def test_all_go():
    assert set(calls().values()) == {'Go'}
    assert 'GO for release' in g.render(g.poll(**OK))


def test_each_seat_can_say_no_go_and_not_measured_is_no_go():
    assert calls(tests_ok=None)['Chief Engineer'] == 'No-Go'
    assert calls(trackway_state='pending')['Chief Engineer'] == 'No-Go'
    assert calls(nightly='failure')['Chief Medical Officer'] == 'No-Go'
    assert calls(saved_data_age_days=None)['Chief Medical Officer'] == 'No-Go'
    assert calls(saved_data_age_days=9)['Chief Medical Officer'] == 'No-Go'
    assert calls(scorecard_state=None)['Flight Director'] == 'No-Go'
    assert calls(held=True)['Flight Director'] == 'No-Go'


def test_flight_director_waits_for_every_seat():
    c = g.poll(**{**OK, 'nightly': 'failure'})
    assert c[-1][1] == 'No-Go' and 'Chief Medical Officer' in c[-1][2]
    assert 'NO-GO' in g.render(c)
