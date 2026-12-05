"""TESS full-frame exposure times by sector (fit.texp_of_sector).

Sectors 1-26 (the first two years, south then north) were 30-minute full-frame exposures, sectors 27-55 10-minute,
and sector 56 on 200-second. DIPLO has always used 10 minutes from sector 14, which is wrong for the 2019-20
northern sky (sectors 14-26). The corrected times are switched on only by a deep_tests cutoff file that lists them
(`ffi_exposure_seconds`), so every cutoff file shipped so far keeps exactly its old results.
"""
import glob
import os
import re

import numpy as np
import pytest
import yaml

from transit import fit
from transit.paths import CAL_DIR

SECONDS = lambda s, table: np.round(np.asarray(fit.texp_of_sector(s, table)) * 86400).astype(int).tolist()
SECTORS = [1, 13, 14, 20, 26, 27, 40, 55, 56, 90]


def test_corrected_times_by_sector():
    assert SECONDS(SECTORS, fit.TESS_FFI_EXPOSURE) == [1800, 1800, 1800, 1800, 1800, 600, 600, 600, 200, 200]


def test_legacy_times_unchanged():
    # What DIPLO gave before the fix; must stay so for every existing cutoff file (a patch may not move a result).
    assert SECONDS(SECTORS, fit.LEGACY_FFI_EXPOSURE) == [1800, 1800, 600, 600, 600, 600, 600, 600, 200, 200]
    assert SECONDS(SECTORS, fit.exposure_table(None)) == SECONDS(SECTORS, fit.LEGACY_FFI_EXPOSURE)
    assert SECONDS(SECTORS, fit.LEGACY_FFI_EXPOSURE) == SECONDS(SECTORS, fit.texp_of_sector.__defaults__[0])


def test_cutoff_file_switches_corrected_times_on():
    cal = {'ffi_exposure_seconds': [{'last_sector': 26, 'seconds': 1800}, {'last_sector': 55, 'seconds': 600},
                                    {'last_sector': None, 'seconds': 200}]}
    assert fit.exposure_table(cal) == fit.TESS_FFI_EXPOSURE


@pytest.mark.parametrize('rows', [
    [{'last_sector': 26, 'seconds': 1800}, {'last_sector': 55, 'seconds': 600}],               # no open last span
    [{'last_sector': 55, 'seconds': 600}, {'last_sector': 26, 'seconds': 1800}, {'last_sector': None, 'seconds': 200}],
    [{'last_sector': None, 'seconds': 1800}, {'last_sector': None, 'seconds': 200}],
])
def test_bad_tables_refused(rows):
    with pytest.raises(ValueError):
        fit.exposure_table({'ffi_exposure_seconds': rows})


def test_shipped_cutoff_files_keep_legacy_times():
    # Every deep_tests file before v11 lists no exposure times, so none of them moves a result.
    for path in glob.glob(os.path.join(CAL_DIR, 'deep_tests_v*.yaml')):
        if int(re.search(r'_v(\d+)\.yaml$', path).group(1)) >= 11:
            continue
        with open(path) as fh:
            cal = yaml.safe_load(fh)
        assert fit.exposure_table(cal) == fit.LEGACY_FFI_EXPOSURE, os.path.basename(path)


def test_model_integrates_sector_20_over_30_minutes():
    t = np.linspace(0, 1, 50)
    s = np.full(t.size, 20)
    legacy = fit.Model(t, s, 3.0, 0.5)
    fixed = fit.Model(t, s, 3.0, 0.5, fit.TESS_FFI_EXPOSURE)
    assert [round(M.exp_time * 86400) for _, M in legacy.groups] == [600]
    assert [round(M.exp_time * 86400) for _, M in fixed.groups] == [1800]
    a = legacy(0.5, 3.0, 0.1, 0.3, 0.0, 0.4, 0.3)
    b = fixed(0.5, 3.0, 0.1, 0.3, 0.0, 0.4, 0.3)
    assert a.min() < b.min()      # a longer exposure smears the dip: shallower bottom


def test_v11_switches_the_corrected_times_on():
    with open(os.path.join(CAL_DIR, 'deep_tests_v11.yaml')) as fh:
        cal = yaml.safe_load(fh)
    assert fit.exposure_table(cal) == fit.TESS_FFI_EXPOSURE
    # the shipped 0.8 configs use it; the 0.7 ones still do not
    from transit import config
    assert config.load('quick@6').cutoff_files['deep'] == 'deep_tests_v11.yaml'
    assert config.load('quick@5').cutoff_files['deep'] == 'deep_tests_v10.yaml'


def test_a_real_run_uses_the_30_minute_times():
    """Wiring: the table the 0.8 config names reaches the TRICERATOPS inputs and the transit model; 0.7's does not."""
    from transit import config, pipeline
    def table(ref):
        with open(os.path.join(CAL_DIR, config.load(ref).cutoff_files['deep'])) as fh:
            return fit.exposure_table(yaml.safe_load(fh))
    t = np.linspace(0, 20, 4000)
    f = np.ones_like(t)
    s = np.full(t.size, 20)
    V = dict(P=3.0, t0=1.0, dur_h=2.0, depth=0.001)
    used = {}
    for ref in ('quick@5', 'quick@6'):
        *_, kw = pipeline._triceratops_inputs(t, f, s, 1e-3, V, None, 0.001, table(ref))
        used[ref] = kw['inputs']['exposure_seconds']
        m = fit.Model(t, s, 3.0, 1.0, table(ref))
        assert [round(M.exp_time * 86400) for _, M in m.groups] == [used[ref]]
    assert used == {'quick@5': 600, 'quick@6': 1800}
