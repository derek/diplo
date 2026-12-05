"""periodic_gates_v10 / giant_gates_v3 (DIPLO 0.8, docs/FLATNESS.md): the flatness check's size bar is 10% of the dip,
not 3%; the red-noise number and everything else are unchanged, and the older files give exactly their old answers."""
import copy, math
import pytest
import gates

V9, V10 = gates.load('periodic_gates', 9), gates.load('periodic_gates', 10)
G2, G3 = gates.load('giant_gates', 2), gates.load('giant_gates', 3)
# a long dip on a subgiant with slow noise: flat for its noise (red 1.3), leftovers 7% of the dip (design-half numbers)
LONG = dict(P=8.6, depth=4e-4, snr=34.3, odd=4e-4, odd_e=2e-5, even=4e-4, even_e=2e-5, sec05=0., sec05_e=2e-5,
            oot_chi2=6.1, oot_chi2_red=1.3, red_beta=2.19, rotP=3.1, rotPow=0.03, max_ev_frac=0.03,
            season_snr=[20., 24.], ntr=92, dur_h=8.4, sde=60., search_mode='coherent', oe_sig_scatter=0.8,
            depth_med_over_mean=0.97, mirror_sde=2.0)
STAR = dict(rad=2.2, mass=1.3)


def oot(V, cal):
    return next(o for o in gates.evaluate(V, STAR, [], [], cal).outcomes if o[0] == 'G1_oot')[1]


@pytest.mark.parametrize('new, old', [(V10, V9), (G3, G2)])
def test_long_dip_flat_for_its_noise_passes_new_and_failed_old(new, old):
    assert oot(LONG, old) == 'fail'
    assert oot(LONG, new) == 'pass'


@pytest.mark.parametrize('cal', [V10, G3])
@pytest.mark.parametrize('change', [dict(oot_chi2_red=3.1),               # real leftovers even allowing for slow noise
                                    dict(snr=20.),                          # leftovers 12% of the dip
                                    dict(oot_chi2=30., snr=15.),            # a spotted star's wave: 37% of the dip
                                    dict(oot_chi2_red=None), dict(oot_chi2_red=math.nan), dict(snr=None), dict(snr=0.)])
def test_goes_red_on_purpose(cal, change):
    V = copy.deepcopy(LONG); V.update(change)
    assert oot(V, cal) == 'fail', change


def test_missing_flatness_is_not_measured_never_a_pass():
    V = copy.deepcopy(LONG); V['oot_chi2'] = None
    assert oot(V, V10) == 'unmeasured'


def test_only_the_flatness_size_bar_changed():
    for new, old in ((V10, V9), (G3, G2)):
        a = {g['id']: g for g in old['gates']}; b = {g['id']: g for g in new['gates']}
        assert a.keys() == b.keys()
        for gid in a:
            x, y = dict(a[gid]), dict(b[gid])
            if gid == 'G1_oot':
                assert (x.pop('rel_cut'), y.pop('rel_cut')) == (0.03, 0.10)
                x.pop('label'); y.pop('label')
            assert x == y, gid
    assert V10.get('cleaning') == V9.get('cleaning')
