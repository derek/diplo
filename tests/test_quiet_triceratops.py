"""The Gaia archive's status page (a whole HTML page during maintenance) must not reach the terminal: astroquery
prints it when astroquery.gaia is first imported, which happens inside the TRICERATOPS step (Derek's Mac,
29 Nov 2026). Display only: the outage is still read from the tool's log and makes the score not measured."""
import sys
import types

from transit import vetters
from transit.outcome import UNMEASURED


def test_triceratops_step_prints_nothing_when_the_archive_page_is_printed(monkeypatch, capsys):
    monkeypatch.setattr(vetters, '_patch_triceratops', lambda: print('"en">\nArchive down for maintenance'))
    fake = types.ModuleType('triceratops.triceratops')

    def target(**kw):
        print('Archive down for maintenance')
        raise RuntimeError('no Gaia')
    fake.target = target
    monkeypatch.setitem(sys.modules, 'triceratops', types.ModuleType('triceratops'))
    monkeypatch.setitem(sys.modules, 'triceratops.triceratops', fake)
    c = vetters.triceratops(1, [1], [0.0], [1.0], 1e-3, 5.0, 1e-3, n_runs=1)
    assert capsys.readouterr().out == ''
    assert c.outcome == UNMEASURED and 'down' in c.reason
