"""Is this signal already known? TOI, CTOI, NASA SPOC TCE (2-minute lists and full-frame reports) and
extra-catalogue cross-match.

Periodic signals: match at every period ratio n/m with n, m <= 10 (tools/gates.period_match), because
the search often locks on to 2-5x or 1/2-1/5 of the true period. Single dips: is the star a TOI/CTOI
host, and does any SPOC TCE of the star predict a transit within 0.3 d of the dip?

An unavailable list gives None (-> the gate is unmeasured), never an empty list (which would pass).
Every answer carries the lists' fetched_utc so a novelty claim can quote it.

Extra catalogues (EXTRA_LISTS) are published candidate lists that are not (yet) on ExoFOP, such as the
T16 Planet Hunt (Roth et al. 2026, ApJS 284, 19: 11,143 periodic + 411 single-dip candidates, of which
only 19 were CTOIs on 2026-11-26), and NASA's confirmed planets (Exoplanet Archive pscomppars), which
include planets from other surveys on stars that are not TOI hosts. Each entry is (name, loader). A loader takes no arguments and returns
a DataFrame with columns tic (int), period (float days, NaN for a single dip), t0 (float BTJD or NaN) and
label (str), with attrs['fetched_utc']; it raises if the list can't be had. Their periods join
known_periods, their labels join names, and a listed star counts as a known host. If any loader fails,
known_periods and host are None (unmeasured), never [].
"""
import datetime, os
import numpy as np

from . import data as _data

_CACHE = {}

T16_FILES = {      # Harvard Dataverse doi:10.7910/DVN/CWEUGW, file ids of the two candidate tables
    'periodic': 13605255,     # candidate_table.tab (TICID, P_med, Tc_med in BTJD, ...)
    'single': 13605256,       # singleTransit_candidate_table.tab (TICID, Tc in BTJD, ...)
}
T16_URL = 'https://dataverse.harvard.edu/api/access/datafile/%d'
T16_MAX_AGE_DAYS = 365       # a published, fixed catalogue: refresh yearly in case of an erratum


def _t16_raw(kind):
    """One T16 table as a DataFrame, cached in the shared cache under lists/t16_roth2026/."""
    import io
    import pandas as pd
    lc = _data.lc
    d = lc._p('lists', 't16_roth2026')
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, kind + '.tsv')
    if not (os.path.exists(path) and lc._age_days(path) <= T16_MAX_AGE_DAYS):
        try:
            b = lc._http(T16_URL % T16_FILES[kind], allow_404=False)
            df = pd.read_csv(io.BytesIO(b), sep='\t')
            if 'TICID' not in df.columns or len(df) < 100:
                raise ValueError('T16 %s table looks wrong (%d rows, columns %s)' % (kind, len(df), list(df.columns)[:5]))
            lc._atomic_write(path, b)
        except Exception:
            if not os.path.exists(path):
                raise
            print('known: T16 %s download failed; using cached copy' % kind)
    df = pd.read_csv(path, sep='\t')
    df.attrs['fetched_utc'] = _mtime_utc(path)
    return df


def load_t16():
    """T16 Planet Hunt candidates in the EXTRA_LISTS shape."""
    import pandas as pd
    a, b = _t16_raw('periodic'), _t16_raw('single')
    pa = pd.to_numeric(a['P_med'], errors='coerce')
    per = pd.DataFrame({'tic': a['TICID'].astype(int), 'period': pa,
                        't0': pd.to_numeric(a['Tc_med'], errors='coerce'),
                        'label': ['T16 Roth+2026 P=%.5g' % x for x in pa]})
    sgl = pd.DataFrame({'tic': b['TICID'].astype(int), 'period': np.nan,
                        't0': pd.to_numeric(b['Tc'], errors='coerce'),
                        'label': ['T16 Roth+2026 single dip t=%.2f' % x for x in pd.to_numeric(b['Tc'], errors='coerce')]})
    out = pd.concat([per, sgl], ignore_index=True)
    out.attrs['fetched_utc'] = min(a.attrs['fetched_utc'], b.attrs['fetched_utc'])
    return out


