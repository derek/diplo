"""Empty-sky control for single dips (tools/transit/skyctl.py, calibration/single_transit_gates_v5.yaml, DIPLO 0.5).

Synthetic cut-outs: a star in the middle of a 15x15 patch, flat sky, white noise. The control must
- find a dip that only the sky makes (the upside-down null cannot see it),
- find nothing much when the sky is quiet,
- match the star's own noise level (so control scores are on the star's scale),
- be "not measured" without cut-outs, and then let no single dip through (go-red).
"""
import numpy as np
import pytest

from transit import sgates, single, skyctl, sreplay

V4, V5 = sgates.load(4), sgates.load(5)
C = V5['control']
CAD = 200 / 86400.


def _star_lc(n, t0=2000.0, sector=60, seed=1, sd=8e-4):
    rng = np.random.default_rng(seed)
    t = t0 + np.arange(n) * CAD
    z = np.zeros(n)
    return dict(t=t, f=1 + rng.normal(0, sd, n), e=np.full(n, sd), q=np.zeros(n, np.int64), b=1e-3 + z,
                c1=z.copy(), c2=z.copy(), s=np.full(n, sector, np.int16), cam=np.ones(n, np.int16),
                ccd=np.ones(n, np.int16))


def _cutout(tmp_path, L, sky_dip=None, seed=2, name='cut.fits'):
    """FITS cut-out matching L's times. sky_dip=(tc, dur_d, e/s per pixel) dims one patch of sky next to the star."""
    from astropy.io import fits
    rng = np.random.default_rng(seed)
    n = len(L['t']); yy, xx = np.mgrid[:15, :15]
    r2 = (xx - 7) ** 2 + (yy - 7) ** 2
    star = 5e4 * np.exp(-r2 / (2 * 0.8 ** 2)) / (2 * np.pi * 0.8 ** 2)
    cube = 100.0 + star[None] * L['f'][:, None, None] + rng.normal(0, 3.0, (n, 15, 15))
    spot = (xx - 11) ** 2 + (yy - 7) ** 2 <= 2.0 ** 2      # one patch of sky 4 px from the star
    cube += 2.0 * ~spot[None]                                # the patch is the emptiest spot on the ring
    if sky_dip is not None:
        tc, dur, amp = sky_dip
        inside = np.abs(L['t'] - tc) < dur / 2
        cube[inside] -= amp * spot[None]
    cols = [fits.Column('TIME', 'D', array=L['t']), fits.Column('FLUX', '225E', dim='(15,15)', array=cube.astype(np.float32)),
            fits.Column('QUALITY', 'J', array=np.zeros(n, np.int32))]
    p = tmp_path / name
    fits.HDUList([fits.PrimaryHDU(), fits.BinTableHDU.from_columns(cols), fits.ImageHDU(np.zeros((15, 15)))]).writeto(p)
    return {int(L['s'][0]): str(p)}


def test_sky_only_dip_is_found(tmp_path):
    L = _star_lc(4000)
    tc = L['t'][2000]
    cut = _cutout(tmp_path, L, sky_dip=(tc, 4 / 24., 10.0))
    Lc = skyctl.control_lc(L, 1, C, cut)
    ev = skyctl.search(Lc, thr=7.0)
    assert ev and abs(ev[0][0] - tc) < 0.2 and ev[0][3] > 10
    # the star itself never dimmed, and its upside-down search cannot see a dip-only effect either
    assert not [e for e in single.search(L, -1, thr=7.0) if abs(e[0] - tc) < 0.2]


def test_quiet_sky_gives_no_strong_control_dip(tmp_path):
    L = _star_lc(4000)
    Lc = skyctl.control_lc(L, 1, C, _cutout(tmp_path, L))
    assert max([e[3] for e in skyctl.search(Lc, thr=5.0)], default=0) < 7


