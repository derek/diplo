"""lc.gaia_dr4_for_tic: finding a star's Gaia DR4 source (docs/gaia_dr4_release_day.md), offline.

The trap: DR4 may give a star's DR3 number to a different source (ESA: "must not simply extract the
record from DR4 having the same source identifier"). Each test fakes the archive answers and makes
the look-up fail once on purpose where it matters."""
import importlib.util, os

import pandas as pd
import pytest

import lccache as _installed                  # DIPLO runs its tests against the installed package
PATH = _installed.__file__
spec = importlib.util.spec_from_file_location('lccache_dr4_test', PATH)
lc = importlib.util.module_from_spec(spec); spec.loader.exec_module(lc)

DR3 = 111
DR3_ROW = dict(source_id=DR3, ra=280.0, dec=10.0, pmra=0.0, pmdec=0.0, phot_g_mean_mag=14.0)
TIC = dict(ra=280.0, dec=10.0, pmRA=0.0, pmDEC=0.0, TWOMASS='18400000+1000000', Tmag=13.6)
EMPTY_NB = pd.DataFrame(columns=['source_id', 'dr3_source_id', 'angular_distance', 'magnitude_difference',
                                 'proper_motion_propagation', 'probable_match'])


def nb(*rows):
    return pd.DataFrame([dict(source_id=s, dr3_source_id=DR3, angular_distance=d, magnitude_difference=m,
                              proper_motion_propagation=True, probable_match=p) for s, d, m, p in rows])


def fake(monkeypatch, neighbourhood=EMPTY_NB, cone=None, allsrc=None, tmass=None, by_id=None, fail=None):
    """Install fake archive answers. by_id: what gaiadr4.gaia_source WHERE source_id = DR3 would return
    (the trap). fail: a substring of the query that raises FetchError (an outage)."""
    seen = []

    def tap(url, adql, timeout=300):
        seen.append(adql)
        if fail and fail in adql:
            raise lc.FetchError('outage')
        if 'dr3_neighbourhood' in adql:
            return neighbourhood
        if 'tmass_psc_xsc_best_neighbour' in adql:
            return tmass if tmass is not None else pd.DataFrame(columns=['source_id'])
        if 'all_source_astrometry' in adql:
            return allsrc if allsrc is not None else pd.DataFrame(columns=['source_id', 'ra', 'dec', 'sep_arcsec'])
        if 'gaia_source' in adql and 'CONTAINS' in adql:
            return cone if cone is not None else pd.DataFrame(columns=['source_id', 'ra', 'dec', 'phot_g_mean_mag', 'sep_arcsec'])
        if 'gaia_source' in adql and 'source_id' in adql:
            return by_id if by_id is not None else pd.DataFrame(columns=['source_id'])
        raise AssertionError('unexpected query ' + adql)

    monkeypatch.setattr(lc, '_tap_csv', tap)
    monkeypatch.setattr(lc, 'tic_info', lambda t: dict(TIC))
    monkeypatch.setattr(lc, 'gaia_for_tic', lambda t: dict(DR3_ROW))
    monkeypatch.setattr(lc, '_json_cached_many', lambda ids, folder, f, **k: f([str(i) for i in ids]))
    return seen


def test_renumbered_star_is_found_and_dr3_number_never_reused(monkeypatch):
    # DR4 gave number 111 to another source; the real counterpart is 222 (probable_match).
    seen = fake(monkeypatch, neighbourhood=nb((222, 12.0, 0.05, True)), tmass=pd.DataFrame(dict(source_id=[222])),
                by_id=pd.DataFrame(dict(source_id=[DR3], phot_g_mean_mag=[19.5])))
    r = lc.gaia_dr4_for_tic(1)
    assert r['_dr4_source_id'] == '222' and r['_dr4_match'] == 'dr3_neighbourhood'
    assert r['_dr4_tmass_check'] == 'agrees' and r['_dr3_source_id'] == str(DR3)
    assert not any('WHERE source_id' in q for q in seen)        # never looks the DR3 number up in DR4


