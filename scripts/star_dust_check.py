# Old (deep_tests_v10, dust ignored) vs new (deep_tests_v12, dust-corrected) DIPLO star radius against the published
# host radius of 200 confirmed planets (NASA Exoplanet Archive pscomppars: TIC id, beyond 150 pc, 4500-7500 K,
# radius with an error; random sample, seed 20261206). Results: docs/star_dust/sample_a_sizes.csv; summary docs/STAR_DUST.md.
# Get ps.csv first (in the current folder):
#   curl "https://exoplanetarchive.ipac.caltech.edu/TAP/sync?query=select+distinct+tic_id,hostname,st_rad,st_raderr1,st_raderr2,st_teff,sy_dist,disc_facility+from+pscomppars+where+tic_id+is+not+null+and+sy_dist>150+and+st_rad+is+not+null+and+st_teff>4500+and+st_teff<7500+and+st_raderr1+is+not+null&format=csv" -o ps.csv
#   touch val.jsonl; python scripts/star_dust_check.py
import os
from transit.paths import CAL_DIR
import csv, json, random, yaml, threading
from concurrent.futures import ThreadPoolExecutor
from transit import data, star
D = yaml.safe_load(open(os.path.join(CAL_DIR, 'deep_tests_v12.yaml')))['star_dust']
rows = list(csv.DictReader(open('ps.csv')))
seen = {}
for r in rows: seen.setdefault(r['tic_id'], r)
rows = sorted(seen.values(), key=lambda r: r['tic_id'])
random.Random(20261206).shuffle(rows)
done = {json.loads(l)['tic'] for l in open('val.jsonl')}
lock = threading.Lock(); out = open('val.jsonl', 'a')
def one(r):
    tic = int(r['tic_id'].split()[1])
    if tic in done: return
    e1 = float(r['st_raderr1']); e2 = float(r['st_raderr2']) if r['st_raderr2'] else -e1
    rec = dict(tic=tic, host=r['hostname'], R_pub=float(r['st_rad']), R_pub_e=0.5*(e1-e2), dist=float(r['sy_dist']))
    try:
        st = data.star(tic)
        o = star.measure(st); n = star.measure(st, dust=D)
        rec.update(ebv=st.get('ebv'), old=o and [o['R'], o['R_e'], o['method'][:4]], new=n and [n['R'], n['R_e']], gaia=bool(st.get('gaia')), gerr=st.get('gaia_error'))
    except Exception as e:
        rec['error'] = f'{type(e).__name__}: {e}'[:200]
    with lock:
        out.write(json.dumps(rec, default=float) + '\n'); out.flush()
with ThreadPoolExecutor(8) as ex: list(ex.map(one, rows[:200]))
