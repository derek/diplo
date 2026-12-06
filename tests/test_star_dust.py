"""deep_tests_v12 (docs/STAR_DUST.md): the star's size is corrected for interstellar dust with the TIC's E(B-V).

v10 and older configs give exactly their old answers; a far, dust-dimmed star that v10 measured too small (and whose
real planet then failed the density test) is measured at its true size under v12; a far star with no E(B-V) is not
measured rather than measured too small; and the density test still fails a real mismatch (go-red). Offline: the
stars are made up, not taken from any search.
"""
import copy
import os

import numpy as np
import pytest
import yaml

from transit import star, config
from transit.outcome import PASS, FAIL, UNMEASURED
from transit.paths import CAL_DIR

V10 = yaml.safe_load(open(os.path.join(CAL_DIR, 'deep_tests_v10.yaml')))
V12 = yaml.safe_load(open(os.path.join(CAL_DIR, 'deep_tests_v12.yaml')))
DUST = V12['star_dust']


def far_star(ebv=0.5, e_ebv=0.03, dist_pc=600.0, teff=6000.0, mass=1.1, radius=1.3, teff_src='spect', gsp=None):
    """A made-up F/G star whose true radius is `radius`, seen through `ebv` of dust (TIC-style dict). teff_src is the
    TIC's TeffFlag; gsp is Gaia's GSP-Phot E(B-V) (default: the true dust)."""
    plx = 1000.0 / dist_pc - 0.02                  # star.measure adds the +0.02 mas zero-point back
    # absolute G of the true star: bolometric magnitude minus the bolometric correction
    L = radius ** 2 * (teff / 5772.0) ** 4
    G_abs = 4.74 - 2.5 * np.log10(L) - float(star._bc_g(np.array(teff)))
    G = G_abs + 5 * np.log10(dist_pc / 10) + DUST['r_g'] * (ebv if ebv == ebv else 0.0)
    tab = np.array(DUST['colour_check']['bprp0'], float)          # the star's colour, reddened by the same dust
    bprp = float(np.interp(teff, tab[:, 0], tab[:, 1])) + DUST['colour_check']['r_bprp'] * (ebv if ebv == ebv else 0.0)
    g = (ebv if ebv == ebv else 0.0) if gsp is None else gsp
    r = DUST['colour_check']['r_bprp']
    return dict(gaia=dict(parallax=plx, parallax_error=0.02, phot_g_mean_mag=G, bp_rp=bprp, ebpminrp_gspphot=r * g,
                          ebpminrp_gspphot_lower=r * g - 0.002, ebpminrp_gspphot_upper=r * g + 0.002),
                kmag=np.nan, e_kmag=np.nan, teff=teff, mass=mass, ebv=ebv, e_ebv=e_ebv, teff_src=teff_src)


def test_v12_only_adds_the_dust_block_and_the_ratio_error():
    a, b = copy.deepcopy(V10), copy.deepcopy(V12)
    for c in (a, b):
        for k in ('version', 'status', 'motivated_by', 'note_on_numbering', 'changes_from_v9', 'changes_from_v10'):
            c.pop(k, None)
    sd = b.pop('star_dust'); cc = sd.pop('colour_check')
    assert sd == dict(r_g=2.740, r_ks=0.306, sys_frac=0.2, needed_beyond_pc=150)
    assert (cc['r_bprp'], cc['teff_err'], cc['intrinsic'], cc['max_sigma']) == (1.339, 150, 0.04, 3)
    assert b['density_match'].pop('star_log') is True
    assert a == b                                                  # every other cutoff unchanged


def test_shipped_configs_old_ignores_dust_new_corrects():
    assert config.load('quick@6').cutoff_files['deep'] == 'deep_tests_v10.yaml' and 'star_dust' not in V10
    assert config.load('quick@7').cutoff_files['deep'] == 'deep_tests_v12.yaml'


def test_without_dust_block_the_answer_is_exactly_the_old_one():
    st = far_star()
    old = star.measure(st)                                         # v10 call
    assert star.measure(st, dust=None) == old
    assert star.measure(st, dust=V10.get('star_dust')) == old
    assert old['extinction_ignored'] is True


def test_dust_dimmed_star_gets_its_true_size_back():
    st = far_star(ebv=0.5, radius=1.3)
    old, new = star.measure(st), star.measure(st, dust=DUST)
    assert old['R'] == pytest.approx(1.3 / 10 ** (0.2 * DUST['r_g'] * 0.5), rel=0.03)   # ~0.70: far too small
    assert new['R'] == pytest.approx(1.3, rel=0.03)
    assert new['R_e'] > old['R_e']                                 # the dust map's own error is carried
    assert new['rho'] < old['rho'] / 4                             # the density moves the most (R cubed)
    assert new['extinction_ignored'] is False and 'dust-corrected' in new['method']


