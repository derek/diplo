"""Could an amateur telescope catch this dip? Ground-based transit S/N and batch selection.

Why: a dip that a 0.25-0.4 m telescope can see can be checked from the ground, where 2-3" seeing
separates the target from neighbours that share a 21" TESS pixel. That is TFOP SG1's job, and the
reason to prefer such candidates. Mass still needs spectra from a large telescope.

The S/N model is ExoClock's (Kokori et al. 2023, ApJS 265, 4; arXiv 2209.09673), from their own
network of small telescopes:
  - per-second scatter of a 1-inch telescope in R_C:   s(R) = 0.135 + 10**(-2.99 + 0.2 R)     (eq. C5)
  - scatter for a D-inch telescope, exposure te:       s / sqrt(pi (D/2)^2 te)                 (eq. C6)
  - transit S/N:  x d sqrt(pi (D/2)^2 te) / s * sqrt(Toot Tint / ((te + to)(Toot + Tint)))   (eq. C7)
With their scheduler's assumptions (exposure = overhead, so te cancels; x = 0.85 for airmass
detrending; one hour before and one after the transit, Toot = 7200 s; Tint = full transit) this is
  S/N = x d D sqrt(pi/8) sqrt(Toot Tint / (Toot + Tint)) / s(R).
Check: R = 12, 1% deep, 3 h needs about a 6.7-inch telescope for S/N 6.
(Their printed closed form C8 is garbled in the arXiv text layout, so we use C7 directly.)

TESS magnitude to R_C: about R = T + 0.5 for Sun-like stars (approximate; redder stars differ more),
used only when no R magnitude is given.

Selection is in two parts, cutoffs in calibration/followup_v1.yaml:
  stars(df)       before a search: brightness and (optionally) sky position
  signal(...)     after a search: depth, duration and ground S/N, info only (never a kill test)
"""
import math

import numpy as np


def s_norm(r_mag):
    """ExoClock per-second relative scatter for a 1-inch telescope at R_C magnitude r_mag (eq. C5)."""
    return 0.135 + 10 ** (-2.99 + 0.2 * np.asarray(r_mag, float))


def r_from_tmag(tmag, offset=0.5):
    """Approximate R_C from the TESS magnitude (Sun-like colours)."""
    return np.asarray(tmag, float) + offset


def ground_snr(r_mag, depth, t14_h, d_inch=12.0, x=0.85, oot_h=2.0):
    """Expected S/N of one full transit seen from the ground (ExoClock eq. C7).

    depth: relative (0.003 = 3,000 ppm); t14_h: full duration in hours; oot_h: total hours outside
    the transit (ExoClock: one before and one after). NaN for any missing or non-positive input."""
    r, d, t = (np.asarray(v, float) for v in (r_mag, depth, t14_h))
    tin, toot = t * 3600.0, oot_h * 3600.0
    with np.errstate(invalid='ignore', divide='ignore'):
        snr = x * d * d_inch * math.sqrt(math.pi / 8) * np.sqrt(toot * tin / (toot + tin)) / s_norm(r)
    bad = ~(np.isfinite(snr) & (d > 0) & (t > 0) & np.isfinite(r))
    snr = np.where(bad, np.nan, snr)
    return float(snr) if snr.ndim == 0 else snr


def min_aperture_inch(r_mag, depth, t14_h, snr=6.0, x=0.85, oot_h=2.0):
    """Smallest telescope (inches) reaching `snr` in one transit (ExoClock's scheduler uses S/N 6)."""
    one = ground_snr(r_mag, depth, t14_h, d_inch=1.0, x=x, oot_h=oot_h)
    return snr / one


def _cfg(cal):
    if cal is None:
        import gates
        cal = gates.load('followup', 1)
    return cal


def stars(df, cal=None, northern=False):
    """Pre-search batch filter. df needs a 'tmag' column (and 'dec' if northern=True).
    Returns a boolean Series: True = bright enough (and high enough in the sky) for amateur follow-up.
    A missing magnitude or declination is never selected."""
    c = _cfg(cal)['stars']
    ok = df['tmag'].astype(float) <= c['tmag_max']
    if northern:
        ok &= df['dec'].astype(float) >= c['dec_min_northern']
    return ok.fillna(False) & df['tmag'].notna()


def signal(tmag, depth_ppm, dur_h, cal=None, r_mag=None):
    """Post-search, info only: can an amateur telescope catch this signal?
    Returns dict(ok=True/False/None, snr, min_aperture_inch, reasons). ok=None if anything is missing
    (unmeasured, never 'yes')."""
    c = _cfg(cal)
    s = c['signal']
    r = r_mag if r_mag is not None else (r_from_tmag(tmag, c['r_minus_t']) if tmag is not None else np.nan)
    d = (depth_ppm or np.nan) / 1e6 if depth_ppm is not None else np.nan
    snr = ground_snr(r, d, dur_h if dur_h is not None else np.nan, d_inch=s['ref_aperture_inch'],
                     x=s['x_detrend'], oot_h=s['oot_hours'])
    out = dict(snr=snr, min_aperture_inch=min_aperture_inch(r, d, dur_h if dur_h is not None else np.nan,
                                                             snr=s['snr_min'], x=s['x_detrend'], oot_h=s['oot_hours']),
               ref_aperture_inch=s['ref_aperture_inch'], reasons=[])
    if not np.isfinite(snr) or tmag is None or not np.isfinite(float(tmag)):
        out.update(ok=None, reasons=['missing magnitude, depth or duration'])
        return out
    if float(tmag) > c['stars']['tmag_max']:
        out['reasons'].append('star fainter than T %.1f' % c['stars']['tmag_max'])
    if depth_ppm < s['depth_min_ppm']:
        out['reasons'].append('dip shallower than %d ppm' % s['depth_min_ppm'])
    if dur_h > s['dur_max_h']:
        out['reasons'].append('dip longer than %.0f h (no night fits it with a baseline)' % s['dur_max_h'])
    if snr < s['snr_min']:
        out['reasons'].append('ground S/N %.1f < %.0f with a %.0f-inch telescope' % (snr, s['snr_min'], s['ref_aperture_inch']))
    out['ok'] = not out['reasons']
    return out