def test_noise_fill_matches_the_star(tmp_path):
    L = _star_lc(4000)
    Lc = skyctl.control_lc(L, 1, C, _cutout(tmp_path, L))
    a, b = skyctl._p2p(L['f']), skyctl._p2p(Lc['f'])
    assert abs(b / a - 1) < 0.1
    info = Lc['control_info'][60]
    assert info['sky_p2p'] < info['star_p2p']                   # the sky alone is quieter: why the fill is needed


def test_control_is_repeatable(tmp_path):
    L = _star_lc(2000)
    cut = _cutout(tmp_path, L)
    assert np.array_equal(skyctl.control_lc(L, 7, C, cut)['f'], skyctl.control_lc(L, 7, C, cut)['f'])


def test_no_cutout_is_not_measured():
    with pytest.raises(skyctl.NoControl):
        skyctl.control_lc(_star_lc(500), 1, C, {})


def _per_search(cal):
    import copy
    c = copy.deepcopy(cal); c['control']['per_search'] = True; c['control']['min_coverage'] = 0.9
    return c


def test_pool_raises_long_floor_only():
    """The 1,600 measured sky dips are in v5's pool: long-dip floor 15.82 -> 16.08, short unchanged."""
    assert sgates.ses_floor(V5, 400, 'long') == 16.08 and sgates.ses_floor(V4, 400, 'long') == 15.82
    assert sgates.ses_floor(V5, 400, 'short') == sgates.ses_floor(V4, 400, 'short')


def test_per_search_control_when_switched_on():
    null = {'short': [8.0], 'long': []}
    c = _per_search(V5)
    assert sgates.ses_cutoffs(c, 400, null, {'short': [40.0], 'long': [], 'coverage': 1.0})['short'] == 40.0
    assert sgates.ses_cutoffs(c, 400, null, None) == {'short': None, 'long': None}
    # v5 as shipped (Derek, 2 Dec 2026): no per-search sky; a control list is ignored
    assert sgates.ses_cutoffs(V5, 400, null, None)['short'] == 24.5


M_OK = dict(ok=True, cov_in=1, cov_L=1, cov_R=1, edge_d=2, n_badflag=0, bkg_z=0, cen_z=0, asym_z=0, flare_n=0,
            dep_z=9, depth=1e-3, var_ratio=1)


def _s1(sky_z):
    m = dict(M_OK, sky_z=sky_z)
    ev = (2000.0, 3.0, 1e-3, 30.0, 60)
    ch = sgates.evaluate(m, ev, dict(rad=0.7, mass=0.7), 0.5, dict(host=False, tce_epoch=False), ('OK', []), V5,
                         ses_cuts=sgates.ses_cutoffs(V5, 400, {'short': [], 'long': []}))
    return next(c for c in ch if c.test == 'S1'), ch


def test_go_red_sky_dip_at_the_same_time_fails():
    c, ch = _s1(6.0)
    assert c.outcome == 'fail'
    c, ch = _s1(1.0)
    assert c.outcome == 'pass' and all(x.outcome == 'pass' for x in ch)


def test_sky_not_measured_lets_nothing_through():
    c, _ = _s1(None)
    assert c.outcome == 'unmeasured'


def test_sky_check_on_cutouts(tmp_path):
    L = _star_lc(4000)
    tc = L['t'][2000]
    z_dip, _ = skyctl.sky_check(L, 1, tc, 4.0, C, _cutout(tmp_path, L, sky_dip=(tc, 4 / 24., 10.0), name='a.fits'))
    z_quiet, _ = skyctl.sky_check(L, 1, tc, 4.0, C, _cutout(tmp_path, L, name='b.fits'))
    assert z_dip > 4 and z_quiet < 4
    assert skyctl.sky_check(L, 1, tc, 4.0, C, {})[0] is None


def test_replay_v5_never_worse_than_v4():
    import os
    D = sreplay.load(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                  'tests', 'data', 'single_dip', 'replay.csv.gz'))   # from the checkout, not the package
    r4, r5 = sreplay.replay(V4, D), sreplay.replay(V5, D)
    assert r5['null_false_alarms'] <= r4['null_false_alarms'] and r5['fakes_pass'] == r4['fakes_pass']
