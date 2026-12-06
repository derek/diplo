"""Gaia queries use another copy of the catalogue when one does not answer (Derek, 3 Dec 2026: "always look for
other sources of data when timeouts occur or servers are unavailable"). Heidelberg timed out on 3 Dec 2026 while
ESA's archive was up. Offline: the archive answers are faked; each rule is also made to fail once on purpose."""
import importlib.util

import pandas as pd
import pytest

import lccache as _installed                  # DIPLO runs its tests against the installed package
spec = importlib.util.spec_from_file_location('lccache_copies_test', _installed.__file__)
lc = importlib.util.module_from_spec(spec); spec.loader.exec_module(lc)

HEIDELBERG, ESA, ESA_ASYNC = lc.GAIA_TAP_COPIES
CSV = b'source_id,ra\n111,280.0\n'


def fake_http(monkeypatch, answers):
    """answers: url -> bytes, or an Exception to raise (an outage). Records the urls asked, in order."""
    asked = []

    def http(url, **k):
        asked.append(url)
        a = answers[url]
        if isinstance(a, Exception):
            raise a
        return a
    monkeypatch.setattr(lc, '_http', http)
    lc.GAIA_TAP_USED.clear()
    lc._GAIA_LACKS.clear()
    lc._GAIA_LAST_GOOD[0] = None
    lc._GAIA_LAST_GOOD_BY_RELEASE.clear()
    monkeypatch.setattr(lc, '_tap_async', lambda url, adql, timeout: http(url))
    return asked


def test_the_copies_are_heidelberg_esa_and_esa_queued():
    assert HEIDELBERG == lc.GAIA_TAP and 'heidelberg' in HEIDELBERG and 'esac.esa.int' in ESA
    assert ESA_ASYNC.endswith('/async') and 'esac.esa.int' in ESA_ASYNC


DR3 = 'SELECT * FROM gaiadr3.gaia_source WHERE source_id IN (111)'
DR4 = 'SELECT * FROM gaiadr4.gaia_source WHERE source_id IN (111)'


def test_heidelberg_timeout_is_answered_by_esa(monkeypatch):
    asked = fake_http(monkeypatch, {HEIDELBERG: lc.FetchError('ReadTimeout'), ESA: CSV, ESA_ASYNC: CSV})
    df = lc._tap_csv(lc.GAIA_TAP, DR4)
    assert list(df.source_id) == [111] and df.attrs['source'] == ESA
    assert asked == [HEIDELBERG, ESA] and lc.GAIA_TAP_USED == {ESA: 1}


def test_dr3_questions_go_to_esa_first(monkeypatch):
    # 6 Dec 2026: Heidelberg serves gaiadr4 only and answers every gaiadr3 question with HTTP 400 "Unknown table"
    asked = fake_http(monkeypatch, {HEIDELBERG: lc.FetchError('HTTP 400'), ESA: CSV, ESA_ASYNC: CSV})
    assert lc._tap_csv(lc.GAIA_TAP, DR3).attrs['source'] == ESA and asked == [ESA]
    asked.clear()
    lc._tap_csv(lc.GAIA_TAP, DR4)
    assert asked[0] == HEIDELBERG                               # DR4 questions still start at Heidelberg


def test_esa_queue_full_goes_to_esas_queued_route(monkeypatch):
    # the fresh-install run of 6 Dec 2026: ESA's quick route refused ("maximum number of synchronous queued jobs")
    asked = fake_http(monkeypatch, {HEIDELBERG: lc.FetchError('HTTP 400'), ESA: lc.FetchError('HTTP 503'),
                                    ESA_ASYNC: CSV})
    assert lc._tap_csv(lc.GAIA_TAP, DR3).attrs['source'] == ESA_ASYNC and asked == [ESA, ESA_ASYNC]


def test_go_red_the_old_order_loses_the_dr3_tests(monkeypatch):
    # the rule failing on purpose: Heidelberg-then-ESA (0.7.x) with ESA's quick route full is not measured
    fake_http(monkeypatch, {HEIDELBERG: lc.FetchError('HTTP 400'), ESA: lc.FetchError('HTTP 503'), ESA_ASYNC: CSV})
    monkeypatch.setattr(lc, 'GAIA_TAP_COPIES', (HEIDELBERG, ESA))
    monkeypatch.setattr(lc, 'GAIA_RELEASE_ORDER', {})
    with pytest.raises(lc.FetchError):
        lc._tap_csv(lc.GAIA_TAP, DR3)


def test_a_copy_that_lacks_a_release_is_not_asked_again(monkeypatch):
    asked = fake_http(monkeypatch, {HEIDELBERG: lc.FetchError('HTTP 400'), ESA: lc.FetchError('ReadTimeout'),
                                    ESA_ASYNC: CSV})
    monkeypatch.setattr(lc, 'GAIA_RELEASE_ORDER', {})          # Heidelberg asked first, as in 0.7.x
    lc._tap_csv(lc.GAIA_TAP, DR3)
    assert asked == [HEIDELBERG, ESA, ESA_ASYNC]
    asked.clear(); lc._GAIA_LAST_GOOD[0] = None; lc._GAIA_LAST_GOOD_BY_RELEASE.clear()
    lc._tap_csv(lc.GAIA_TAP, DR3)
    assert HEIDELBERG not in asked                              # it said "unknown table" and another copy answered


