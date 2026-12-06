"""transit.exact: the spin-period periodogram that gives the same digits on any processor (periodic_gates_v11)."""
import math

import numpy as np

from transit import exact, periodic


def _curve(seed=1, span=60.0, n=3000):
    rng = np.random.default_rng(seed)
    t = np.sort(rng.uniform(0, span, n))
    y = 1 + 2e-3 * np.sin(2 * np.pi * t / 3.3) + 1e-3 * rng.normal(size=n)
    return t, y


def test_sincos_matches_the_maths_library():
    u = np.linspace(-1234.5, 1234.5, 200_001)
    for x in u[::97]:
        s, c = exact.sincos_turns(x)
        assert abs(s - math.sin(2 * math.pi * x)) < 2e-12 * max(1, abs(x))     # math.sin loses digits for big x
        assert abs(c - math.cos(2 * math.pi * x)) < 2e-12 * max(1, abs(x))
    for x in (0.0, 0.25, 0.5, 0.75, 1e-9, 0.125):
        s, c = exact.sincos_turns(x)
        assert abs(s - math.sin(2 * math.pi * x)) < 1e-15 and abs(c - math.cos(2 * math.pi * x)) < 1e-15


def test_power_matches_astropy_and_finds_the_spin():
    from astropy.timeseries import LombScargle
    t, y = _curve()
    fr, pw = exact.autopower(t, y, 1 / 15, 12, samples_per_peak=3)
    fa, pa = LombScargle(t, y).autopower(minimum_frequency=1 / 15, maximum_frequency=12, samples_per_peak=3)
    assert len(fr) == len(fa) and np.allclose(fr, fa, rtol=0, atol=1e-12)          # astropy's grid
    k = int(np.argmax(pw))
    assert abs(1 / fr[k] - 3.3) < 0.05          # grid step at 60 days of data: ~0.06 d
    sl = slice(max(0, k - 50), k + 50)
    direct = LombScargle(t, y).power(fr[sl], method='cython')                   # astropy's exact (slow) sum
    assert np.max(np.abs(pw[sl] - direct)) < 1e-10
    assert np.max(np.abs(pw - pa)) < 1e-6                                         # its fast approximation


def test_same_digits_whatever_the_number_of_threads():
    import numba
    t, y = _curve(seed=2, span=200.0, n=5000)
    f0, df, nf = exact.autofrequency(t, 1 / 15, 12, samples_per_peak=3)
    before = numba.get_num_threads()
    try:
        numba.set_num_threads(1)
        one = exact.ls_power(t, y, f0, df, nf)
        numba.set_num_threads(before)
        many = exact.ls_power(t, y, f0, df, nf)
    finally:
        numba.set_num_threads(before)
    assert one.tobytes() == many.tobytes()


def test_switched_on_only_by_the_cutoff_file(monkeypatch):
    import gates
    monkeypatch.delenv('DIPLO_EXACT_MATH', raising=False)
    gates.load('periodic_gates', 9)
    assert not periodic.exact_math()                       # older files: astropy, exactly their old results
    gates.load('periodic_gates', 11)
    assert periodic.exact_math()
    t, y = _curve(seed=3)
    fr, pw = periodic.lomb_scargle(t, y, 1 / 15, 12, 3)
    assert pw.tobytes() == exact.autopower(t, y, 1 / 15, 12, 3)[1].tobytes()
    gates.load('periodic_gates', 9)
    assert not periodic.exact_math()


def test_goes_red_when_the_sum_order_changes():
    """The check above would catch a machine-dependent sum: adding the same numbers in another order changes
    the last digits (why BLAS kernels differ by processor)."""
    t, y = _curve(seed=4)
    f0, df, nf = exact.autofrequency(t, 1 / 15, 12, samples_per_peak=3)
    a = exact.ls_power(t, y, f0, df, nf)
    perm = np.random.default_rng(0).permutation(len(t))
    b = exact.ls_power(t[perm], y[perm], f0, df, nf)
    assert np.allclose(a, b, rtol=0, atol=1e-12) and a.tobytes() != b.tobytes()


def test_exact_box_search_is_the_same_code_as_the_fast_one():
    import inspect
    def body(f, name):
        src = inspect.getsource(f.py_func)
        src = src[src.index('def '):]                        # without the decorator
        return src.replace(name, 'X').replace('"""_bls, except', '"""X, except').replace('"""bls, except', '"""X, except')
    assert body(periodic._bls_fast, '_bls_fast') == body(exact.bls, 'bls')
    assert body(periodic._bls_ex_fast, '_bls_ex_fast') == body(exact.bls_ex, 'bls_ex')


def test_exact_box_search_matches_the_fast_one_closely():
    t, y = _curve(seed=5, span=80.0, n=4000)
    y = 1.0 - y
    P = periodic.grid(80.0, 0.1, 0.5, 20.0)
    a = periodic._bls_fast(t, y, P, periodic.KD, 0.1 / 6, t[0])
    b = exact.bls(t, y, P, periodic.KD, 0.1 / 6, t[0])
    assert np.allclose(a[0], b[0], rtol=1e-9, atol=0)
