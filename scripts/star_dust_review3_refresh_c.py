# sample C fits: refresh each saved star record with the TIC TeffFlag and Gaia GSP-Phot columns (cached rows)
import json, glob
from transit import data
for f in glob.glob('/tmp/val4/fit_*.jsonl'):
    out = open(f.replace('/tmp/val4/', '/tmp/val4b/'), 'w')
    for l in open(f):
        r = json.loads(l)
        if r.get('st'):
            new = data.star(r['tic'])
            r['st']['teff_src'] = new.get('teff_src')
            for k, v in (new.get('gaia') or {}).items():
                if 'gspphot' in k: r['st'].setdefault('gaia', {})[k] = v
        out.write(json.dumps(r, default=float) + '\n')
