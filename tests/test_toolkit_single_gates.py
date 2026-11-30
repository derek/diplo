"""Single-dip gates (tools/transit/sgates.py, calibration/single_transit_gates_v2.yaml).

go-red: each gate stops a clean dip broken in exactly its way; fail-closed: missing inputs never
pass; canaries: switching any gate off lets at least one broken case through.
"""
import copy, math
import pytest
from transit import sgates
from transit.outcome import first_failure, all_pass

CAL = sgates.load(2)
GOOD_M = dict(ok=True, cov_in=1.0, cov_L=1.0, cov_R=1.0, edge_d=3.0, n_badflag=0, bkg_z=0.5, cen_z=1.0,
              asym_z=0.5, flare_n=0, var_ratio=1.1, dep_z=20.0, depth=0.004)
GOOD_EV = (2000.0, 6.0, 0.004, 80.0, 30)
STAR = dict(rad=1.0, mass=1.0)
KNOWN = dict(host=False, tce_epoch=False)
AST = ('OK_C57', [])
BREAK = {   # gate -> (metric changes, event, cm_p, known, asteroid)
    'K0': ({}, GOOD_EV, 0.5, dict(host=True, tce_epoch=False), AST),
    'K1': ({}, GOOD_EV, 0.5, dict(host=False, tce_epoch=True), AST),
    'C0': (dict(ok=False), GOOD_EV, 0.5, KNOWN, AST),
    'C1': ({}, GOOD_EV, 0.001, KNOWN, AST),
    'C2': (dict(cov_L=0.4), GOOD_EV, 0.5, KNOWN, AST),
    'C3': (dict(edge_d=0.2), GOOD_EV, 0.5, KNOWN, AST),
    'C4': (dict(n_badflag=3), GOOD_EV, 0.5, KNOWN, AST),
    'C5': (dict(bkg_z=-6.0), GOOD_EV, 0.5, KNOWN, AST),
    'C6': (dict(cen_z=9.0), GOOD_EV, 0.5, KNOWN, AST),
    'C7': (dict(asym_z=5.0), GOOD_EV, 0.5, KNOWN, AST),
    'C8': (dict(flare_n=1), GOOD_EV, 0.5, KNOWN, AST),
    'C10': (dict(var_ratio=4.0), GOOD_EV, 0.5, KNOWN, AST),
    'C9': (dict(dep_z=3.0), GOOD_EV, 0.5, KNOWN, AST),
    'P1': (dict(depth=0.2), GOOD_EV, 0.5, KNOWN, AST),
    'P2': ({}, (2000.0, 60.0, 0.004, 80.0, 30), 0.5, KNOWN, AST),
    'A1': ({}, GOOD_EV, 0.5, KNOWN, ('OK_C57', [('Pales', 12.5, 117.0)])),
    'SES': ({}, (2000.0, 6.0, 0.004, 10.0, 30), 0.5, KNOWN, AST),
}


def run(gid, disabled=()):
    mod, ev, p, kn, ast = BREAK[gid]
    m = copy.deepcopy(GOOD_M); m.update(mod)
    return sgates.evaluate(m, ev, STAR, p, kn, ast, CAL, disabled)


def test_every_gate_is_tested():
    assert {g['id'] for g in CAL['gates']} == set(BREAK)


def test_clean_dip_passes():
    assert all_pass(sgates.evaluate(GOOD_M, GOOD_EV, STAR, 0.5, KNOWN, AST, CAL))


@pytest.mark.parametrize('gid', sorted(BREAK))
def test_gate_goes_red(gid):
    f = first_failure(run(gid))
    want = 'unmeasured' if gid == 'C0' else 'fail'     # C0 = "no data at the event": unmeasured by definition
    assert f is not None and f.test == gid and f.outcome == want, (gid, f)


EMPTY = [('dep_z', math.nan), ('var_ratio', None), ('cov_in', None), ('flare_n', -1), ('bkg_z', 'n/a'),
         ('edge_d', math.inf), ('ok', None)]


@pytest.mark.parametrize('key,val', EMPTY)
def test_missing_metric_never_passes(key, val):
    m = dict(GOOD_M); m[key] = val
    r = sgates.evaluate(m, GOOD_EV, STAR, 0.5, KNOWN, AST, CAL)
    assert not all_pass(r) and first_failure(r).outcome == 'unmeasured'


def test_outages_are_unmeasured_not_pass():
    for kn, cm, ast, st in [(dict(host=None, tce_epoch=False), 0.5, AST, STAR),       # TOI list down
                            (dict(host=False, tce_epoch=None), 0.5, AST, STAR),       # TCE list down
                            (KNOWN, math.nan, AST, STAR),                              # camera table missing
                            (KNOWN, 0.5, ('UNMEASURED', None), STAR),                  # SkyBoT down
                            (KNOWN, 0.5, None, STAR),                                  # SkyBoT not queried
                            (KNOWN, 0.5, AST, dict(rad=math.nan, mass=1.0))]:          # no star radius
        r = sgates.evaluate(GOOD_M, GOOD_EV, st, cm, kn, ast, CAL)
        assert first_failure(r).outcome == 'unmeasured', (kn, cm, ast, st)
    assert not all_pass(sgates.evaluate({}, GOOD_EV, {}, None, {}, None, CAL))


def test_mutation_canaries():
    for g in CAL['gates']:
        assert run(g['id'], disabled={g['id']}) and all_pass(run(g['id'], disabled={g['id']})), \
            f"switching off {g['id']} did not let its broken case through: the test can't see this rule"


def test_ses_cutoff_depends_on_duration_class():
    short = (2000.0, 3.0, 0.004, 20.0, 30); long_ = (2000.0, 6.0, 0.004, 20.0, 30)
    assert first_failure(sgates.evaluate(GOOD_M, short, STAR, 0.5, KNOWN, AST, CAL)).test == 'SES'
    assert all_pass(sgates.evaluate(GOOD_M, long_, STAR, 0.5, KNOWN, AST, CAL))
    nodur = (2000.0, None, 0.004, 80.0, 30)
    assert not all_pass(sgates.evaluate(GOOD_M, nodur, STAR, 0.5, KNOWN, AST, CAL))
