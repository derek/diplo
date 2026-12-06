"""The Fable review script (scripts/fable_review.py): an unmeasured review is never a pass; no API call is made here."""
import importlib.util
import os

HERE = os.path.dirname(__file__)
SPEC = importlib.util.spec_from_file_location('fable_review', os.path.join(HERE, '..', 'scripts', 'fable_review.py'))
fr = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(fr)

ANSWER = dict(verdict='blocking_concerns', summary='One blocking concern.', scorecard_cannot_see='x', could_not_check='y',
              findings=[dict(severity='blocking', title='t', what_could_go_wrong='w', where='a.py:1',
                             check_that_would_show_it='c'),
                        dict(severity='minor', title='m', what_could_go_wrong='w', where='b.py:2',
                             check_that_would_show_it='c')])


def test_no_key_is_not_measured(monkeypatch):
    monkeypatch.delenv('ANTHROPIC_API_KEY', raising=False)
    ans, usage, problem = fr.review('text')
    assert ans is None and 'ANTHROPIC_API_KEY' in problem          # never a pass


def test_an_api_failure_is_not_measured(monkeypatch):
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'sk-test-not-real')
    monkeypatch.setattr(fr.os, 'environ', {**os.environ, 'ANTHROPIC_API_KEY': 'k'})
    import types, sys
    boom = types.ModuleType('anthropic')

    class Client:
        def __init__(self, **kw): pass
        @property
        def messages(self): raise RuntimeError('network down')
    boom.Anthropic = Client
    monkeypatch.setitem(sys.modules, 'anthropic', boom)
    ans, usage, problem = fr.review('text')
    assert ans is None and 'API call failed' in problem


def test_the_schema_matches_what_the_renderer_reads():
    assert set(fr.SCHEMA['required']) == {'verdict', 'summary', 'findings', 'scorecard_cannot_see', 'could_not_check'}
    body = fr.render(ANSWER, dict(input_tokens=1000, output_tokens=500), 120, ['n'], 'abcdef123', None)
    assert 'BLOCKING concerns' in body and 'review-answered' in body and 'BLOCKING: t' in body and 'MINOR: m' in body
    clean = dict(ANSWER, verdict='no_blocking_concerns', findings=[])
    body = fr.render(clean, dict(input_tokens=1000, output_tokens=500), 120, [], 'abcdef123', None)
    assert 'no blocking concerns' in body and 'review-answered' not in body


def test_cost_uses_the_published_rates():
    assert abs(fr.cost(dict(input_tokens=1_000_000, output_tokens=1_000_000)) - sum(fr.PRICES[fr.MODEL])) < 1e-9     # Opus 5.5: $4 + $20


def test_first_review_is_high_and_a_re_review_is_medium():
    assert fr.pick_effort('auto', True) == 'high'
    assert fr.pick_effort('auto', False) == 'medium'
    assert fr.pick_effort('low', True) == 'low'                 # an explicit choice always wins


def test_review_runs_on_opus_for_now_and_prices_it_as_opus():
    """Derek, 6 Dec 2026: Opus instead of Fable, for now (half the price)."""
    assert fr.MODEL == 'claude-opus-5-5' or os.environ.get('REVIEW_MODEL')
    assert fr.cost(dict(input_tokens=1_000_000, output_tokens=0)) == fr.PRICES[fr.MODEL][0]
