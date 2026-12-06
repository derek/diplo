"""TRICERATOPS placeholder answers are not measured (deep_tests_v10, DIPLO 0.7; docs/TRICERATOPS_GUARD.md). Offline.

When the TESS catalogue has no mass for the star, TRICERATOPS prints "Insufficient information to validate", skips
every scenario and still returns an FPP: every scenario equally likely, the same number in every run. DIPLO 0.6 and
earlier reported that as a score (Mimic TOI-2265.01: FPP 0.857 / NFPP 0.286, 21 scenarios at 1 in 21; Sidecar
TOI-2670.01: FPP 0.80 / NFPP 0, 15 at 1 in 15). Each rule is made to fire once on purpose here, and the old cutoff
file is shown to give the old answer.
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
from transit.outcome import INFO, PASS, UNMEASURED, Check               # noqa: E402
from transit.paths import CAL_DIR as CAL                                # noqa: E402

V9 = yaml.safe_load(open(os.path.join(CAL, 'deep_tests_v9.yaml')))
V10 = yaml.safe_load(open(os.path.join(CAL, 'deep_tests_v10.yaml')))
GUARD = V10['triceratops']['degenerate']

MIMIC = (0.8571428571428572, 0.2857142857142857)       # cases/TTC-0038/data/forced_2min.json in Transit Trials
SIDECAR = (0.8000000000000002, 0.0)                    # searches/TTS-0136/data/deep.json in Transit Trials


def _result(runs, probs, guard=GUARD, log=''):
    return vetters._triceratops_result(runs, log, 0.015, 0.001, 'FPP < 0.015 and NFPP < 0.001 validate', {}, [],
                                       guard=guard, probs=probs)


# ---- the answer: placeholder signatures ----

@pytest.mark.parametrize('answer,n', [(MIMIC, 21), (SIDECAR, 15)])
def test_go_red_the_stored_placeholders_are_not_measured(answer, n):
    runs = [answer] * 20
    probs = [np.full(n, 1.0 / n)] * 20
    c = _result(runs, probs)
    assert c.outcome == UNMEASURED and c.value is None
    assert f'1 in {n}' in c.reason and 'not a score' in c.reason
    old = _result(runs, probs, guard=None)                         # v9 and earlier: reported as a real score
    assert old.outcome == INFO and old.value == pytest.approx(answer[0])


def test_go_red_the_tools_own_message_is_enough():
    runs = [(0.31, 0.02), (0.29, 0.03)]
    probs = [np.array([0.6, 0.3, 0.1]), np.array([0.5, 0.35, 0.15])]
    c = _result(runs, probs, log='Insufficient information to validate 12345. Please ensure a stellar mass ...')
    assert c.outcome == UNMEASURED and 'own numbers were missing' in c.reason


def test_go_red_identical_runs_without_a_certain_scenario():
    runs = [(0.2, 0.01)] * 5
    p = np.array([0.8, 0.15, 0.04, 0.01])
    c = _result(runs, [p.copy() for _ in runs], guard=dict(GUARD, uniform_scenarios=False))
    assert c.outcome == UNMEASURED and 'exactly the same answer' in c.reason


def test_identical_runs_with_one_certain_scenario_keep_their_score():
    # every false-positive scenario rounded to exactly 0: sampling cannot show, so identical runs prove nothing
    runs = [(0.0, 0.0)] * 5
    p = np.array([1.0, 0.0, 0.0, 0.0])
    c = _result(runs, [p.copy() for _ in runs])
    assert c.outcome == PASS and c.value == 0.0


def test_real_varying_runs_are_unchanged():
    runs = [(0.0021, 0.0002), (0.0019, 0.0003), (0.0023, 0.0001)]
    probs = [np.array([0.9979, 0.0011, 0.0010]), np.array([0.9981, 0.0010, 0.0009]), np.array([0.9977, 0.0012, 0.0011])]
    new, old = _result(runs, probs), _result(runs, probs, guard=None)
    assert new.outcome == old.outcome == PASS
    assert (new.value, new.reason, new.extra['NFPP']) == (old.value, old.reason, old.extra['NFPP'])


def test_one_run_alone_is_never_called_identical():
    c = _result([(0.2, 0.01)], [np.array([0.8, 0.15, 0.05])])
    assert c.outcome == INFO and c.value == pytest.approx(0.2)


def test_identical_runs_without_kept_probabilities_still_count():
    c = _result([(0.2, 0.01)] * 3, [])
    assert c.outcome == UNMEASURED and 'exactly the same answer' in c.reason


# ---- the inputs: no runs at all when the star's own numbers are missing ----

class _FakeTool:
    """Behaves like TRICERATOPS 1.1: with a missing target mass it prints its message and returns the placeholder."""
    calls = 0
    mass = float('nan')

    def __init__(self, ID, sectors, search_radius):
        self.stars = pd.DataFrame([dict(ID='1000', mass=_FakeTool.mass, rad=0.9, Teff=5200.0, plx=8.1),
                                   dict(ID='1001', mass=0.5, rad=0.5, Teff=3600.0, plx=2.0)])
        self.pix_coords = [np.array([[5.0, 5.0], [7.0, 5.0]])]

    def calc_depths(self, tdepth, all_ap_pixels):
        self.stars['tdepth'] = [tdepth, 0.3]

    def calc_probs(self, **kw):
        _FakeTool.calls += 1
        n = 3 * 2 + 12
        if np.isnan(self.stars['mass'].values[0]):
            print('Insufficient information to validate 1000. Please ensure a stellar mass (in M_Sun), radius ...')
            p = np.full(n, 1.0 / n)
        else:
            rng = np.random.default_rng(_FakeTool.calls)
            p = rng.dirichlet(np.ones(n))
        self.probs = pd.DataFrame(dict(ID=['1000'] * n, scenario=['TP'] * n, prob=p))
        self.FPP, self.NFPP = float(1 - p[0]), float(p[-6:].sum())


def _install(monkeypatch, mass):
    _FakeTool.calls, _FakeTool.mass = 0, mass
    pkg = types.ModuleType('triceratops'); mod = types.ModuleType('triceratops.triceratops')
    mod.target = _FakeTool; pkg.triceratops = mod
    monkeypatch.setitem(sys.modules, 'triceratops', pkg)
    monkeypatch.setitem(sys.modules, 'triceratops.triceratops', mod)
    monkeypatch.setattr(vetters, '_patch_triceratops', lambda: None)


def _call(guard):
    ph = np.linspace(-0.1, 0.1, 50)
    return vetters.triceratops(1000, [40], ph, np.ones_like(ph), 1e-3, 3.0, 0.002, n_runs=4, nfpp_below=0.001,
                               guard=guard)


def test_go_red_missing_mass_stops_before_the_runs(monkeypatch):
    _install(monkeypatch, float('nan'))
    c = _call(GUARD)
    assert c.outcome == UNMEASURED and 'stellar mass' in c.reason and _FakeTool.calls == 0
    assert c.extra['missing_star_inputs'] == ['stellar mass']


def test_go_red_old_cutoff_file_reports_the_placeholder_as_a_score(monkeypatch):
    _install(monkeypatch, float('nan'))
    c = _call(None)                                                # deep_tests_v9: no guard
    assert c.outcome == INFO and _FakeTool.calls == 4 and c.value == pytest.approx(1 - 1 / 18)


def test_go_red_message_alone_without_the_input_check(monkeypatch):
    _install(monkeypatch, float('nan'))
    c = _call(dict(GUARD, require_star=[]))                        # the runs happen; the tool's message still stops it
    assert c.outcome == UNMEASURED and _FakeTool.calls == 4 and 'own numbers were missing' in c.reason


def test_complete_star_gets_its_score(monkeypatch):
    _install(monkeypatch, 0.92)
    new = _call(GUARD)
    _install(monkeypatch, 0.92)
    old = _call(None)
    assert new.outcome == old.outcome != UNMEASURED and new.value == pytest.approx(old.value)


@pytest.mark.parametrize('col,value,word', [('mass', 0.0, 'stellar mass'), ('rad', -1.0, 'stellar radius'),
                                            ('Teff', np.nan, 'temperature'), ('plx', np.inf, 'parallax')])
def test_each_missing_star_number_is_named(col, value, word):
    stars = pd.DataFrame([dict(mass=0.9, rad=0.9, Teff=5200.0, plx=8.1)])
    stars[col] = [value]
    assert vetters.missing_star_inputs(stars, GUARD['require_star']) == [word]
    assert vetters.missing_star_inputs(stars.drop(columns=[col]), GUARD['require_star']) == [word]


# ---- wiring and the frozen file ----

def _deep_stub(monkeypatch):
    from transit import aperture, fit, known, pixels, star
    t = np.linspace(2000, 2027, 2000)
    L = dict(t=t, f=np.ones_like(t), s=np.where(t < 2013.5, 40, 41))
    monkeypatch.setattr(pipeline.periodic, 'prep', lambda L, star=None: (L['t'], L['f'], 1e-3, None))
    monkeypatch.setattr(star, 'measure', lambda st, **kw: {'rho': 1.0, 'rho_e': 0.1})
    monkeypatch.setattr(star, 'density_check', lambda fr, sm, cal: Check('stellar.density_match', PASS, 1.0))
    monkeypatch.setattr(fit, 'fit_periodic', lambda *a, **k: {'k': 0.05, 'P': 3.0002, 't0': 2000.31, 'rho': 1.1, 'rho_e': 0.1})
    monkeypatch.setattr(fit, 'shape_test', lambda fr: {})
    monkeypatch.setattr(fit, 'shape_check', lambda sh, cal: Check('shape.radius_ratio', PASS, 20))
    monkeypatch.setattr(pixels, 'run', lambda *a, **k: (Check('pixel.host', PASS, 0), Check('pixel.centroid', INFO, 0),
                                                         dict(inside_limit=[], dmag_max=4.6)))
    monkeypatch.setattr(aperture, 'run', lambda *a, **k: (Check('pixel.aperture_growth', INFO, 0),
                                                           Check('pixel.aperture_neighbour', INFO, 0), None))
    monkeypatch.setattr(vetters, 'leo', lambda *a, **k: Check('vet.leo', PASS, None))
    monkeypatch.setattr(known, 'ffi_check', lambda *a, **k: Check('known.ffi_tce', INFO, None))
    calls = []
    monkeypatch.setattr(vetters, 'triceratops', lambda *a, **k: calls.append(k) or Check('fpp.triceratops', INFO, 0.2))
    return L, calls


@pytest.mark.parametrize('cal,expect', [(V10, GUARD), (V9, None)])
def test_pipeline_hands_the_guard_only_under_v10(monkeypatch, cal, expect):
    L, calls = _deep_stub(monkeypatch)
    pipeline.deep_periodic(1, dict(P=3.0, t0=2000.3, dur_h=2.4, depth=0.002), cal, L=L, st={})
    (k,) = calls
    assert k['guard'] == expect


def test_v10_only_adds_the_guard_and_loosens_nothing():
    changed = {k for k in set(V9) | set(V10) if V9.get(k) != V10.get(k)}
    assert changed <= {'version', 'status', 'motivated_by', 'changes_from_v8', 'changes_from_v9', 'triceratops'}
    t9, t10 = dict(V9['triceratops']), dict(V10['triceratops'])
    g = t10.pop('degenerate')
    assert t9 == t10                                               # validate_below, nfpp_below, n_runs, pixel rule unchanged
    assert set(g['require_star']) == {'mass', 'rad', 'Teff', 'plx'}   # what the tool itself needs for the target
    assert g['uniform_scenarios'] is True and g['identical_runs'] is True and g['rel_tol'] <= 1e-9
    assert 'TOI-2265.01' in V10['motivated_by'] and 'TOI-2670.01' in V10['motivated_by']
