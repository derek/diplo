#!/usr/bin/env python3
"""How many Kepler planets could carry a findable moon? Counts them from the NASA Exoplanet Archive (cumulative KOI table
joined to the DR25 stellar table) and writes docs/moons/kepler_targets.csv.

    python scripts/count_moon_targets.py [--out docs/moons] [--from-file koi.csv]

A planet counts when it is a confirmed planet or a candidate (never a false positive), has period >= PERIOD days, radius
>= RADIUS Earth radii, at least 4 transits listed by the archive (blank = not measured, listed separately, never counted),
and a star whose 6-hour noise is at most NOISE ppm (the archive's DR25 `rrmscdpp06p0`, the best quiet-star measure in
one table; starspot activity itself is not in it). Run with the thresholds in the table below; none is tuned to a result.
The archive is the only source of this table; if it does not answer, pass a saved copy with --from-file (say which was used).
"""
import argparse, csv, hashlib, io, os, sys, time

import pandas as pd
import requests

TAP = 'https://exoplanetarchive.ipac.caltech.edu/TAP/sync'
QUERY = ("select c.kepid,c.kepoi_name,c.kepler_name,c.koi_disposition,c.koi_period,c.koi_prad,c.koi_depth,c.koi_duration,"
         "c.koi_num_transits,c.koi_count,c.koi_model_snr,c.koi_kepmag,c.koi_srad,c.koi_steff,s.rrmscdpp06p0 "
         "from cumulative c left join keplerstellar s on c.kepid=s.kepid and s.st_delivname='q1_q17_dr25_stellar' "
         "where c.koi_disposition!='FALSE POSITIVE' and c.koi_period>=50")


def fetch():
    last = None
    for k in range(4):
        try:
            r = requests.get(TAP, params=dict(query=QUERY, format='csv'), timeout=120)
            r.raise_for_status()
            return r.text
        except Exception as e:                      # retry, then say so: an outage is "not measured", never zero
            last = e
            time.sleep(3 * (k + 1))
    raise SystemExit('NASA Exoplanet Archive did not answer (%r). Pass --from-file with a saved copy.' % (last,))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'docs', 'moons'))
    ap.add_argument('--from-file')
    a = ap.parse_args()
    text = open(a.from_file).read() if a.from_file else fetch()
    d = pd.read_csv(io.StringIO(text))
    src = 'saved file ' + a.from_file if a.from_file else 'NASA Exoplanet Archive TAP, fetched %s UTC' % time.strftime('%Y-%m-%d %H:%M', time.gmtime())
    print('source:', src, ' rows', len(d), ' sha256', hashlib.sha256(text.encode()).hexdigest()[:16])
    d = d.drop_duplicates('kepoi_name')
    out = []
    for period in (50, 100, 150):
        for radius in (3.5, 6.0):
            base = d[(d.koi_period >= period) & (d.koi_prad >= radius) & (d.koi_prad < 30)]
            unknown = int(base.koi_num_transits.isna().sum())
            base = base[base.koi_num_transits >= 4]
            for noise in (60, 100, 150, 1e9):
                x = base[base.rrmscdpp06p0 <= noise]
                out.append(dict(min_period_d=period, min_radius_re=radius, max_noise_ppm=('any' if noise > 1e8 else int(noise)),
                                planets=len(x), confirmed=int((x.koi_disposition == 'CONFIRMED').sum()),
                                alone_in_system=int((x.koi_count == 1).sum()), transits_not_listed=unknown))
    os.makedirs(a.out, exist_ok=True)
    pd.DataFrame(out).to_csv(os.path.join(a.out, 'kepler_target_count.csv'), index=False)
    pick = d[(d.koi_period >= 100) & (d.koi_prad >= 3.5) & (d.koi_prad < 30) & (d.koi_num_transits >= 4) & (d.rrmscdpp06p0 <= 100)]
    pick.sort_values('koi_model_snr', ascending=False).to_csv(os.path.join(a.out, 'kepler_targets_p100_r3.5_n100.csv'), index=False)
    print(pd.DataFrame(out).to_string(index=False))
    open(os.path.join(a.out, 'kepler_target_count.source.txt'), 'w').write(src + '\n')


if __name__ == '__main__':
    main()