def test_go_red_naive_same_number_lookup_gets_the_wrong_star(monkeypatch):
    # The shortcut this function exists to avoid: reusing the DR3 number returns the other source.
    fake(monkeypatch, neighbourhood=nb((222, 12.0, 0.05, True)), by_id=pd.DataFrame(dict(source_id=[DR3])))
    naive = str(int(lc._tap_csv(None, 'SELECT * FROM gaiadr4.gaia_source WHERE source_id = %d' % DR3).source_id[0]))
    assert naive != lc.gaia_dr4_for_tic(1)['_dr4_source_id']


def test_split_source_is_ambiguous(monkeypatch):
    fake(monkeypatch, neighbourhood=nb((222, 30.0, 0.30, True), (333, 10.0, 0.20, True)))
    r = lc.gaia_dr4_for_tic(1)
    assert r['_dr4_match'] == 'ambiguous' and r['_dr4_n_candidates'] == 2
    assert r['_dr4_source_id'] == '333'                          # nearest offered, but flagged


def test_improbable_row_is_not_accepted(monkeypatch):
    # Only a row with probable_match false (G off by 0.5 mag): go to the position step instead.
    fake(monkeypatch, neighbourhood=nb((222, 12.0, 0.5, False)),
         cone=pd.DataFrame(dict(source_id=[444], ra=[280.0], dec=[10.0], phot_g_mean_mag=[14.05], sep_arcsec=[0.02])))
    r = lc.gaia_dr4_for_tic(1)
    assert r['_dr4_source_id'] == '444' and r['_dr4_match'] == 'position'


def test_star_only_in_all_source_astrometry(monkeypatch):
    fake(monkeypatch, allsrc=pd.DataFrame(dict(source_id=[555], ra=[280.0], dec=[10.0], sep_arcsec=[0.05])))
    r = lc.gaia_dr4_for_tic(1)
    assert r['_dr4_source_id'] == '555' and r['_dr4_table'] == 'all_source_astrometry'


def test_two_mass_disagreement_flags_ambiguous(monkeypatch):
    fake(monkeypatch, neighbourhood=nb((222, 12.0, 0.05, True)), tmass=pd.DataFrame(dict(source_id=[999])))
    r = lc.gaia_dr4_for_tic(1)
    assert r['_dr4_match'] == 'ambiguous' and r['_dr4_tmass_check'] == 'disagrees'


def test_nothing_found_raises_or_flags(monkeypatch):
    fake(monkeypatch)
    with pytest.raises(KeyError):
        lc.gaia_dr4_for_tic(1)
    r = lc.gaia_dr4_for_tic(1, missing='flag')
    assert r['_dr4_match'] == 'none' and r['_dr4_source_id'] is None


def test_outage_raises_never_no_match(monkeypatch):
    fake(monkeypatch, fail='dr3_neighbourhood')
    with pytest.raises(lc.FetchError):
        lc.gaia_dr4_for_tic(1, missing='flag')


def test_two_mass_outage_is_unmeasured_not_agrees(monkeypatch):
    fake(monkeypatch, neighbourhood=nb((222, 12.0, 0.05, True)), fail='tmass_psc')
    r = lc.gaia_dr4_for_tic(1)
    assert r['_dr4_match'] == 'dr3_neighbourhood' and r['_dr4_tmass_check'] == 'unmeasured'


def test_html_answer_is_an_outage(monkeypatch):
    # The ESA archive answered every address with an HTML page in Nov 2026: that must be an outage.
    monkeypatch.setattr(lc, '_http', lambda url, **k: b'<!doctype html><html>placeholder</html>')
    monkeypatch.setattr(lc, '_tap_async', lambda url, adql, timeout: b'<!doctype html><html>placeholder</html>')
    with pytest.raises(lc.FetchError):
        lc._tap_csv(lc.GAIA_TAP, 'SELECT * FROM gaiadr4.dr3_neighbourhood WHERE dr3_source_id = 1')


def test_none_results_are_not_cached_forever():
    # A 'none' (e.g. a mirror still loading DR4) must be looked up again next time; matches are kept.
    src = open(PATH).read()
    assert 'valid=lambda r: r.get("_dr4_match") not in (None, "none")' in src
