"""diplo check --local: checks only this computer, so an archive outage cannot fail a release check, and it never
reports an archive as reachable (1 Dec 2026)."""
import io

import pytest
import requests

from transit import cli, selftest
from transit.outcome import FAIL, PASS


def _run(monkeypatch, archives, imports=PASS):
    monkeypatch.setattr(selftest, '_imports', lambda *a: [(imports, 'imports')])
    monkeypatch.setattr(selftest, '_folders', lambda *a, **k: [(PASS, 'folders')])
    monkeypatch.setattr(selftest, '_setup_done', lambda *a: None)

    def down(url, **kw):
        raise requests.exceptions.ConnectTimeout('timed out')
    monkeypatch.setattr(requests, 'get', down)
    out = io.StringIO()
    return selftest.run(stream=out, colour=False, archives=archives), out.getvalue()


def test_every_archive_down_fails_the_full_check(monkeypatch):
    code, text = _run(monkeypatch, archives=True)
    assert code == 1 and 'Not ready' in text


def test_every_archive_down_does_not_fail_the_local_check(monkeypatch):
    code, text = _run(monkeypatch, archives=False)
    assert code == 0 and 'not checked' in text and 'not reachable' not in text
    assert 'everything DIPLO needs works' not in text           # never claims the archives work
    assert 'optional is missing' not in text


def test_the_local_check_still_fails_on_a_local_problem(monkeypatch):
    code, text = _run(monkeypatch, archives=False, imports=FAIL)
    assert code == 1 and 'Not ready' in text


@pytest.mark.parametrize('argv, archives', [(['check'], True), (['check', '--local'], False),
                                            (['check', '--config', 'quick', '--local'], False)])
def test_the_command_passes_local_through(monkeypatch, argv, archives):
    seen = {}
    monkeypatch.setattr(selftest, 'run', lambda config=None, archives=True: seen.setdefault('a', archives) and 0)
    cli.main(argv)
    assert seen['a'] is archives