def test_a_bad_question_everywhere_marks_no_copy(monkeypatch):
    fake_http(monkeypatch, {HEIDELBERG: lc.FetchError('HTTP 400'), ESA: lc.FetchError('HTTP 400'),
                            ESA_ASYNC: lc.FetchError('HTTP 400')})
    with pytest.raises(lc.FetchError):
        lc._tap_csv(lc.GAIA_TAP, DR3)
    assert not lc._GAIA_LACKS


def test_go_red_without_the_second_copy_the_timeout_is_not_measured(monkeypatch):
    # the rule failing on purpose: with only one copy (the old behaviour) the same outage raises
    fake_http(monkeypatch, {HEIDELBERG: lc.FetchError('ReadTimeout'), ESA: CSV, ESA_ASYNC: CSV})
    monkeypatch.setattr(lc, 'GAIA_TAP_COPIES', (HEIDELBERG,))
    with pytest.raises(lc.FetchError):
        lc._tap_csv(lc.GAIA_TAP, 'SELECT 1')


def test_heidelberg_is_asked_first_and_esa_only_when_needed(monkeypatch):
    asked = fake_http(monkeypatch, {HEIDELBERG: CSV, ESA: lc.FetchError('should not be asked'), ESA_ASYNC: CSV})
    assert lc._tap_csv(lc.GAIA_TAP, 'SELECT 1').attrs['source'] == HEIDELBERG and asked == [HEIDELBERG]


def test_after_a_fallback_the_copy_that_answered_is_asked_first(monkeypatch):
    # Heidelberg timing out on every query cost the 3 Dec deep scorecard its time limit
    asked = fake_http(monkeypatch, {HEIDELBERG: lc.FetchError('ReadTimeout'), ESA: CSV, ESA_ASYNC: CSV})
    lc._tap_csv(lc.GAIA_TAP, 'SELECT 1')
    lc._tap_csv(lc.GAIA_TAP, 'SELECT 2')
    assert asked == [HEIDELBERG, ESA, ESA]
    asked.clear()
    lc._GAIA_LAST_GOOD[0] = None                        # go red: without remembering, every query waits again
    lc._tap_csv(lc.GAIA_TAP, 'SELECT 3')
    assert asked == [HEIDELBERG, ESA]


def test_every_copy_down_is_an_outage_never_an_empty_answer(monkeypatch):
    fake_http(monkeypatch, {HEIDELBERG: lc.FetchError('ReadTimeout'), ESA: b'<!doctype html><html>maintenance</html>',
                            ESA_ASYNC: lc.FetchError('HTTP 503')})
    with pytest.raises(lc.FetchError) as e:
        lc._tap_csv(lc.GAIA_TAP, 'SELECT 1')
    assert 'ReadTimeout' in str(e.value) and 'HTML' in str(e.value)     # both reasons are kept


def test_other_archives_are_not_sent_to_gaia(monkeypatch):
    other = 'https://exoplanetarchive.ipac.caltech.edu/TAP/sync'
    asked = fake_http(monkeypatch, {other: lc.FetchError('down'), HEIDELBERG: CSV, ESA: CSV, ESA_ASYNC: CSV})
    with pytest.raises(lc.FetchError):
        lc._tap_csv(other, 'SELECT 1')
    assert asked == [other]


def test_cached_gaia_query_replays_with_the_network_off(monkeypatch, tmp_path):
    # TRICERATOPS's Gaia questions are kept, so a release check with the network off can answer them
    monkeypatch.setattr(lc, 'ROOT', str(tmp_path), raising=False)
    monkeypatch.setattr(lc, '_store', _tmp_store(), raising=True)
    fake_http(monkeypatch, {HEIDELBERG: lc.FetchError('ReadTimeout'), ESA: CSV, ESA_ASYNC: CSV})
    q = 'SELECT * FROM gaiadr3.gaia_source WHERE source_id IN (111)'
    assert list(lc.gaia_query_cached(q).source_id) == [111]
    fake_http(monkeypatch, {HEIDELBERG: lc.FetchError('network off'), ESA: lc.FetchError('network off'),
                            ESA_ASYNC: lc.FetchError('network off')})
    assert list(lc.gaia_query_cached(q).source_id) == [111]
    with pytest.raises(lc.FetchError):                                  # a question never asked is not invented
        lc.gaia_query_cached(q + ' AND ra > 0')


def _tmp_store():
    stores = {}

    class Store(dict):
        def get(self, key):
            return (key, dict.__getitem__(self, key)) if key in self else None

        def put_many(self, rows, flush=True):
            self.update(rows)
    return lambda kind: stores.setdefault(kind, Store())
