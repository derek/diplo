"""TRICERATOPS leaves out the neighbours our pixel test excluded (deep_tests_v7, Derek approved 28 Nov 2026). Offline.

Before this, the tool counted every nearby star as a possible source even when our pixel test had already shown the
dip is not on it (TIC 445886244: 40 of its 58 FPP points sit on TIC 445886248, which the pixels exclude at
delta-chi2 133). Each rule that keeps a star in is made to fire once on purpose here.
"""
import os
import sys
import types

import numpy as np
import pandas as pd
import pytest
import yaml

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'tools'))
from transit import pipeline, vetters                                   # noqa: E402
from transit.outcome import FAIL, INFO, PASS, UNMEASURED, Check         # noqa: E402

RA0, DE0 = 100.0, -30.0
# a neighbour 12" north whose Gaia DR3 (2016) position has moved 0.8" north since 2000 (pmdec 50 mas/yr)
NB = dict(source_id=111, G=17.8, sep=12.2, ra=RA0, dec=DE0 + (12.0 + 0.8) / 3600, pmra=0.0, pmdec=50.0, dchi2_vs_target=133.0, excluded=True)


def _stars(**over):
    rows = [dict(ID='1000', ra=RA0, dec=DE0, GAIAmag=14.6, tdepth=0.01),
            dict(ID='1001', ra=RA0, dec=DE0 + 12.0 / 3600, GAIAmag=17.85, tdepth=0.2),     # = NB at epoch 2000
            dict(ID='1002', ra=RA0 + 150 / 3600 / np.cos(np.radians(DE0)), dec=DE0, GAIAmag=15.0, tdepth=0.05)]  # 150": never pixel-tested
    for k, v in over.items():
        rows[1][k] = v
    return pd.DataFrame(rows)


def _pix(**over):
    return dict(inside_limit=[dict(NB, **over)])


def test_excluded_neighbour_is_dropped():
    drop, rec = vetters.pixel_drops(_stars(), _pix(), PASS, min_dchi2=25)
    assert drop == ['1001'] and rec['applied']
    d, = rec['dropped']
    assert d['gaia'] == 111 and d['match_arcsec'] < 0.2           # proper motion taken back to 2000: same star
    assert not rec['kept']                                         # the 150" star was never ours to judge


def test_without_proper_motion_correction_a_fast_star_would_not_match():
    drop, _ = vetters.pixel_drops(_stars(), _pix(pmdec=50.0, dec=DE0 + (12.0 + 3.5) / 3600), PASS, min_dchi2=25)
    assert drop == []                                              # 3.5" moved, only 0.8" explained: no match, stays in


@pytest.mark.parametrize('host', [UNMEASURED, FAIL, INFO, None])
def test_go_red_pixel_test_not_passed_drops_nothing(host):
    drop, rec = vetters.pixel_drops(_stars(), _pix(), host, min_dchi2=25)
    assert drop == [] and not rec['applied'] and 'not pass' in rec['reason']


def test_go_red_borderline_pixel_fit_stays_in():
    drop, rec = vetters.pixel_drops(_stars(), _pix(dchi2_vs_target=20.0), PASS, min_dchi2=25)
    assert drop == [] and rec['kept'][0]['why'].startswith('pixel fit only')


def test_go_red_brightness_mismatch_stays_in():
    drop, rec = vetters.pixel_drops(_stars(GAIAmag=16.9), _pix(), PASS, min_dchi2=25)
    assert drop == [] and rec['kept'][0]['why'] == 'brightness does not match'
    drop, _ = vetters.pixel_drops(_stars(GAIAmag=float('nan')), _pix(), PASS, min_dchi2=25)
    assert drop == []                                              # no TIC magnitude: can't be sure it is the same star


def test_go_red_no_positions_or_no_record():
    for pix in (None, {}, _pix(ra=None)):
        drop, rec = vetters.pixel_drops(_stars(), pix, PASS, min_dchi2=25)
        assert drop == [] and not rec['applied']


def test_star_the_tool_ignores_is_not_touched():
    drop, rec = vetters.pixel_drops(_stars(tdepth=0.0), _pix(), PASS, min_dchi2=25)
    assert drop == [] and rec['reason'] == 'no excluded neighbour matched a star the tool considers'