NASA_PS_URL = 'https://exoplanetarchive.ipac.caltech.edu/TAP/sync'
NASA_PS_QUERY = 'select tic_id, hostname, pl_orbper, pl_tranmid, disc_facility from pscomppars'
NASA_PS_MIN_ROWS = 4000      # ~6,000 confirmed planets have TIC ids; far fewer means a broken download


def load_nasa_ps():
    """NASA Exoplanet Archive confirmed planets (pscomppars) in the EXTRA_LISTS shape, refreshed daily."""
    import pandas as pd
    df = _data.lc._dated_list('nasa_pscomppars', NASA_PS_URL, 1.0, params={'query': NASA_PS_QUERY, 'format': 'csv'})
    need = {'tic_id', 'pl_orbper', 'pl_tranmid'}
    if len(df) < NASA_PS_MIN_ROWS or not need <= set(df.columns):
        raise ValueError('NASA pscomppars looks wrong (%d rows, columns %s)' % (len(df), list(df.columns)[:6]))
    tic = pd.to_numeric(df['tic_id'].astype(str).str.replace('TIC', '', regex=False).str.strip(), errors='coerce')
    keep = tic.notna()
    d = df[keep]
    P = pd.to_numeric(d['pl_orbper'], errors='coerce')
    tm = pd.to_numeric(d['pl_tranmid'], errors='coerce')
    out = pd.DataFrame({'tic': tic[keep].astype(int).values, 'period': P.values,
                        't0': (tm - 2457000.0).values,
                        'label': ['NASA confirmed planet of %s P=%.5g' % (h, p) for h, p in zip(d['hostname'], P)]})
    out.attrs['fetched_utc'] = df.attrs.get('fetched_utc', '')
    return out


EXTRA_LISTS = [('t16', load_t16), ('nasa_ps', load_nasa_ps)]