def test_no_dust_means_no_change():
    st = far_star(ebv=0.0, e_ebv=0.0)
    assert star.measure(st, dust=DUST)['R'] == pytest.approx(star.measure(st)['R'], rel=1e-9)


@pytest.mark.parametrize('ebv', [np.nan, None, -0.1])
def test_far_star_without_reddening_is_not_measured(ebv):
    st = far_star(ebv=0.0); st['ebv'] = ebv
    assert star.measure(st, dust=DUST) is None                    # not measured, never "measured too small"


def test_near_star_without_reddening_keeps_the_old_size_and_says_so():
    st = far_star(ebv=0.0, dist_pc=100.0); st['ebv'] = np.nan
    new = star.measure(st, dust=DUST)
    assert new['R'] == pytest.approx(star.measure(st)['R'], rel=1e-9)
    assert 'dust-corrected' not in new['method'] and 'dust ignored' in new['method'] and new['ebv'] is None


@pytest.mark.parametrize('ebv', [0.1, 0.3, 0.5])
def test_low_density_fails_on_a_dusty_star_under_the_ratio_error(ebv):
    # with a plain +- error at E(B-V) 0.5 every low density passed (Fable review, diplo #131); as a ratio it fails
    st = far_star(ebv=ebv); sm = star.measure(st, dust=DUST)
    assert star.density_check(density_of_fit(0.1 * sm['rho']), sm, V12).outcome == FAIL
    assert star.density_check(density_of_fit(sm['rho']), sm, V12).outcome == PASS


def test_far_red_dwarf_without_reddening_keeps_its_ks_size():
    st = dict(gaia=dict(parallax=1000 / 300 - 0.02, parallax_error=0.02, phot_g_mean_mag=16.0), kmag=12.5,
              e_kmag=0.02, teff=3800.0, mass=0.5, ebv=np.nan, e_ebv=np.nan)
    new = star.measure(st, dust=DUST)
    assert 'Mann2015' in new['method'] and 'no TIC E(B-V)' in new['method'] and new['extinction_ignored']
    assert new['R'] == pytest.approx(star.measure(st)['R'], rel=1e-9)


def test_red_dwarf_ks_correction_is_small():
    tab = np.array(DUST['colour_check']['bprp0'], float)
    st = dict(gaia=dict(parallax=1000 / 50 - 0.02, parallax_error=0.02, phot_g_mean_mag=12.0,
                        bp_rp=float(np.interp(4000.0, tab[:, 0], tab[:, 1])) + 1.339 * 0.02), kmag=10.0,
              e_kmag=0.02, teff=4000.0, mass=0.6, ebv=0.02, e_ebv=0.01, teff_src='spect')
    old, new = star.measure(st), star.measure(st, dust=DUST)
    assert 'Mann2015' in new['method']
    assert 0 < new['R'] / old['R'] - 1 < 0.01                      # A_Ks = 0.006 mag: well under 1%


def density_of_fit(st_true_rho):
    return dict(rho=st_true_rho, rho_e=0.08 * st_true_rho, b=0.3, k=0.08, P=3.4)


def test_real_planet_on_a_dusty_star_failed_v10_and_passes_v12():
    st = far_star(ebv=0.5, radius=1.3, mass=1.1)
    true_rho = 1.1 / 1.3 ** 3                                      # what a planet's transit would read
    fit = density_of_fit(true_rho)
    assert star.density_check(fit, star.measure(st), V10).outcome == FAIL
    assert star.density_check(fit, star.measure(st, dust=DUST), V12).outcome == PASS


@pytest.mark.parametrize('ebv, factor', [(0.5, 6.0), (0.5, 0.15), (0.5, 0.05), (0.1, 6.0), (0.1, 0.15)])   # another host
def test_goes_red_on_purpose(ebv, factor):
    st = far_star(ebv=ebv, radius=1.3, mass=1.1)
    fit = density_of_fit(factor * 1.1 / 1.3 ** 3)
    assert star.density_check(fit, star.measure(st, dust=DUST), V12).outcome == FAIL


def test_far_star_without_reddening_makes_the_density_test_unmeasured():
    st = far_star(); st['ebv'] = np.nan
    fit = density_of_fit(0.5)
    assert star.density_check(fit, star.measure(st, dust=DUST), V12).outcome == UNMEASURED


def test_a_star_not_measured_still_leaves_the_companion_check_a_mass():
    # a far hot star with no E(B-V) is not measured under v12; the Gaia heavy-companion rule-out then uses the TIC
    # mass (pipeline._mass), and LEO-Vetter the TIC radius and mass (vetters.leo), so neither goes silent
    from transit import pipeline
    st = far_star(); st['ebv'] = np.nan
    assert star.measure(st, dust=DUST) is None
    assert pipeline._mass(None, st) == pytest.approx(1.1)