def test_two_gaia_stars_on_one_tic_star_only_the_nearest_counts():
    near_ok = dict(NB, source_id=222, dchi2_vs_target=3.0, ra=RA0, dec=DE0 + (12.0 + 0.8 + 0.3) / 3600)
    drop, rec = vetters.pixel_drops(_stars(), dict(inside_limit=[near_ok, dict(NB, dec=NB['dec'] + 1.2 / 3600)]),
                                    PASS, min_dchi2=25)
    assert drop == [] and rec['kept'][0]['gaia'] == 222            # the closer one was not excluded: stays in


# ---- inside the tool call: depth set to 0 after calc_depths, judged runs without the star, raw runs with it ----

class _FakeTarget:
    seen = []

    def __init__(self, ID, sectors, search_radius):
        self.stars = _stars().drop(columns=['tdepth'])
        self.pix_coords = [np.array([[5.0, 5.0], [5.0, 5.6], [12.0, 5.0]])]

    def calc_depths(self, tdepth, all_ap_pixels):
        self.stars['tdepth'] = [0.01, 0.2, 0.05]

    def calc_probs(self, **kw):
        on = self.stars['tdepth'].values[1] > 0
        _FakeTarget.seen.append(bool(on))
        self.FPP, self.NFPP = (0.58, 0.41) if on else (0.12, 0.0)
        self.probs = pd.DataFrame(dict(ID=['1000'], scenario=['TP'], prob=[1.0]))


def _fake_tool(monkeypatch):
    _FakeTarget.seen = []
    pkg = types.ModuleType('triceratops'); mod = types.ModuleType('triceratops.triceratops')
    mod.target = _FakeTarget; pkg.triceratops = mod
    monkeypatch.setitem(sys.modules, 'triceratops', pkg)
    monkeypatch.setitem(sys.modules, 'triceratops.triceratops', mod)
    monkeypatch.setattr(vetters, '_patch_triceratops', lambda: None)


def _call(px):
    ph = np.linspace(-0.1, 0.1, 50)
    return vetters.triceratops(1000, [40], ph, np.ones_like(ph), 1e-3, 3.0, 0.01, n_runs=3, nfpp_below=0.001,
                               pixel_exclusion=px)


def test_tool_call_judges_the_score_without_the_excluded_star(monkeypatch):
    _fake_tool(monkeypatch)
    c = _call(dict(min_dchi2=25, match_arcsec=2.0, max_dmag=0.5, raw_runs=2, host=PASS, pixels=_pix()))
    assert _FakeTarget.seen == [True, True, False, False, False]  # 2 raw runs first, then 3 judged ones
    assert c.value == pytest.approx(0.12) and c.extra['NFPP'] == 0.0
    pe = c.extra['pixel_exclusion']
    assert pe['raw_FPP'] == pytest.approx(0.58) and pe['dropped'][0]['tic'] == '1001'
    assert 'left out' in c.reason and 'with every neighbour in: FPP 0.58' in c.reason
    assert c.outcome == INFO                                       # 0.12 still does not validate


def test_go_red_tool_call_with_failed_pixel_test_keeps_everyone(monkeypatch):
    _fake_tool(monkeypatch)
    c = _call(dict(min_dchi2=25, raw_runs=2, host=UNMEASURED, pixels=_pix()))
    assert _FakeTarget.seen == [True, True, True]                  # no raw runs needed: nothing was left out
    assert c.value == pytest.approx(0.58) and 'no neighbour left out' in c.reason


def test_tool_call_without_the_setting_is_unchanged(monkeypatch):
    _fake_tool(monkeypatch)
    c = _call(None)
    assert _FakeTarget.seen == [True] * 3 and 'pixel_exclusion' not in c.extra and c.value == pytest.approx(0.58)


# ---- wiring and the frozen file ----

from transit.paths import CAL_DIR as CAL                              # noqa: E402  (the installed package's frozen files)


