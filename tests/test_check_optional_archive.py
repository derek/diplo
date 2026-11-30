"""diplo check: an outage of an archive that feeds only information-only tests warns but does not fail."""
import io

import requests

from transit import selftest
from transit.outcome import PASS


class _Ok:
    status_code = 200

    def close(self):
        pass


def _fake_get(down):
    def get(url, **kw):
        if down in url:
            raise requests.exceptions.ConnectTimeout('timed out')
        return _Ok()
    return get


def _run(monkeypatch, down):
    monkeypatch.setattr(selftest, '_imports', lambda *a: [(PASS, 'imports')])
    monkeypatch.setattr(selftest, '_folders', lambda *a, **k: [(PASS, 'folders')])
    monkeypatch.setattr(selftest, '_setup_done', lambda *a: None)
    monkeypatch.setattr(requests, 'get', _fake_get(down))
    out = io.StringIO()
    return selftest.run(stream=out, colour=False), out.getvalue()


def test_an_information_only_archive_down_still_says_ready(monkeypatch):
    code, text = _run(monkeypatch, 'vizier')
    assert code == 0 and 'Ready' in text and 'VizieR' in text and 'not reachable' in text


def test_a_needed_archive_down_fails(monkeypatch):
    code, text = _run(monkeypatch, 'mast.stsci.edu/api')
    assert code == 1 and 'Not ready' in text
