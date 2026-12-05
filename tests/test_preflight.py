"""Every run first checks, in about a second and without the internet, that this computer has what the config
needs, and stops before downloading anything if not (Derek, 30 Nov 2026). go-red: each missing piece stops a run
whose config needs it, and doesn't stop one whose config doesn't."""
import pytest

from transit import cli, config, selftest
from transit.outcome import PASS, FAIL


def fails(cfg):
    return [t for oc, t in selftest.preflight(cfg) if oc == FAIL]


@pytest.fixture
def ok(monkeypatch):
    monkeypatch.setattr(selftest, '_version', lambda dist: '1.0')            # every package present
    monkeypatch.setattr(selftest, '_folders', lambda *a, **k: [(PASS, 'folders')])
    import transit.fix_pytransit as fp
    monkeypatch.setattr(fp, 'patch', lambda write=True: (0, '/x'))          # diplo-setup has been run
    import importlib.util
    real = importlib.util.find_spec
    monkeypatch.setattr(importlib.util, 'find_spec', lambda name, *a: object() if name == 'triceratops' else real(name, *a))
    return monkeypatch


def test_nothing_missing_nothing_stops(ok):
    assert fails(config.load('full')) == []
    assert any('config full@6' in t for _, t in selftest.preflight(config.load('full')))


def test_diplo_setup_not_run_stops_a_full_run_but_not_a_quick_one(ok):
    import transit.fix_pytransit as fp
    ok.setattr(fp, 'patch', lambda write=True: (3, '/x'))
    assert any('diplo-setup' in t for t in fails(config.load('full')))
    assert fails(config.load('quick')) == []                                 # quick does not run TRICERATOPS


def test_no_leo_vetter_stops_a_run_with_deep_tests(ok):
    ok.setattr(selftest, '_version', lambda dist: None if 'leo' in dist else '1.0')
    assert any('LEO-Vetter' in t for t in fails(config.load('quick')))


def test_an_unwritable_download_folder_stops_a_run(ok):
    ok.setattr(selftest, '_folders', lambda *a, **k: [(FAIL, 'download folder cannot be written')])
    assert fails(config.load('quick')) == ['download folder cannot be written']


def test_a_run_stops_before_downloading(ok, capsys):
    ok.setattr(selftest, '_folders', lambda *a, **k: [(FAIL, 'download folder cannot be written')])
    called = []
    ok.setattr(cli, 'run', lambda *a, **k: called.append(1))
    assert cli.main(['TIC1', '--config', 'quick', '--quiet']) == 2
    assert not called and 'Nothing was downloaded' in capsys.readouterr().err


def test_check_is_a_command_and_the_old_option_is_gone(ok):
    ok.setattr(selftest, 'run', lambda config=None, **k: 0 if config.name == 'quick' else 9)
    assert cli.main(['check', '--config', 'quick']) == 0
    with pytest.raises(SystemExit):
        cli.parse_args(['--check'])
