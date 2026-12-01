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


def test_cutoff_at_least_control_max():
    null = {'short': [8.0], 'long': []}
    cuts4 = sgates.ses_cutoffs(V4, 400, null)
    cuts5 = sgates.ses_cutoffs(V5, 400, null, {'short': [40.0], 'long': [], 'coverage': 1.0})
    assert cuts5['short'] == 40.0 and cuts5['long'] == cuts4['long']


def test_go_red_dip_below_control_max_fails_under_v5():
    """A dip that clears v4's cutoff but not the sky's own highest dip must fail under v5."""
    null = {'short': [], 'long': []}
    m = dict(ok=True, cov_in=1, cov_L=1, cov_R=1, edge_d=2, n_badflag=0, bkg_z=0, cen_z=0, asym_z=0, flare_n=0,
             dep_z=9, depth=1e-3, var_ratio=1)
    ev = (2000.0, 3.0, 1e-3, 30.0, 60)
    star = dict(rad=0.7, mass=0.7); kn = dict(host=False, tce_epoch=False)
    ses = lambda cal, cuts: next(c for c in sgates.evaluate(m, ev, star, 0.5, kn, ('OK', []), cal, ses_cuts=cuts)
                                 if c.test == 'SES')
    assert ses(V4, sgates.ses_cutoffs(V4, 400, null)).outcome == 'pass'
    c5 = ses(V5, sgates.ses_cutoffs(V5, 400, null, {'short': [35.0], 'long': [], 'coverage': 1.0}))
    assert c5.outcome == 'fail'


@pytest.mark.parametrize('ctl', [None, {'short': [], 'long': [], 'coverage': 0.5}])
def test_missing_or_thin_control_lets_nothing_through(ctl):
    cuts = sgates.ses_cutoffs(V5, 400, {'short': [], 'long': []}, ctl)
    assert cuts == {'short': None, 'long': None}
    m = dict(ok=True); ev = (2000.0, 3.0, 1e-3, 99.0, 60)
    c = next(c for c in sgates.evaluate(m, ev, {}, 0.5, {}, None, V5, ses_cuts=cuts) if c.test == 'SES')
    assert c.outcome == 'unmeasured' and 'control' in c.reason


def test_replay_v5_without_control_data_passes_nothing():
    r = sreplay.replay(V5, coverage={})
    assert r['fakes_pass'] == 0 and r['null_false_alarms'] == 0
