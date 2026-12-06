# samples A and B under the new check; injection of +0.3 E(B-V) into the TIC value of colour-temperature stars
import json, os, yaml, copy, numpy as np
from transit import data, star
from transit.paths import CAL_DIR
D = yaml.safe_load(open(os.path.join(CAL_DIR, 'deep_tests_v12.yaml')))['star_dust']
out = []
for f, smp in (('/tmp/val/val12.jsonl', 'A'), ('/tmp/val2/val12.jsonl', 'B')):
    for l in open(f):
        r = json.loads(l)
        if not r.get('old'): continue
        st = data.star(r['tic'])
        n = star.measure(st, dust=D)
        chk = star._dust_trusted(st, D) if st.get('ebv') == st.get('ebv') else (None, '')
        inj = None
        if str(st.get('teff_src')).lower() != 'spect' and st.get('ebv') == st.get('ebv'):
            s2 = copy.deepcopy(st); s2['ebv'] = st['ebv'] + 0.3
            inj = star._dust_trusted(s2, D)[0]
        out.append(dict(tic=r['tic'], host=r['host'], sample=smp, flag=st.get('teff_src'), dist=r['dist'], ebv=st.get('ebv'),
                        R_pub=r['R_pub'], R_pub_e=r['R_pub_e'], old=r['old'][:2], prev=r.get('new'), new=n and [n['R'], n['R_e']],
                        trusted=chk[0], check=chk[1], inj=inj))
json.dump(out, open('/tmp/rv/recheck.json', 'w'), default=float)
