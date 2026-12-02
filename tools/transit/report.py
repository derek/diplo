"""Turn a candidate's results into a plain-language case folder: cases/TTC-NNNN/ (or any folder).
A new case's folder is named after its case number: case_ids.case_dir(tic) or case_ids.next_case().

    report.write_case(folder, tic, summary, checks, fetched, lc_fold=(phase_h, flux), model=MODEL_ID)

Writes REPORT.md (what was found, every test in a table with what it means, whether a background
eclipsing binary would also pass it, and the list dates used for the novelty claim), results.json
(every number, machine-readable: the source for every figure in REPORT.md) and fold.png.
Never calls a candidate a planet.
"""
import json, os

from .outcome import PASS, FAIL, UNMEASURED, INFO, jsonable

PLAIN = {
    'search.sde': ('Search strength', 'How far the dip stands above the noise of the search itself', 'yes'),
    'search.ses': ('Single-dip strength', 'How far the dip stands above the noise in that sector', 'yes'),
    'novelty.known_object': ('Not already known', 'Not a TOI/CTOI at this period or any ratio up to 10', 'yes'),
    'novelty.spoc_tce': ("Not in NASA's 2-minute detection list", "No SPOC TCE at this period (any ratio up to 10) or dip time. This list covers 2-minute targets only; NASA's full-frame search is the separate 'NASA full-frame detection list' row", 'yes'),
    'vet.depth_positive': ('Is a dip', 'The folded signal goes down, not up', 'yes'),
    'vet.snr': ('Signal-to-noise', 'Total transit signal over the noise', 'yes'),
    'vet.odd_even': ('Odd = even', 'Alternate dips have the same depth (unequal = eclipsing pair at twice the period)', 'often'),
    'vet.secondary': ('No secondary eclipse', 'Nothing dims at half-phase', 'often'),
    'vet.oot_chi2': ('Flat outside the dips', 'No other structure in the folded light curve', 'yes'),
    'vet.rotation_alias': ('Not the star spinning', 'Period is not the star\'s rotation, 2x or 1/2x', 'yes'),
    'vet.spot_echo': ('Not a starspot echo', 'Period is not 3-25x or 1/3-1/4x the star\'s spin', 'yes'),
    'vet.single_event': ('Not one glitch', 'No single dip gives > 30% of the signal', 'yes'),
    'vet.consistency': ('Dips look alike', 'Median / mean single-dip depth', 'yes'),
    'vet.season_snr': ('Seen every season', 'Each observing season detects it on its own', 'yes'),
    'vet.transit_count': ('Enough dips', 'At least 3 transits observed', 'yes'),
    'vet.size': ('Planet-sized', 'Size from depth and star size (assuming no dilution)', 'yes'),
    'vet.duration': ('Duration fits the star', 'Dip length vs what this star and period predict', 'often'),
    'pixel.host': ('Dip is on this star', 'Difference images: which Gaia star dims', 'no: this is the test that catches it'),
    'pixel.centroid': ('Image offset', 'Shift of the dimming spot from the target (arcsec)', 'n/a'),
    'pixel.aperture_growth': ('Missing light sits on this star', 'Our own photometry: share of the missing light inside one pixel, against a fake dip planted on the target and one pixel away', 'no: off-target sources fail it'),
    'holdout.split_half': ('Seen again in held-out data', 'Timing fixed from half of the dips, depth measured where the other half must fall; both directions', 'yes: it tests whether the dip is real, not what causes it'),
    'pixel.neighbour_aperture': ('Neighbour circles', 'Bright-enough neighbours whose own circle does not exclude them', 'n/a'),
    'pixel.faint_neighbour': ('Faint neighbours', 'Stars bright enough to cause the dip that the pixels do not exclude', 'n/a'),
    'stellar.density_match': ('Shape fits the star', 'Star density from the transit shape vs the measured star', 'often not'),
    'shape.radius_ratio': ('Not a big diluted object', 'Larger objects at any dilution and grazing angle fit worse', 'often not'),
    'vet.leo': ('LEO-Vetter', 'Independent automatic vetter, second opinion', 'often'),
    'fpp.triceratops': ('False-alarm odds (TRICERATOPS)', 'Probability it is not a planet on the target; under 1.5% is the line for a Strong candidate', 'partly'),
    'known.ffi_tce': ("NASA full-frame detection list", "Whether NASA's own full-frame search (TESS-SPOC) already flagged this star at this period (info only; a match means the detection is not new)", 'n/a'),
    'stellar.density_eccentric': ('Oval orbit needed', 'Smallest eccentricity that would make the transit fit the measured star; the density test assumes a circle (info only)', 'n/a'),
    'gaia.ruwe': ('Gaia wobble (RUWE)', 'Gaia position fit worse than for a single star: hint of an unseen companion (info only)', 'n/a'),
    'gaia.ipd_multi_peak': ('Gaia double image', 'Share of Gaia scans that saw two peaks: a close pair (info only)', 'n/a'),
    'gaia.ipd_harmonic': ('Gaia image shape', 'Image shape changes with scan angle: an unresolved pair (info only)', 'n/a'),
    'gaia.companion': ('Gaia orbit', 'Gaia measured an orbit or acceleration; an orbit at the transit period with a companion above 13 Jupiter masses rules the candidate out (deep_tests_v4); otherwise info only', 'n/a'),
    'gaia.eb_target': ('Gaia: star is an eclipsing pair', 'The target itself is in Gaia\'s eclipsing-binary list (info only)', 'n/a'),
    'gaia.eb_neighbour': ('Gaia: eclipsing neighbour', 'A Gaia eclipsing binary within 2\' at the same period, bright enough: rules the candidate out (deep_tests_v4)', 'n/a'),
    'gaia.rv_epoch_scatter': ('Gaia speed scatter', 'Spread of Gaia\'s speed measurements: above 8.4 km/s a star, not a planet, is pulling it: rules the candidate out (deep_tests_v4); no Gaia speeds = not measured, no effect', 'n/a'),
    'stellar.gaia_radius': ('Star size, second opinion', 'Our star radius vs Gaia DR3\'s own (FLAME) radius (info only)', 'n/a'),
    'stellar.gaia_teff': ('Star temperature, second opinion', 'TIC temperature vs Gaia DR3\'s own (from its spectrometer when clean, else its prisms) (info only)', 'n/a'),
    'stellar.lamost_teff': ('Star temperature, LAMOST', 'TIC temperature vs a LAMOST spectrum (info only)', 'n/a'),
    'stellar.lamost_logg': ('Star size, LAMOST', 'Surface gravity from our star size vs a LAMOST spectrum: low gravity means a bigger star (info only)', 'n/a'),
    'stellar.lamost_rv': ('Star speed, LAMOST', 'Speed change between LAMOST spectra on different nights: a sign of a companion star (info only)', 'n/a'),
    'gaia.pm_anomaly': ('Hipparcos-Gaia wobble', 'Change in the star\'s motion between Hipparcos (1991) and Gaia (2016): an unseen companion on a years-long orbit (info only)', 'n/a'),
    'kepler.transit': ('Kepler/K2: same dips years earlier', 'The dips looked for in Kepler or K2 data (2009-2018, sharper pixels): missing or much shallower points to a neighbour (info only)', 'n/a'),
    'kepler.secondary': ('Kepler/K2: second eclipse', 'A second dip half an orbit later in Kepler or K2 data: a sign of an eclipsing pair (info only)', 'n/a'),
    'kepler.odd_even': ('Kepler/K2: alternating depths', 'Odd and even dips of different depth in Kepler or K2 data: a sign of an eclipsing pair (info only)', 'n/a'),
    'gaia.variability': ('Gaia variability class', 'Gaia saw the star vary on its own, and what kind of variable it looks like (info only)', 'n/a'),
}
MARK = {PASS: 'pass', FAIL: '**FAIL**', UNMEASURED: 'not measured', INFO: 'info'}


