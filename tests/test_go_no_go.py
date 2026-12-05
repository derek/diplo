import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'scripts'))
import go_no_go as g

OK = dict(release_state='success', scorecard_state='success', trackway_state='success', tests_ok=True,
          nightly='success', saved_data_age_days=1.0)


def calls(**kw):
    return {n: c for n, c, _ in g.poll(**{**OK, **kw})}


def test_all_go():
    assert 'GO for release' in g.render(g.poll(**OK, extra=GOOD))
    assert 'NO-GO' in g.render(g.poll(**OK))          # inputs not read: not measured, never Go


def test_each_seat_can_say_no_go_and_not_measured_is_no_go():
    assert calls(tests_ok=None)['Chief Engineer'] == 'No-Go'
    assert calls(trackway_state='pending')['Chief Engineer'] == 'No-Go'
    assert calls(nightly='failure')['Chief Medical Officer'] == 'No-Go'
    assert calls(saved_data_age_days=None)['Chief Medical Officer'] == 'No-Go'
    assert calls(saved_data_age_days=9)['Chief Medical Officer'] == 'No-Go'
    assert calls(scorecard_state=None)['Flight Director'] == 'No-Go'
    assert calls(held=True)['Flight Director'] == 'No-Go'


def test_flight_director_waits_for_every_seat():
    c = g.poll(**{**OK, 'nightly': 'failure'}, extra=GOOD)
    assert c[-1][1] == 'No-Go' and 'Chief Medical Officer' in c[-1][2]
    assert 'NO-GO' in g.render(c)


import datetime
GOOD = dict(today=datetime.date(2026, 12, 5), fable_spend=20.0, roadmap_body='A plain sentence about what changes for users in this release.\n\nMore.',
            astrobot_up=True, pr_body='### Features\n* faster step', science_count=1, version=(0, 7, 0), next_minor=(0, 7))


def seats(**kw):
    x = {**GOOD, **kw.pop('x', {})}
    return {n: c for n, c, _ in g.poll(**{**OK, **kw, 'extra': x})}


def test_all_seven_go_and_flight_director_last():
    s = g.poll(**OK, extra=GOOD)
    assert [n for n, *_ in s] == ['Science Officer', 'Chief Engineer', 'Chief Medical Officer', 'Quartermaster',
                                  'Communications Officer', 'Counselor', 'Helmsman', 'Flight Director']
    assert {c for _, c, _ in s} == {'Go'}


def test_quartermaster():
    assert seats(x=dict(fable_spend=500.0))['Quartermaster'] == 'No-Go'
    assert seats(x=dict(fable_spend=None))['Quartermaster'] == 'No-Go'
    assert seats(x=dict(today=datetime.date(2027, 1, 1)))['Quartermaster'] == 'No-Go'


def test_communications_officer():
    assert seats(x=dict(roadmap_body=''))['Communications Officer'] == 'No-Go'
    assert seats(x=dict(roadmap_body='TBD ' + 'x' * 60))['Communications Officer'] == 'No-Go'
    assert seats(x=dict(astrobot_up=False))['Communications Officer'] == 'No-Go'
    assert seats(x=dict(astrobot_up=None))['Communications Officer'] == 'No-Go'


def test_counselor_words_and_quoted_rule_text():
    assert seats(x=dict(pr_body='we discovered a planet'))['Counselor'] == 'No-Go'
    assert seats(x=dict(roadmap_body='A plain sentence of enough length: a Strong planet is claimed here.'))['Counselor'] == 'No-Go'
    assert seats(x=dict(pr_body='the rule is never "discovered" or "confirmed"'))['Counselor'] == 'Go'
    assert seats(x=dict(pr_body=None))['Counselor'] == 'No-Go'


def test_helmsman():
    assert seats(x=dict(science_count=2))['Helmsman'] == 'No-Go'
    assert seats(x=dict(science_count=None))['Helmsman'] == 'No-Go'
    assert seats(x=dict(version=(0, 7, 1), science_count=1))['Helmsman'] == 'No-Go'
    assert seats(x=dict(version=(0, 9, 0), next_minor=(0, 8)))['Helmsman'] == 'No-Go'
    assert seats(x=dict(version=(0, 7, 1), science_count=0))['Helmsman'] == 'Go'


def test_next_roadmap_minor_and_spend():
    rm = '| 0.5 | a | b |\n| 0.7 | a | b |\n| 0.8 | x | y |\n| 0.1 to 0.4 | z | z |'
    assert g.next_roadmap_minor(rm, (0, 6)) == (0, 7)
    assert g.fable_spend(['Fable review ... about $1.35, 4 min', 'other about $9.00']) == 1.35


def test_spend_ignores_the_crew_card_itself():
    card = g.MARKER + '\n| Quartermaster | **No-Go** | Fable reviews cost about $990 in 30 days |'
    assert g.fable_spend([card, 'Fable review ... about $0.69, 3 min']) == 0.69
    assert 'only reports' in g.render([('Helmsman', g.GO, 'x')])


def test_quoted_tool_message_is_not_a_hit():
    assert g.banned_words('The tool said ("Insufficient information to validate") and we kept it.') == []
    assert g.banned_words('we validate the result') == ['validate']