# star.measure from the released DIPLO 0.8.0 (git main, deep_tests_v10), pinned: the old path must not drift
PINNED_080 = [(dict(), dict(R=0.6919683276780939, R_e=0.025329378485018705, M=1.0998439549040728,
                            rho=3.30760742022695, rho_e=0.4899199963163039)),
              (dict(ebv=0.3, dist_pc=300.0, teff=5500.0, mass=0.95, radius=1.0),
               dict(R=0.685173532599217, R_e=0.028475696694984842, M=0.94986523378079, rho=2.939325120082196,
                    rho_e=0.46896817518008826))]


@pytest.mark.parametrize('kw, want', PINNED_080)
def test_old_path_gives_the_released_numbers(kw, want):
    got = star.measure(far_star(**kw))
    for k, v in want.items():
        assert got[k] == pytest.approx(v, rel=1e-12), k


def test_catalogue_dust_that_the_star_colour_contradicts_is_not_trusted():
    # TOI-4507-like (Fable review 2 of diplo #131): the TIC lists E(B-V) 0.5 at 178 pc, but the Gaia colour is the
    # dust-free colour for the temperature. v12 must not correct with it: beyond 150 pc no G-band size at all
    st = far_star(ebv=0.0, dist_pc=178.0, radius=1.04); st['ebv'], st['e_ebv'] = 0.5, 0.01
    assert star._dust_trusted(st, DUST)[0] is False
    assert star.measure(st, dust=DUST) is None
    near = far_star(ebv=0.0, dist_pc=120.0, radius=1.04); near['ebv'], near['e_ebv'] = 0.5, 0.01
    assert star.measure(near, dust=DUST)['R'] == pytest.approx(1.04, rel=0.03)   # within 150 pc: dust ignored, as before


def test_catalogue_dust_without_an_error_takes_the_colour_error():
    st = far_star(ebv=0.3); st['e_ebv'] = np.nan
    new = star.measure(st, dust=DUST)
    assert new['R'] == pytest.approx(1.3, rel=0.03) and new['R_e'] > 0.05


def test_no_colour_far_star_is_not_measured():
    st = far_star(ebv=0.3); st['gaia'].pop('bp_rp')
    assert star.measure(st, dust=DUST) is None


def test_without_the_ratio_error_the_low_density_case_was_red_before():
    # shows the go-red test catches the hole the ratio error closes: plain +- error, E(B-V) 0.5, low density passes
    plain = copy.deepcopy(V12); plain['density_match'].pop('star_log')
    st = far_star(ebv=0.5); sm = star.measure(st, dust=DUST)
    assert star.density_check(density_of_fit(0.1 * sm['rho']), sm, plain).outcome == PASS
    assert star.density_check(density_of_fit(0.1 * sm['rho']), sm, V12).outcome == FAIL


def test_colour_based_temperature_is_checked_against_gaia_not_its_own_colour():
    # Fable review 3 of diplo #131: when the TIC made its temperature from the colour after removing its own E(B-V),
    # the colour hands that E(B-V) back. Made up: true dust 0.05, TIC says 0.35; the TIC temperature (here 6000 K) is
    # what the colour gives after removing 0.35, so the colour check agrees with the wrong value. GSP-Phot says 0.05.
    st = far_star(ebv=0.35, dist_pc=400.0, teff_src='dered', gsp=0.05)
    cc_only = copy.deepcopy(DUST); cc_only['colour_check'].pop('gaia_check')
    assert star._dust_trusted(st, cc_only)[0] is True          # red before: the colour alone cannot see it
    ok_, txt = star._dust_trusted(st, DUST)
    assert ok_ is False and 'GSP-Phot' in txt
    assert star.measure(st, dust=DUST) is None                  # beyond 150 pc: no G-band size rather than a wrong one


def test_colour_based_temperature_with_honest_dust_is_trusted():
    st = far_star(ebv=0.3, dist_pc=400.0, teff_src='dered')
    assert star._dust_trusted(st, DUST)[0] is True
    assert star.measure(st, dust=DUST)['R'] == pytest.approx(1.3, rel=0.03)


def test_colour_based_temperature_without_gaia_dust_is_not_measured():
    st = far_star(ebv=0.3, dist_pc=400.0, teff_src='dered'); st['gaia'].pop('ebpminrp_gspphot')
    assert star._dust_trusted(st, DUST)[0] is None
    assert star.measure(st, dust=DUST) is None
    st['teff_src'] = None                                        # an old saved record without the column: same, safe
    assert star.measure(st, dust=DUST) is None


def test_near_star_with_refused_dust_says_the_value_was_not_trusted():
    near = far_star(ebv=0.0, dist_pc=120.0, radius=1.04); near['ebv'], near['e_ebv'] = 0.5, 0.01
    m = star.measure(near, dust=DUST)['method']
    assert 'TIC E(B-V) not trusted: dust ignored (within 150 pc)' in m