def _fmt(v):
    if isinstance(v, float):
        return f'{v:.4g}'
    return '' if v is None else str(v)


def _table(checks):
    rows = ['| Test | What it checks | Result | Value | Cutoff | Would a background eclipsing binary pass it too? |',
            '| --- | --- | --- | --- | --- | --- |']
    for c in checks:
        test = c['extra'].get('test', c['test']) if isinstance(c.get('extra'), dict) else c['test']
        name, what, beb = PLAIN.get(test, (test, '', ''))
        rows.append(f"| {name} | {what} | {MARK.get(c['outcome'], c['outcome'])} | {_fmt(c['value'])} | {c['cut']} | {beb} |"
                    + (f"\n|  | ↳ {c['reason']} |  |  |  |  |" if c.get('reason') else ''))
    return '\n'.join(rows)


def write_case(folder, tic, summary, checks, fetched, lc_fold=None, model='', extra=None, site=None):
    """site=dict(kind='periodic'|'single', run_id=..., date=..., overall=pipeline.overall()[0]) also writes
    case.yaml for the website (required for every folder under cases/)."""
    os.makedirs(folder, exist_ok=True)
    ch = [c.as_dict() if hasattr(c, 'as_dict') else c for c in checks]
    res = dict(tic=int(tic), summary=summary, checks=ch, lists_fetched_utc=fetched, model=model, **(extra or {}))
    with open(os.path.join(folder, 'results.json'), 'w') as fh:
        json.dump(jsonable(res), fh, indent=1)
    fails = [c for c in ch if c['outcome'] == FAIL]
    unm = [c for c in ch if c['outcome'] == UNMEASURED]
    if fails:
        status = 'Ruled out as a planet candidate: ' + '; '.join(c['reason'] or c['test'] for c in fails[:3])
    elif unm:
        status = 'Still a candidate, but not every test could be run (see "not measured" rows). It cannot be called a strong candidate yet.'
    else:
        status = 'Survives every test so far. It is a planet *candidate*, not a planet: that needs follow-up observations and a refereed paper.'
    fig = ''
    if lc_fold is not None:
        try:
            import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
            x, y = lc_fold
            fig_, ax = plt.subplots(figsize=(7, 3.5))
            ax.plot(x, y, '.', ms=1.5, color='0.4', alpha=0.5)
            ax.set_xlabel('hours from mid-dip'); ax.set_ylabel('relative brightness'); ax.set_title(f'TIC {tic}')
            fig_.tight_layout(); fig_.savefig(os.path.join(folder, 'fold.png'), dpi=120); plt.close(fig_)
            fig = '\n![folded light curve](fold.png)\n'
        except Exception:
            fig = ''
    s = summary
    lines = [f"# TIC {tic}: {s.get('title', 'transit candidate check')}", '',
             f"**Status:** {status}", '',
             '## What was found', '', s.get('plain', ''), '',
             '| Number | Value | Source |', '| --- | --- | --- |']
    for k, v, src in s.get('numbers', []):
        lines.append(f'| {k} | {_fmt(v)} | {src} |')
    lines += ['', fig, '## Every test', '',
              'Tests run cheapest first. "Not measured" means the data or an archive was missing; it never counts as a pass.', '',
              _table(ch), '',
              '## Novelty check', '',
              'Compared against these lists (date each copy was fetched): ' +
              ', '.join(f'{k.upper()} {v}' for k, v in (fetched or {}).items()) + '.', '',
              '## How this was made', '',
              f"Generated by the shared toolkit (`tools/transit`, {s.get('code_version', '')}). AI model: {model}. "
              'Every number above is in `results.json`, recomputed from the raw output of that run.', '']
    with open(os.path.join(folder, 'REPORT.md'), 'w') as fh:
        fh.write('\n'.join(lines))
    if site:
        write_case_yaml(folder, tic, site['kind'], checks, summary, site['run_id'], site['date'], site['overall'])
    return os.path.join(folder, 'REPORT.md')


