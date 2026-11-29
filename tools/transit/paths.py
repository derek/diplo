"""Where the frozen cutoff files are, in the repository and in an installed copy of the toolkit.

In plain words: the cutoffs live in calibration/ at the top of the repository. When the toolkit is
installed with pip (DIPLO, docs/STANDALONE.md), the same files are shipped inside the package as
transit/_calibration, unchanged. Every module finds them through CAL_DIR, so both work the same way.

Order: the DIPLO_CALIBRATION environment variable (a folder), then the packaged copy, then the
repository's calibration/. A missing folder is an error, never a silent default: a run without its
cutoffs must not run at all.
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
PACKAGED = os.path.join(HERE, '_calibration')
REPO = os.path.join(os.path.dirname(os.path.dirname(HERE)), 'calibration')


def cal_dir():
    env = os.environ.get('DIPLO_CALIBRATION')
    for d in ([env] if env else []) + [PACKAGED, REPO]:
        if d and os.path.isfile(os.path.join(d, 'REGISTRY.csv')):
            return d
    raise FileNotFoundError('frozen cutoff files not found (looked in DIPLO_CALIBRATION, '
                            f'{PACKAGED} and {REPO}); reinstall the toolkit or set DIPLO_CALIBRATION')


CAL_DIR = cal_dir()


def cal_path(name):
    """Full path of one cutoff file, e.g. cal_path('deep_tests_v6.yaml')."""
    return os.path.join(CAL_DIR, name)
