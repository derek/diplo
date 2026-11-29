"""Was a known asteroid passing the star when a single dip happened? (SkyBoT cone search)

An asteroid crossing the BACKGROUND pixels makes a fake dip (the background is over-subtracted), so
asteroids dominated the single-dip null. Only the VOTable answer is trusted: SkyBoT's text output is
empty both for "no asteroids" and for errors.

    status, hits = asteroid.near(ra, dec, btjd)
    status: 'OK_C57' (TESS as observer, 3'), 'OK_GEO_FALLBACK' (geocentric, 20' to cover the
            TESS-Earth parallax) or 'UNMEASURED' (service down / error: the gate cannot pass)
"""
import xml.etree.ElementTree as ET
import requests

URL = 'https://ssp.imcce.fr/webservices/skybot/api/conesearch.php'
NS = '{http://www.ivoa.net/xml/VOTable/v1.3}'


def parse(text):
    """VOTable text -> ('OK', [(name, V, dist_arcsec)]) or (error status, None)."""
    if not text or '<vot:VOTABLE' not in text and '<VOTABLE' not in text:
        return 'NOVOTABLE', None
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return 'BADXML', None
    st = [i for i in root.iter(NS + 'INFO') if i.get('name') == 'QUERY_STATUS']
    if not st:
        return 'NOSTATUS', None
    if st[0].get('value') != 'OK':
        return 'ERROR', None
    fields = [x.get('name') for x in root.iter(NS + 'FIELD')]
    out = []
    for tr in root.iter(NS + 'TR'):
        d = dict(zip(fields, [td.text for td in tr]))
        try:
            out.append((d.get('Name'), float(d.get('Mv')), float(d.get('d'))))
        except (TypeError, ValueError):
            out.append((d.get('Name'), float('nan'), float('nan')))
    return 'OK', out


def _query(ra, dec, jd, radius_deg, observer, get=requests.get):
    p = {'-ep': jd, '-ra': ra, '-dec': dec, '-rd': radius_deg, '-mime': 'votable', '-output': 'basic',
         '-observer': observer, '-loc': 0}
    for _ in range(3):
        try:
            r = get(URL, params=p, timeout=90)
            if r.status_code == 200:
                s, rows = parse(r.text)
                if s in ('OK', 'ERROR'):
                    return s, rows
        except Exception:
            pass
    return 'NET', None


def near(ra, dec, btjd, vmax=19.0, get=requests.get):
    jd = btjd + 2457000.0
    s, a = _query(ra, dec, jd, 0.05, 'C57', get)
    if s == 'OK':
        return 'OK_C57', [x for x in a if not x[1] > vmax]
    s, a = _query(ra, dec, jd, 20 / 60., '500', get)
    if s == 'OK':
        return 'OK_GEO_FALLBACK', [x for x in a if not x[1] > vmax]
    return 'UNMEASURED', None
