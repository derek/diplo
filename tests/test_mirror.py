"""periodic_gates_v9: the mirror test G1_mirror (docs/MIRROR.md). A smooth wave is about as strong the other way up and
fails; a row of dips is not and passes; a missing other-way-up light curve is not measured; the quick window strength
equals the full spectrum's; real and upside-down rows get the same rule; older cutoff files never run it."""
import math

import numpy as np
import pytest

import gates
from transit import periodic, pipeline, vet

STAR = dict(rad=1.0, mass=1.0)


def _lc(wave=0.0, wave_p=0.69, dip=0.0, dip_p=3.4, seed=3):
    """Two sectors a year apart (two seasons, so both search scores exist), 2-minute cadence."""
    rng = np.random.default_rng(seed)
    t = np.concatenate([np.arange(a, a + 26, 2 / 1440) for a in (0, 28, 365, 393)])
    f = 1 + 4e-4 * rng.standard_normal(len(t))
    if wave:
        f += wave * np.sin(2 * np.pi * t / wave_p)
    if dip:
        ph = ((t - 1.3) / dip_p + 0.5) % 1 - 0.5
        f[np.abs(ph * dip_p) < 0.06] -= dip
    return dict(t=t, f=f, q=np.zeros(len(t), int), s=(t // 27).astype(int) + 1)


def _full_sde_at(prepped, P0, mode, steps=3):
    t, f, sd, _ = prepped
    D0 = periodic.ref_duration(STAR)
    spec = [s for s in periodic._spectra(t, f, sd, D0, 0.5, periodic.max_period(t)) if s[0] == mode][0]
    P, pw = spec[1], spec[2]
    z = periodic.sde(pw)
    j = int(np.argmin(np.abs(P - P0)))
    return float(z[max(j - steps, 0):j + steps + 1].max())


def _gate(V):
    cal = gates.load('periodic_gates', 9)
    res = gates.evaluate(V, STAR, [], [], cal)
    return next(o for o in res.outcomes if o[0] == 'G1_mirror')


@pytest.mark.parametrize('mode', ['semi', 'coherent'])
def test_window_strength_equals_full_spectrum(mode):
    """The quick window must give the strength the full other-way-up search had at that period."""
    L = _lc(wave=3e-4)
    inv = periodic.prep(L, invert=True, star=STAR)
    t, f, sd, _ = inv
    for P0 in (0.69, 2.1, 7.7):
        quick = periodic.mirror_strength(t, f, sd, periodic.ref_duration(STAR), P0, mode)
        assert quick == pytest.approx(_full_sde_at(inv, P0, mode), rel=0.02, abs=0.05)


@pytest.mark.parametrize('invert', [False, True])
def test_wave_fails_both_ways_up(invert):
    """Go-red: a smooth 0.69-day wave is a wave whichever way up it is judged."""
    # spot-pattern removal is off here, because it takes out a single clean wave; real pulsators have several
    # waves at once, which it can't follow (docs/PULSATION.md), and those reach the search
    L = _lc(wave=3e-4)
    own = periodic.prep(L, invert=invert, star=STAR, derotate=False)
    res = periodic.search(L, STAR, invert=invert, npeaks=3, max_iter=1, prepped=own)
    pk = max(res['peaks'], key=lambda p: p['sde'])
    n = pk['P'] / 0.69                                     # the wave, or a whole multiple of it (3 troughs per fold)
    assert abs(n - round(n)) < 0.01 * n and round(n) >= 1, pk
    V = vet.measure(L, STAR, pk, prepped=own, invert=invert,
                    mirror=periodic.prep(L, invert=not invert, star=STAR, derotate=False))
    g = _gate(V)
    assert V['mirror_sde'] >= 0.5 * pk['sde'] and g[1] == 'fail', (pk['sde'], V['mirror_sde'])


def test_dips_pass():
    L = _lc(dip=1.5e-3)
    res = periodic.search(L, STAR, npeaks=3, max_iter=1)
    pk = max(res['peaks'], key=lambda p: p['sde'])
    assert abs(pk['P'] / 3.4 - 1) < 0.01
    V = vet.measure(L, STAR, pk, mirror=periodic.prep(L, invert=True, star=STAR))
    assert _gate(V)[1] == 'pass', (pk['sde'], V['mirror_sde'])
    assert V['mirror_sde'] < 7


def test_notch_cleaning_bumps_beside_own_dips_do_not_count():
    """Refinement (TOI-451 c, deep scorecard 2 Dec 2026). On a notch-cleaned light curve, mirror boxes within the
    cleaner's reach of the signal's own dips are not tried. Go-red: a mirror dip right beside the own dip counts in
    full without the rule and drops out with it; a mirror dip half a cycle away (a wave's) counts either way; on
    other cleaning nothing is skipped."""
    rng = np.random.default_rng(5)
    t = np.concatenate([np.arange(a, a + 26, 10 / 1440) for a in (0, 28, 365, 393)])
    P, t0 = 3.4, 1.3
    x = (((t - t0) / P + 0.5) % 1 - 0.5) * P
    D0 = periodic.ref_duration(STAR)
    near = 1 + 4e-4 * rng.standard_normal(len(t))
    near[np.abs(x - 0.15) < 0.05] -= 1e-3                  # mirror dip 3.6 h after the own dip: inside the reach
    far = 1 + 4e-4 * rng.standard_normal(len(t))
    far[np.abs(np.abs(x) - P / 2) < 0.05] -= 1e-3          # half a cycle away
    sd = 4e-4
    ex = vet.mirror_exclude((t, near, sd, dict(cleaning='notch')), STAR, t0, 0.1)
    assert ex[1] == pytest.approx(periodic.NOTCH_WIN * D0 + 0.05) and ex[1] > 0.3
    assert vet.mirror_exclude((t, near, sd, dict(cleaning='median')), STAR, t0, 0.1) is None
    s_near = periodic.mirror_strength(t, near, sd, D0, P, 'coherent')
    s_near_ex = periodic.mirror_strength(t, near, sd, D0, P, 'coherent', exclude=ex)
    assert s_near >= 7 and s_near_ex < 7, (s_near, s_near_ex)
    s_far = periodic.mirror_strength(t, far, sd, D0, P, 'coherent')
    s_far_ex = periodic.mirror_strength(t, far, sd, D0, P, 'coherent', exclude=ex)
    assert s_far >= 7 and s_far_ex >= 0.8 * s_far, (s_far, s_far_ex)          # still counts (the background moves a little)


def test_missing_mirror_is_not_measured():
    """No other-way-up light curve, or a NaN strength: not measured, which never lets a signal through."""
    assert _gate(dict(P=3.4, sde=40.0))[1] == 'unmeasured'
    assert _gate(dict(P=3.4, sde=40.0, mirror_sde=math.nan))[1] == 'unmeasured'
    cal = gates.load('periodic_gates', 9)
    assert gates.evaluate(dict(P=3.4, sde=40.0), STAR, [], [], cal).verdict != 'PASS'


@pytest.mark.parametrize('ms,sde,want', [(33.3, 37.3, 'fail'),   # TTS-0096's wave, either way round
                                         (37.3, 33.3, 'fail'),
                                         (6.9, 10.0, 'pass'),     # under the floor: noise at one period
                                         (9.0, 20.0, 'pass'),     # under half its own strength
                                         (10.0, 20.0, 'fail')])   # exactly half: a wave
def test_cutoffs(ms, sde, want):
    assert _gate(dict(P=1.0, sde=sde, mirror_sde=ms))[1] == want


def test_older_files_never_run_it(monkeypatch):
    """v8 runs must stay exactly as before: no mirror light curve is made and no gate is added."""
    assert not any(g['id'] == 'G1_mirror' for g in gates.load('periodic_gates', 8)['gates'])
    v9 = gates.load('periodic_gates', 9)
    v8 = gates.load('periodic_gates', 8)
    assert [g for g in v9['gates'] if g['id'] != 'G1_mirror'] == v8['gates']
    assert v9.get('cleaning') == v8.get('cleaning')
    assert next(g for g in v9['gates'] if g['id'] == 'G1_mirror')['skip_notch_reach'] is True   # records what vet does
    L = _lc(wave=3e-4)
    calls = []
    real_prep = periodic.prep
    monkeypatch.setattr(pipeline.data, 'load', lambda tic: L)
    monkeypatch.setattr(pipeline.data, 'star', lambda tic: STAR)
    monkeypatch.setattr(pipeline.periodic, 'prep', lambda *a, **k: calls.append(k.get('invert')) or real_prep(*a, **k))
    rec = dict(tic=1, peaks=[dict(P=0.69, t0=0.1, dur=0.08, depth=3e-4, sde=30.0, mode='semi', dP=1e-4)])
    kn = dict(known_periods=[], tce_periods=[])
    rows8 = pipeline.triage_star(rec, v8, kn=kn)
    assert True not in calls and 'mirror_sde' not in rows8[0]['vet']
    calls.clear()
    rows9 = pipeline.triage_star(rec, v9, kn=kn)
    assert True in calls and 'mirror_sde' in rows9[0]['vet']
    assert dict(o[:2] for o in rows9[0]['outcomes'])['G1_mirror'] in ('pass', 'fail')   # measured


def test_measure_makes_its_own_mirror_under_v9(monkeypatch):
    """Callers that vet a peak directly (the scorecard, the CLI) get the mirror value under v9 without passing one;
    under v8 nothing is added."""
    monkeypatch.delenv('DIPLO_MIRROR', raising=False)
    L = _lc(dip=1.5e-3)
    pk = dict(P=3.4, t0=1.3, dur=0.12, sde=30.0, mode='coherent', dP=1e-4)
    gates.load('periodic_gates', 8)
    assert 'mirror_sde' not in vet.measure(L, STAR, pk)
    gates.load('periodic_gates', 9)
    V = vet.measure(L, STAR, pk)
    assert np.isfinite(V['mirror_sde']) and _gate(V)[1] == 'pass'
    gates.load('periodic_gates', 8)
    assert 'DIPLO_MIRROR' not in __import__('os').environ
