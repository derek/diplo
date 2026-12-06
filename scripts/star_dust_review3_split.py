# split samples A and B by where the TIC temperature came from; colour-check sigma spread; GSP-Phot dust vs TIC
import json, re, sys, collections, numpy as np
from transit import data
lc = data.lc
rows = []
for f in ('/tmp/val/val12.jsonl', '/tmp/val2/val12.jsonl'):
    for l in open(f):
        r = json.loads(l)
        if not r.get('old'): continue
        t = dict(lc.tic_info(r['tic'])); g = lc.gaia_for_tic(r['tic']); g = dict(g) if g is not None else {}
        m = re.search(r'\(([\d.]+) sigma\)', r.get('check') or '')
        e = g.get('ebpminrp_gspphot')
        rows.append(dict(tic=r['tic'], host=r['host'], flag=t.get('TeffFlag'), ebv=t.get('ebv'), sig=float(m.group(1)) if m else None,
                         gsp=(float(e)/1.339 if e is not None else None),
                         gsp_lo=g.get('ebpminrp_gspphot_lower'), gsp_hi=g.get('ebpminrp_gspphot_upper'),
                         R_pub=r['R_pub'], new=r.get('new'), old=r['old'], src=f[5:9], dist=r['dist']))
json.dump(rows, open('/tmp/rv/flagsplit.json', 'w'), default=float)
by = collections.defaultdict(list)
for r in rows: by[r['flag']].append(r)
for k, v in by.items():
    s = np.array([r['sig'] for r in v if r['sig'] is not None])
    print(k, len(v), 'with sigma', len(s), 'frac<0.4', np.mean(s < 0.4).round(2) if len(s) else '-', 'rms', np.sqrt(np.mean(s**2)).round(2) if len(s) else '-')
