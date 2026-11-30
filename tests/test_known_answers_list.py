"""tests/data/known_answers.csv, the release check's ten stars, stays well formed (the release job reads it)."""
import csv
import os

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
TIERS = {'Strong candidate', 'Vetted', 'Weak candidate', 'Unconfirmed signal', 'Ruled out', 'not found'}
KINDS = {'must_pass', 'known_miss', 'by_design', 'no_planet'}


def test_known_answers_are_well_formed():
    rows = list(csv.DictReader(open(os.path.join(HERE, 'data', 'known_answers.csv'))))
    assert len(rows) == 10
    for r in rows:
        assert r['kind'] in KINDS and r['expect'] in TIERS and r['why'], r
        assert r['tic'].isdigit()
        if r['kind'] == 'must_pass':
            assert r['expect'] in ('Strong candidate', 'Vetted', 'Weak candidate'), r
    wf = os.path.join(HERE, '..', '.github', 'workflows', 'tests.yml')
    if os.path.exists(wf):                    # the install checks copy only tests/
        job = yaml.safe_load(open(wf))['jobs']['known-answers']
        assert job['strategy']['matrix']['row'] == list(range(len(rows)))
