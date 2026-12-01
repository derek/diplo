"""giant_gates_v2 (draft for DIPLO 0.3): giant_gates_v1 with the periodic_gates_v7 flatness rule, nothing else changed.

A hot Jupiter whose light curve is not flat by the white-noise measure (its own phase curve, long baselines) passes when
the red-noise version is under 3 AND the leftovers are under 3% of the dip; each half alone, or a missing number, fails
(go-red). Every other gate is the same as v1.
"""
import copy, math
import pytest
import gates

G1 = gates.load('giant_gates', 1)
G2 = gates.load('giant_gates', 2)
HOT_JUPITER = dict(P=3.2, depth=0.012, snr=140., odd=0.012, odd_e=2e-4, even=0.012, even_e=2e-4, sec05=0., sec05_e=1e-4,
                   oot_chi2=6.4, oot_chi2_red=2.8, rotP=11.0, rotPow=0.03, max_ev_frac=0.05, season_snr=[80., 90.],
                   ntr=40, dur_h=2.8, sde=99., search_mode='semi', oe_sig_scatter=0.5, depth_med_over_mean=0.97)
STAR = dict(rad=1.1, mass=1.1)


def outcomes(V, cal):
    return dict((o[0], o[1]) for o in gates.evaluate(V, STAR, [], [], cal).outcomes)


def test_v2_only_changes_the_flatness_gate():
    a = {g['id']: g for g in G1['gates']}
    b = {g['id']: g for g in G2['gates']}
    assert a.keys() == b.keys()
    for k in a:
        if k != 'G1_oot':
            assert a[k] == b[k], k
    assert b['G1_oot']['rel_cut'] == 0.03 and b['G1_oot']['cut'] == a['G1_oot']['cut'] == 3


def test_hot_jupiter_with_small_leftovers_passes_v2_failed_v1():
    assert outcomes(HOT_JUPITER, G1)['G1_oot'] == 'fail'
    o = outcomes(HOT_JUPITER, G2)
    assert o['G1_oot'] == 'pass' and o['G3_size'] == 'pass'


@pytest.mark.parametrize('change', [dict(oot_chi2_red=3.5), dict(snr=60.), dict(oot_chi2_red=None),
                                    dict(oot_chi2_red=math.nan), dict(snr=None), dict(snr=0.)])
def test_way_through_needs_both_numbers(change):
    V = copy.deepcopy(HOT_JUPITER); V.update(change)
    assert outcomes(V, G2)['G1_oot'] == 'fail', change


def test_missing_flatness_is_unmeasured_never_pass():
    V = copy.deepcopy(HOT_JUPITER); V['oot_chi2'] = None
    assert outcomes(V, G2)['G1_oot'] == 'unmeasured'
