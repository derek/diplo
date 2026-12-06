"""TRICERATOPS's TESS image search falls back to MAST's TESScut service (6 Dec 2026, TOI-270 sector 30)."""
import types

from transit import vetters


class _FakeLk:
    other = 'kept'

    def __init__(self, fail):
        self.fail = fail

    def search_tesscut(self, target=None, sector=None, **kw):
        if self.fail == 'raise':
            raise ConnectionError('search service down')
        return [] if self.fail == 'empty' else ['found']


def test_search_answer_is_used_when_it_works():
    lk = vetters._LightkurveTesscutFallback(_FakeLk(None))
    assert lk.search_tesscut(target='x', sector=5) == ['found'] and lk.other == 'kept'


def test_failed_or_empty_search_falls_back_to_tesscut(monkeypatch, capsys):
    import astroquery.mast as m
    calls = []
    monkeypatch.setattr(m.Tesscut, 'get_cutouts', lambda **kw: calls.append(kw) or ['hdulist'])
    for fail in ('raise', 'empty'):
        r = vetters._LightkurveTesscutFallback(_FakeLk(fail)).search_tesscut(target='coord', sector=30)
        got = r.download_all(cutout_size=(15, 15))
        assert got[0].hdu == 'hdulist'
    assert calls[-1] == dict(coordinates='coord', size=[15, 15], sector=30)
    assert 'cutout taken from MAST TESScut directly' in capsys.readouterr().out


def test_no_cutout_anywhere_is_an_error_not_a_pass(monkeypatch):
    import astroquery.mast as m
    monkeypatch.setattr(m.Tesscut, 'get_cutouts', lambda **kw: [])
    r = vetters._LightkurveTesscutFallback(_FakeLk('raise')).search_tesscut(target='coord', sector=30)
    try:
        r.download_all(cutout_size=(15, 15))
    except RuntimeError as e:
        assert 'sector 30' in str(e)
    else:
        raise AssertionError('an empty TESScut answer must raise, so the tool drops the sector (then not measured)')


def test_fallback_message_is_not_read_as_an_outage_or_a_degraded_setup():
    from transit.outcome import outage_in
    msg = 'TESS image search for sector 30 did not answer (ConnectionError); cutout taken from MAST TESScut directly'
    assert outage_in(msg, extra=vetters._SETUP_FAIL) is None


def test_a_sector_without_an_image_is_not_measured(monkeypatch):
    import sys
    import numpy as np

    class Short:
        def __init__(self, ID, sectors, search_radius):
            self.pix_coords = [np.zeros((1, 2))]          # 1 image for 2 sectors: the tool dropped one

    mod = types.ModuleType('triceratops.triceratops'); mod.target = Short
    monkeypatch.setitem(sys.modules, 'triceratops', types.ModuleType('triceratops'))
    monkeypatch.setitem(sys.modules, 'triceratops.triceratops', mod)
    monkeypatch.setattr(vetters, '_patch_triceratops', lambda: None)
    monkeypatch.setenv('DIPLO_TRICERATOPS_SETUP_CACHE', '0')
    c = vetters.triceratops(1, [5, 30], np.linspace(-0.1, 0.1, 20), np.ones(20), 0.001, 3.0, 0.01)
    assert c.outcome == 'unmeasured' and '1 of the 2 sectors' in c.reason