# ---- website files (site/README.md): case.yaml for a case folder, an entry for site/content/runs.yaml ----
SITE_TEST = {   # toolkit / verdicts test name -> key in site/content/tests.yaml
    'novelty.known_object': 'known', 'novelty.spoc_tce': 'known', 'G0b_known': 'known', 'G0b_tce': 'known', 'K0': 'known',
    'pixel.host': 'pixels', 'holdout.split_half': 'holdout', 'pixel.aperture_growth': 'aperture', 'pixel.faint_neighbour': 'faint_neighbour', 'stellar.density_match': 'density',
    'vet.odd_even': 'odd_even', 'G1_oe': 'odd_even', 'vet.secondary': 'secondary', 'G1_sec': 'secondary',
    'shape.radius_ratio': 'shape', 'vet.season_snr': 'seasons', 'G1_seasons': 'seasons',
    'vet.rotation_alias': 'rotation', 'G1_rot': 'rotation', 'vet.spot_echo': 'rotation', 'G1_echo': 'rotation', 'fpp.triceratops': 'fpp', 'vet.leo': 'second_vetter',
    'A1': 'asteroid', 'single.asteroid': 'asteroid'}
SITE_KIND = {'periodic': 'planet-candidate', 'single': 'single-transit'}


def case_yaml(tic, kind, checks, summary, run_id, date, overall, facts_source='results.json'):
    """The dict for cases/TTC-NNNN/case.yaml. `overall` is pipeline.overall()'s outcome (kill tests only):
    fail -> convicted (kind impostor), unmeasured -> lead, pass -> survives. Never a 'b' name. Only tests the site knows are listed; the
    full list stays in REPORT.md / results.json."""
    ch = [c.as_dict() if hasattr(c, 'as_dict') else c for c in checks]
    verdict = {FAIL: 'convicted', UNMEASURED: 'lead', PASS: 'survives'}[overall]
    tests, seen = [], set()
    for c in ch:
        key = SITE_TEST.get(c['test'])
        if key is None or (key, c['outcome']) in seen:
            continue
        seen.add((key, c['outcome']))
        o = c['outcome'] if c['outcome'] in (PASS, FAIL, UNMEASURED, 'info') else 'info'
        tests.append(dict(test=key, outcome=o, result=(c.get('reason') or c['test'])[:300]))
    status = {'convicted': 'Ruled out.', 'lead': 'Lead. Not every test could be run; not confirmed, not submitted anywhere.',
              'survives': 'Candidate. Not confirmed, not submitted anywhere.'}[verdict]
    return dict(schema=1, id=f'TIC {int(tic)}', name=f'TIC {int(tic)}' + ('.01' if kind == 'periodic' and verdict != 'convicted' else ''),
                kind='impostor' if verdict == 'convicted' else SITE_KIND.get(kind, 'planet-candidate'),
                verdict=verdict, found=dict(date=str(date), run=run_id),
                headline=summary.get('title', 'Transit signal checked by the shared toolkit.'),
                summary=summary.get('plain', ''), status_line=status,
                facts=[dict(label=k, value=_fmt(v), source=src or facts_source) for k, v, src in summary.get('numbers', [])],
                tests=tests, links=[dict(label='Full report', href='REPORT.md')])


def write_case_yaml(folder, *a, **k):
    import yaml
    d = case_yaml(*a, **k)
    with open(os.path.join(folder, 'case.yaml'), 'w') as fh:
        yaml.safe_dump(d, fh, sort_keys=False, allow_unicode=True, width=110)
    return d


def run_entry(run_id, name, date, kind, sample, result, funnel, completeness, source, number=None):
    """One item for site/content/runs.yaml (append it to that list in the same PR as the search folder).
    number: the search number TTS-NNNN, which is also the folder name (default: the next free one).
    Cases point at their run through their own found.run, so a run lists no cases."""
    import case_ids
    e = dict(id=run_id, number=number or case_ids.next_search(), name=name, date=str(date), kind=kind, sample=sample,
             result=result, funnel=[dict(label=l, n=int(n)) for l, n in funnel], completeness=completeness, source=source)
    return e