def _mtime_utc(path):
    try:
        return datetime.datetime.fromtimestamp(os.path.getmtime(path), datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    except OSError:
        return ''


def lists():
    """(toi, ctoi, tce) DataFrames, loaded once per process. Any that fails is None."""
    if 'lists' in _CACHE:
        return _CACHE['lists']
    lc = _data.lc
    out = []
    for f in (lc.toi_table, lc.ctoi_table, lc.tce_tables):
        try:
            out.append(f())
        except Exception:
            out.append(None)
    toi, ctoi, tce = out
    if tce is not None and not tce.attrs.get('fetched_utc'):
        tce.attrs['fetched_utc'] = 'file date ' + _mtime_utc(lc._p('lists', 'spoc_tce_key.parquet'))
    _CACHE['lists'] = (toi, ctoi, tce)
    return _CACHE['lists']


def extra_lists():
    """{name: DataFrame or None} for EXTRA_LISTS, loaded once per process. A failed loader gives None."""
    if 'extra' in _CACHE:
        return _CACHE['extra']
    extra = {}
    for name, loader in EXTRA_LISTS:
        try:
            extra[name] = loader()
        except Exception as ex:
            print('known: extra list %s unavailable (%s)' % (name, str(ex)[:120]))
            extra[name] = None
    _CACHE['extra'] = extra
    return extra


def fetched():
    toi, ctoi, tce = lists()
    pairs = [('toi', toi), ('ctoi', ctoi), ('tce', tce)] + list(extra_lists().items())
    return {k: (v.attrs.get('fetched_utc', '') if v is not None else 'UNAVAILABLE') for k, v in pairs}


def for_star(tic):
    """dict(known_periods, tce_periods, tce_epochs, host, names); None entries mean 'list unavailable'."""
    tic = int(tic)
    toi, ctoi, tce = lists()
    out = dict(fetched=fetched())
    if toi is None or ctoi is None:
        out.update(known_periods=None, host=None, names=None)
    else:
        a = toi[toi['TIC ID'] == tic]; b = ctoi[ctoi['TIC ID'] == tic]
        P = [float(x) for x in list(a['Period (days)']) + list(b['Period (days)']) if x == x and x is not None]
        out['known_periods'] = P
        out['host'] = bool(len(a) or len(b))
        out['names'] = [f'TOI {x}' for x in a['TOI']] + [f'CTOI {x}' for x in b['CTOI']]
        for name, df in extra_lists().items():
            if df is None:                  # fail closed: one missing list makes the answer unmeasured
                out.update(known_periods=None, host=None, names=None)
                break
            e = df[df['tic'] == tic]
            out['known_periods'] += [float(x) for x in e['period'] if x == x]
            out['host'] = out['host'] or bool(len(e))
            out['names'] += list(e['label'])
    if tce is None:
        out.update(tce_periods=None, tce_epochs=None)
    else:
        c = tce[tce['ticid'] == tic]
        out['tce_periods'] = sorted(float(p) for p in c['tce_period'].dropna())
        out['tce_epochs'] = [(float(p), float(t0)) for p, t0 in zip(c['tce_period'], c['tce_time0bt']) if p == p and t0 == t0]
        out['tce_dicco_msky'] = [float(x) for x in c['tce_dicco_msky'].dropna()]
    return out


# ----------------------------------------------------------------------------
# TESS-SPOC full-frame-image detections. The bulk TCE lists above cover 2-minute targets only. Since 2021 the
# same pipeline also searches full-frame targets (all stars within 100 pc, or T <= 13.5, or H <= 10) and files
# each detection as a "Data Validation" product at MAST (HLSP tess-spoc), one per star and search, not in any
# list. TIC 38699429.01 was there (Sectors 56-69, made Sept 2024) while our paper said no TCE existed.
MAST_INVOKE = 'https://mast.stsci.edu/api/v0/invoke'
MAST_FILE = 'https://mast.stsci.edu/api/v0.1/Download/file'
FFI_TCE_MAX_AGE_DAYS = 30          # new multi-sector searches appear a few times a year
FFI_TCE_CHUNK = 5                  # stars per MAST query: 3 took 4-30 s, 22 at once came back 'Request failed'


def _mast_invoke(service, params):
    import json
    lc = _data.lc
    req = dict(service=service, format='json', params=params, pagesize=20000, page=1)
    b = lc._http(MAST_INVOKE, method='POST', data={'request': json.dumps(req)}, allow_404=False, timeout=300)
    j = json.loads(b)
    if j.get('status') != 'COMPLETE' or 'data' not in j:
        raise lc.FetchError('MAST %s: %s' % (service, str(j.get('msg') or j.get('status'))[:200]))
    return j['data']


def parse_dv_xml(b):
    """[dict(period, t0 (BTJD), mes, n_transits, depth_ppm, eb_flag)] from a SPOC DV results XML."""
    import xml.etree.ElementTree as ET
    root = ET.fromstring(b)
    name = lambda el: el.tag.split('}')[-1]
    out = []
    for pr in root.iter():
        if name(pr) != 'planetResults':
            continue
        pc = next((el for el in pr.iter() if name(el) == 'planetCandidate'), None)
        if pc is None:
            continue
        depth = None
        for fit in pr.iter():
            if name(fit) == 'allTransitsFit':
                for mp in fit.iter():
                    if name(mp) == 'modelParameter' and mp.attrib.get('name') == 'transitDepthPpm':
                        depth = float(mp.attrib['value'])
        out.append(dict(period=float(pc.attrib['orbitalPeriodInDays']), t0=float(pc.attrib['epochTjd']),
                        mes=float(pc.attrib['maxMultipleEventSigma']), n_transits=int(float(pc.attrib['observedTransitCount'])),
                        depth_ppm=depth, eb_flag=pc.attrib.get('suspectedEclipsingBinary') == 'true'))
    return out


def _ffi_chunk(ids):
    """{tic: row} for a batch of stars: every TESS-SPOC DV product MAST holds, with its TCEs. Raises on outage."""
    lc = _data.lc
    rows = _mast_invoke('Mast.Caom.Filtered', dict(
        columns='obsid,obs_id,target_name,dataURL',
        filters=[dict(paramName='provenance_name', values=['TESS-SPOC']),
                 dict(paramName='target_name', values=[str(int(i)) for i in ids])]))
    out = {str(int(i)): dict(products=[]) for i in ids}
    for r in rows:
        oid, url = str(r.get('obs_id') or ''), str(r.get('dataURL') or '')
        if not oid.endswith('_dvt') or str(r.get('target_name')) not in out:
            continue
        xml_uri = url.replace('_dvt.fits', '_dvr.xml')
        if not xml_uri.endswith('_dvr.xml'):
            raise lc.FetchError('unexpected DV product name ' + url[:120])
        b = lc._http(MAST_FILE, params={'uri': xml_uri}, allow_404=False)
        out[str(r['target_name'])]['products'].append(dict(obs_id=oid, uri=xml_uri, tces=parse_dv_xml(b)))
    return out


def ffi_tces(tics):
    """{tic (int): row} where row = dict(products=[dict(obs_id, uri, tces=[...])], _fetched_utc). Looked up in
    batches through the shared cache and refreshed after FFI_TCE_MAX_AGE_DAYS. Raises FetchError on an outage."""
    import calendar, time
    def fresh(row):
        try:
            ts = calendar.timegm(time.strptime(row['_fetched_utc'][:19], '%Y-%m-%dT%H:%M:%S'))
        except Exception:
            return False
        return 'products' in row and time.time() - ts < FFI_TCE_MAX_AGE_DAYS * 86400
    got = _data.lc._json_cached_many([int(t) for t in tics], 'tess_spoc_ffi_dv', _ffi_chunk, chunk=FFI_TCE_CHUNK, valid=fresh)
    return {int(k): v for k, v in got.items()}


def ffi_check(tic, P=None, row=None, match=None):
    """known.ffi_tce (information only): did NASA's full-frame search flag this star, and at this period?

    P None (single dip): any TCE on the star is reported. An outage, or an unreadable product, is 'not
    measured'. A match does not rule the signal out; it means the detection is not new, and any novelty
    claim must say so. match = dict(max_n_m, tolerance) from the deep calibration (period ratios tried)."""
    from .outcome import Check, INFO
    from gates import period_match
    mcal = dict(known_object_match=match or dict(max_n_m=10, tolerance=0.003))
    name, cut = 'known.ffi_tce', 'information only'
    try:
        row = row if row is not None else ffi_tces([tic])[int(tic)]
        prods = row['products']
        tces = [dict(t, obs_id=p['obs_id']) for p in prods for t in p['tces']]
        when = row.get('_fetched_utc', '')
    except Exception as ex:
        return Check(name, INFO, None, cut, f'not measured: MAST TESS-SPOC look-up failed ({type(ex).__name__}: {ex})'[:300],
                     extra=dict(flag=None))
    hits = [t for t in tces if P is None or period_match(float(P), [t['period']], mcal)]
    if not tces:
        return Check(name, INFO, 0, cut, f'no TESS-SPOC full-frame detection report for this star (MAST, fetched {when})',
                     extra=dict(flag=False, fetched_utc=when, n_products=len(prods)))
    lab = '; '.join(f"P={t['period']:.5f} d, MES {t['mes']:.1f}, {t['obs_id'].split('-', 1)[-1].replace('_tess_v1_dvt', '')}"
                    for t in (hits or tces)[:4])
    if hits:
        txt = f'NASA\'s full-frame search already flagged this signal ({lab}); the detection is not new (MAST, fetched {when})'
    else:
        txt = f'NASA\'s full-frame search flagged this star at other periods only ({lab}) (MAST, fetched {when})'
    return Check(name, INFO, len(hits), cut, txt, extra=dict(flag=bool(hits), fetched_utc=when, tces=tces[:10]))


def tce_transit_near(epochs, t, window=0.3):
    """True if any TCE predicts a transit within `window` days of time t; None if the list is unavailable."""
    if epochs is None:
        return None
    for P, t0 in epochs:
        if not P > 0:
            continue
        n = np.round((t - t0) / P)
        if abs(t - (t0 + n * P)) < window:
            return True
    return False
