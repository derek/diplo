"""periodic_gates_v10 (DIPLO 0.8, docs/FLATNESS.md): the flatness check's size bar is 10% of the dip, not 3%; the
red-noise number and everything else are unchanged, the giant gate list stays at v2, and the older files give
exactly their old answers."""
import copy, glob, math, os
import pytest
import gates
from transit import config, paths

V9, V10 = gates.load('periodic_gates', 9), gates.load('periodic_gates', 10)
# a long dip on a subgiant with slow noise: flat for its noise (red 1.3), leftovers 7% of the dip (design-half numbers)
LONG = dict(P=8.6, depth=4e-4, snr=34.3, odd=4e-4, odd_e=2e-5, even=4e-4, even_e=2e-5, sec05=0., sec05_e=2e-5,
            oot_chi2=6.1, oot_chi2_red=1.3, red_beta=2.19, rotP=3.1, rotPow=0.03, max_ev_frac=0.03,
            season_snr=[20., 24.], ntr=92, dur_h=8.4, sde=60., search_mode='coherent', oe_sig_scatter=0.8,
            depth_med_over_mean=0.97, mirror_sde=2.0)
STAR = dict(rad=2.2, mass=1.3)


def oot(V, cal):
    return next(o for o in gates.evaluate(V, STAR, [], [], cal).outcomes if o[0] == 'G1_oot')[1]


def test_long_dip_flat_for_its_noise_passes_v10_and_failed_v9():
    assert oot(LONG, V9) == 'fail'
    assert oot(LONG, V10) == 'pass'


@pytest.mark.parametrize('rel, want', [(0.099, 'pass'), (0.101, 'fail')])
def test_edge_of_the_bar(rel, want):
    V = copy.deepcopy(LONG); V['oot_chi2'] = (rel * V['snr']) ** 2     # sqrt(oot_chi2) / snr = rel
    assert oot(V, V10) == want


@pytest.mark.parametrize('change', [dict(oot_chi2_red=3.1),               # real leftovers even allowing for slow noise
                                    dict(snr=20.),                          # leftovers 12% of the dip
                                    dict(oot_chi2=30., snr=15.),            # a spotted star's wave: 37% of the dip
                                    dict(oot_chi2_red=None), dict(oot_chi2_red=math.nan), dict(snr=None), dict(snr=0.)])
def test_goes_red_on_purpose(change):
    V = copy.deepcopy(LONG); V.update(change)
    assert oot(V, V10) == 'fail', change


@pytest.mark.parametrize('cal', [V9, V10])
def test_missing_flatness_is_not_measured_never_a_pass(cal):
    V = copy.deepcopy(LONG); V['oot_chi2'] = None
    assert oot(V, cal) == 'unmeasured'


def test_only_the_flatness_size_bar_changed():
    a = {g['id']: g for g in V9['gates']}; b = {g['id']: g for g in V10['gates']}
    assert a.keys() == b.keys()
    for gid in a:
        x, y = dict(a[gid]), dict(b[gid])
        if gid == 'G1_oot':
            assert (x.pop('rel_cut'), y.pop('rel_cut')) == (0.03, 0.10)
            x.pop('label'); y.pop('label')
        assert x == y, gid
    assert V10.get('cleaning') == V9.get('cleaning')


def test_giant_list_unchanged_and_old_configs_keep_their_files():
    newest = max(int(f.rsplit('_v', 1)[1][:-5]) for f in glob.glob(os.path.join(paths.CAL_DIR, 'giant_gates_v*.yaml')))
    assert newest == 2                                                       # 0.8 leaves giant-sized dips alone
    g = next(x for x in gates.load('giant_gates', newest)['gates'] if x['id'] == 'G1_oot')
    assert g['rel_cut'] == 0.03
    assert config.load('quick@5').cutoff_files['periodic'] == 'periodic_gates_v9.yaml'
    assert config.load('quick@6').cutoff_files['periodic'] == 'periodic_gates_v10.yaml'
    # the same long dip judged by each config's own periodic file: the old config keeps its old answer
    assert oot(LONG, gates.load('periodic_gates', config.load('quick@5').periodic_cutoffs[1])) == 'fail'
    assert oot(LONG, gates.load('periodic_gates', config.load('quick@6').periodic_cutoffs[1])) == 'pass'
