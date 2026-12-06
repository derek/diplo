# re-measure samples A and B with the current deep_tests_v12 (colour check), from cached TIC/Gaia rows
import json, sys, yaml, os
from transit import data, star
from transit.paths import CAL_DIR
D = yaml.safe_load(open(os.path.join(CAL_DIR, 'deep_tests_v12.yaml')))['star_dust']
for src, dst in (('/tmp/val/val.jsonl', '/tmp/val/val12.jsonl'), ('/tmp/val2/val.jsonl', '/tmp/val2/val12.jsonl')):
    out = open(dst, 'w')
    for l in open(src):
        r = json.loads(l)
        if r.get('old'):
            st = data.star(r['tic']); n = star.measure(st, dust=D)
            r['new'] = n and [n['R'], n['R_e']]; r['check'] = star._dust_trusted(st, D)[1] if r.get('ebv') == r.get('ebv') else ''
            r['bp_rp'] = (st.get('gaia') or {}).get('bp_rp'); r['teff'] = st.get('teff')
        out.write(json.dumps(r, default=float) + '\n')
