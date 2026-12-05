"""Test-wide settings. TRICERATOPS runs one after another and its star setup is not saved during the tests: the fake
tools the tests install count their calls in this process and must not land in the shared cache. The tests of those
two speed-ups (test_triceratops_speed.py) switch them on themselves."""
import pytest


@pytest.fixture(autouse=True)
def _triceratops_in_process(monkeypatch):
    monkeypatch.setenv('DIPLO_TRICERATOPS_WORKERS', '1')
    monkeypatch.setenv('DIPLO_TRICERATOPS_SETUP_CACHE', '0')
