"""What a fresh install must have: the frozen cutoffs, the version, both commands, TRICERATOPS 1.1."""
import importlib.metadata as md
import os

from transit import __version__, paths


def test_calibration_ships_inside_the_package():
    assert os.path.isdir(paths.CAL_DIR)
    assert any(f.endswith('.yaml') for f in os.listdir(paths.CAL_DIR))


def test_version_matches_the_installed_package():
    from packaging.version import Version      # '0.1.0-rc3' in the source is '0.1.0rc3' to pip (PEP 440)
    assert Version(md.version('diplo')) == Version(__version__)


def test_both_commands_are_installed():
    names = {e.name for e in md.entry_points(group='console_scripts') if e.value.startswith('transit.')}
    assert {'diplo', 'diplo-setup'} <= names


def test_triceratops_is_1_1_or_newer():
    major, minor = (int(x) for x in md.version('triceratops').split('.')[:2])
    assert (major, minor) >= (1, 1), 'TRICERATOPS 1.0.x uses TRILEGAL, whose certificate fails'


def test_compiled_parts_import_with_numpy_2():
    import numpy, batman, numba  # noqa: F401  (batman built against numpy 1 fails here: Derek's Intel Mac, 28 Nov)
    assert int(numpy.__version__.split('.')[0]) >= 2


def test_diplo_setup_patch_is_safe_to_run_again(tmp_path):
    """Running diplo-setup twice must not edit the same line twice (it once wrote
    `trapezoid as trapezoid as trapz`, which stopped TRICERATOPS importing); it also repairs that."""
    from transit.fix_pytransit import patch
    f = tmp_path / 'ldmodel.py'
    f.write_text('from numpy import linspace, trapz, sqrt, int\n')
    patch(str(tmp_path))
    once = f.read_text()
    assert once == 'from numpy import linspace, trapezoid as trapz, sqrt\n'
    assert patch(str(tmp_path))[0] == 0 and f.read_text() == once
    f.write_text('from numpy import linspace, trapezoid as trapezoid as trapz, sqrt\n')
    patch(str(tmp_path))
    assert f.read_text() == once
