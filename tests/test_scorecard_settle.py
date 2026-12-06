"""The deep scorecard waits for a branch to settle before it starts (scripts/scorecard_reuse.py settle, 6 Dec 2026)."""
import importlib.util
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location('scorecard_reuse', os.path.join(ROOT, 'scripts', 'scorecard_reuse.py'))
sr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sr)


class Clock:
    def __init__(self, age):
        self.age = age
        self.slept = 0

    def sleep(self, s):
        self.slept += s
        self.age += s / 60


def run(age, heads, minutes=20):
    c, seq = Clock(age), list(heads)
    head = lambda: seq.pop(0) if len(seq) > 1 else seq[0]
    out = sr.settle('o/r', 'abc', 'branch', minutes, poll_seconds=60, age=lambda: c.age, head=head,
                    sleep=c.sleep, say=lambda m: None)
    return out, c.slept / 60


def test_an_old_commit_is_scored_at_once():
    assert run(25, ['abc']) == ('settled', 0)


def test_a_young_commit_waits_until_it_is_old_enough():
    out, waited = run(11, ['abc'])
    assert out == 'settled' and 8.9 < waited < 9.1


def test_go_red_a_newer_push_while_waiting_replaces_it():
    out, waited = run(5, ['abc', 'abc', 'abc', 'def'])
    assert out == 'replaced' and waited < 4


def test_a_commit_already_replaced_is_not_scored_even_when_old():
    assert run(60, ['def'])[0] == 'replaced'


def test_an_unreadable_branch_scores_the_commit_never_a_pass():
    def boom():
        raise RuntimeError('API down')
    out = sr.settle('o/r', 'abc', 'branch', 20, age=lambda: 1, head=boom, sleep=lambda s: None, say=lambda m: None)
    assert out == 'settled'           # the full scorecard runs, as before


def test_no_branch_name_only_waits_for_age():
    c = Clock(19)
    assert sr.settle('o/r', 'abc', '', 20, age=lambda: c.age, head=lambda: 'zzz', sleep=c.sleep,
                     say=lambda m: None) == 'settled'


def test_status_texts_fit_and_end_in_the_fingerprint():
    for kind in ('settling', 'replaced'):
        t = sr.status_text(kind, '0123456789abcdef', 20)
        assert len(t) <= 139 and t.endswith('[fp 0123456789abcdef]')
