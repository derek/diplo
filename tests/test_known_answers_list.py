"""tests/data/known_answers.csv, the release check's fifteen stars, stays well formed (the release job reads it)."""
import csv
import os

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
TIERS = {'Strong candidate', 'Vetted', 'Weak candidate', 'Unconfirmed signal', 'Ruled out', 'not found'}
# must_catch / fp_known_miss (Derek, 6 Dec 2026): false positives confirmed by NASA's TESS follow-up team (TFOPWG), so a
# known answer that is "not a planet" no longer rests only on the project's own calls.
KINDS = {'must_pass', 'known_miss', 'by_design', 'no_planet', 'must_catch', 'fp_known_miss'}


def test_known_answers_are_well_formed():
    rows = list(csv.DictReader(open(os.path.join(HERE, 'data', 'known_answers.csv'))))
    assert len(rows) == 15
    for r in rows:
        assert r['kind'] in KINDS and r['expect'] in TIERS and r['why'], r
        assert r['tic'].isdigit()
        if r['kind'] == 'must_pass':
            assert r['expect'] in ('Strong candidate', 'Vetted', 'Weak candidate'), r
        if r['kind'] == 'must_catch':
            assert r['expect'] == 'Ruled out', r
    assert sum(r['kind'] in ('must_catch', 'fp_known_miss') for r in rows) >= 4    # professionally confirmed false positives
    wf = os.path.join(HERE, '..', '.github', 'workflows', 'tests.yml')
    if os.path.exists(wf):                    # the install checks copy only tests/
        job = yaml.safe_load(open(wf))['jobs']['known-answers']
        assert job['strategy']['matrix']['row'] == list(range(len(rows)))