def _deep_stub(monkeypatch, host_outcome):
    from transit import aperture, fit, known, pixels, star
    t = np.linspace(2000, 2027, 2000)
    L = dict(t=t, f=np.ones_like(t), s=np.where(t < 2013.5, 40, 41))
    monkeypatch.setattr(pipeline.periodic, 'prep', lambda L, star=None: (L['t'], L['f'], 1e-3, None))
    monkeypatch.setattr(star, 'measure', lambda st, **kw: {'rho': 1.0, 'rho_e': 0.1})
    monkeypatch.setattr(star, 'density_check', lambda fr, sm, cal: Check('stellar.density_match', PASS, 1.0))
    monkeypatch.setattr(fit, 'fit_periodic', lambda *a, **k: {'k': 0.05, 'P': 3.0002, 't0': 2000.31, 'rho': 1.1, 'rho_e': 0.1})
    monkeypatch.setattr(fit, 'shape_test', lambda fr: {})
    monkeypatch.setattr(fit, 'shape_check', lambda sh, cal: Check('shape.radius_ratio', PASS, 20))
    det = dict(_pix(), dmag_max=4.6)
    monkeypatch.setattr(pixels, 'run', lambda *a, **k: (Check('pixel.host', host_outcome, 0), Check('pixel.centroid', INFO, 0), det))
    monkeypatch.setattr(aperture, 'run', lambda *a, **k: (Check('pixel.aperture_growth', INFO, 0),
                                                           Check('pixel.aperture_neighbour', INFO, 0), None))
    monkeypatch.setattr(vetters, 'leo', lambda *a, **k: Check('vet.leo', PASS, None))
    monkeypatch.setattr(known, 'ffi_check', lambda *a, **k: Check('known.ffi_tce', INFO, None))
    calls = []
    monkeypatch.setattr(vetters, 'triceratops', lambda *a, **k: calls.append(k) or Check('fpp.triceratops', INFO, 0.2))
    return L, calls, det


def test_pipeline_hands_the_pixel_result_to_the_tool(monkeypatch):
    v7 = yaml.safe_load(open(os.path.join(CAL, 'deep_tests_v7.yaml')))
    L, calls, det = _deep_stub(monkeypatch, PASS)
    pipeline.deep_periodic(1, dict(P=3.0, t0=2000.3, dur_h=2.4, depth=0.002), v7, L=L, st={})
    (k,) = calls
    px = k['pixel_exclusion']
    assert px['host'] == PASS and px['pixels'] is det and px['min_dchi2'] == v7['triceratops']['drop_pixel_excluded']['min_dchi2']


def test_pipeline_with_v5_does_not_pass_it(monkeypatch):
    v5 = yaml.safe_load(open(os.path.join(CAL, 'deep_tests_v5.yaml')))
    L, calls, _ = _deep_stub(monkeypatch, PASS)
    pipeline.deep_periodic(1, dict(P=3.0, t0=2000.3, dur_h=2.4, depth=0.002), v5, L=L, st={})
    (k,) = calls
    assert 'pixel_exclusion' not in k


def test_v7_only_adds_the_exclusion_and_loosens_no_cutoff():
    v6p = os.path.join(CAL, 'deep_tests_v6.yaml')
    prev = yaml.safe_load(open(v6p if os.path.exists(v6p) else os.path.join(CAL, 'deep_tests_v5.yaml')))
    v7 = yaml.safe_load(open(os.path.join(CAL, 'deep_tests_v7.yaml')))
    changed = {k for k in set(prev) | set(v7) if prev.get(k) != v7.get(k)}
    assert changed <= {'version', 'motivated_by', 'changes_from_v3', 'changes_from_v4', 'changes_from_v5', 'changes_from_v6', 'triceratops'}
    pt, nt = dict(prev['triceratops']), dict(v7['triceratops'])
    dp = nt.pop('drop_pixel_excluded')
    assert pt == nt                                                # validate_below, nfpp_below, n_runs unchanged
    assert dp['min_dchi2'] >= prev['pixels']['min_dchi2_others']   # never drops a star the pixel test only just excludes
    assert dp['raw_runs'] >= 1                                     # the score with every neighbour in is still shown
    assert v7['kill_tests'] == prev['kill_tests'] and v7['rule_out_tests'] == prev['rule_out_tests']
    assert 'TIC 445886244' in v7['motivated_by']
