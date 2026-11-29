"""Search for one-off dips (single transits), and measure each dip for the single-dip gates.

Search (unchanged from the single-transit run): 30-min bins per sector, 2-day running median, boxes of
2-15 h slid over time; each dip's score SES = box depth / robust scatter of all boxes of that length in
that sector (red noise is included because the scatter is measured, not assumed).

Measurements: as the single-transit run's gatelib.metrics, with two measurement fixes found by
re-running its injections (each loses real dips without protecting against false ones; the null
re-derives the threshold with them):
- quiet-star scatter (C10) now leaves out the dip itself: a deep real dip inflated the star's own
  scatter and failed it as "not quiet";
- the nearby-bump test (C8) now uses the measured scatter of 30-min averages, not the white-noise
  value, so ordinary red noise on a bright star is not read as a flare.

    ev = single.search(L)                       # [(t, dur_h, depth, ses, sector), ...]
    m = single.metrics(L, ev[0][0], ev[0][1])   # dict for sgates.evaluate
"""
import numpy as np
from scipy.ndimage import median_filter

BIN = 30 / 1440.
DUR_BINS = np.array([4, 6, 8, 12, 16, 22, 30])    # 2, 3, 4, 6, 8, 11, 15 h
WIN = 2.0
BAD_BITS = 1 | 2 | 4 | 8 | 32 | 128


def binlc(L):
    out = []
    for s in np.unique(L['s']):
        m = L['s'] == s
        t = L['t'][m]; f = L['f'][m].astype(float); q = L['q'][m]
        g = (q == 0) & np.isfinite(f)
        if g.sum() < 100:
            continue
        t0 = t.min(); n = int((t.max() - t0) / BIN) + 1; k = ((t - t0) / BIN).astype(int)
        sf = np.bincount(k[g], f[g], n); c = np.bincount(k[g], None, n)
        fb = np.where(c > 0, sf / np.maximum(c, 1), np.nan); tb = t0 + (np.arange(n) + 0.5) * BIN
        out.append((int(s), tb, fb, c))
    return out


def detrend(tb, fb):
    g = np.isfinite(fb)
    if g.sum() < 50:
        return fb * np.nan
    x = np.interp(tb, tb[g], fb[g]); n = int(WIN / BIN) | 1
    m1 = median_filter(x, n, mode='nearest'); r = x - m1; s = 1.4826 * np.nanmedian(np.abs(r[g]))
    y = x.copy(); bad = r < -3 * s; y[bad] = m1[bad]
    return fb / median_filter(y, n, mode='nearest')


def box(y, k, minfrac=0.7):
    g = np.isfinite(y); yy = np.where(g, y, 0.)
    cs = np.concatenate([[0], np.cumsum(yy)]); cg = np.concatenate([[0], np.cumsum(g)])
    n = len(y); S = np.full(n, np.nan); C = np.zeros(n)
    h = k // 2
    i0 = np.arange(n) - h; i1 = i0 + k; ok = (i0 >= 0) & (i1 <= n)
    S[ok] = cs[i1[ok]] - cs[i0[ok]]; C[ok] = cg[i1[ok]] - cg[i0[ok]]
    return np.where(C >= minfrac * k, S / np.maximum(C, 1), np.nan)


def search(L, sign=1, thr=5.0, maxev=30):
    """Events (t, dur_h, depth, ses, sector) with SES > thr, the best per 1-day window. sign=-1 is the null."""
    ev = []
    for s, tb, fb, c in binlc(L):
        y = sign * (1 - detrend(tb, fb))
        for k in DUR_BINS:
            D = box(y, k); g = np.isfinite(D)
            if g.sum() < 50:
                continue
            sig = 1.4826 * np.median(np.abs(D[g] - np.median(D[g])))
            if not sig > 0:
                continue
            z = D / sig
            for i in np.where(g & (z > thr))[0]:
                ev.append((float(tb[i]), float(k * BIN * 24), float(D[i]), float(z[i]), int(s)))
    ev.sort(key=lambda e: -e[3]); keep = []
    for e in ev:
        if all(abs(e[0] - k[0]) > 1.0 for k in keep):
            keep.append(e)
        if len(keep) >= maxev:
            break
    return keep


def _rz(x):
    x = x[np.isfinite(x)]
    if len(x) < 10:
        return np.nan
    return 1.4826 * np.median(np.abs(x - np.median(x)))


def metrics(L, tc, dur_h, sign=1):
    D = dur_h / 24.
    m0 = np.abs(L['t'] - tc) < 0.5 * D
    if m0.sum() == 0:
        return {'ok': False}
    s = np.bincount(L['s'][m0]).argmax(); S = L['s'] == s
    gg = S & (L['q'] == 0) & np.isfinite(L['f']); best = -1e9; tc0 = tc
    for dt in np.arange(-D / 3, D / 3 + 1e-9, 10 / 1440.):
        w_ = gg & (np.abs(L['t'] - tc0 - dt) < 0.5 * D)
        if w_.sum() > 3:
            v = np.mean(sign * (1 - L['f'][w_]))
            if v > best:
                best = v; tc = tc0 + dt
    t = L['t'][S]; f = L['f'][S].astype(float); q = L['q'][S]
    b = L['b'][S].astype(float); c1 = L['c1'][S].astype(float); c2 = L['c2'][S].astype(float)
    good = (q == 0) & np.isfinite(f)
    win = np.abs(t - tc) < 0.5 * D
    side = (np.abs(t - tc) >= 0.5 * D + 0.02) & (np.abs(t - tc) < 2.0 * D + 0.02)
    L_ = side & (t < tc) & good; R_ = side & (t > tc) & good
    r = {'tc': float(tc), 'sector': int(s), 'cam': int(L['cam'][S][0]), 'ccd': int(L['ccd'][S][0])}
    cad = np.median(np.diff(t[good])) if good.sum() > 10 else np.nan
    r['cov_in'] = (win & good).sum() * cad / D; r['cov_L'] = L_.sum() * cad / (1.5 * D); r['cov_R'] = R_.sum() * cad / (1.5 * D)
    tg = t[good]; gaps = np.where(np.diff(tg) > 0.5)[0]
    edges = np.concatenate([[tg[0]], tg[gaps], tg[gaps + 1], [tg[-1]]]) if len(tg) else np.array([np.nan])
    r['edge_d'] = float(np.min(np.abs(edges - tc)))
    wq = np.abs(t - tc) < 0.5 * D + 0.1
    r['n_badflag'] = int(((q[wq] & BAD_BITS) > 0).sum())

    def dz(x):
        g = np.isfinite(x) & good
        if (win & g).sum() < 3 or (side & g).sum() < 6:
            return np.nan
        A = np.polyfit(t[side & g] - tc, x[side & g], 1); d = np.mean(x[win & g] - np.polyval(A, t[win & g] - tc))
        tt = t[g]; xx = x[g]; k = np.floor((tt - tt[0]) / D).astype(int)
        _, inv, cnt = np.unique(k, return_inverse=True, return_counts=True)
        mb = np.bincount(inv, xx) / cnt; mb = mb[cnt >= max(3, 0.5 * np.median(cnt))]
        sig = _rz(np.diff(mb)) / np.sqrt(2)
        return d / sig if sig > 0 else np.nan

    y = sign * (1 - f)
    r['dep_z'] = dz(y); r['bkg_z'] = dz(b); r['cen_z'] = float(np.hypot(dz(c1), dz(c2)))
    g = good & win; h1 = g & (t < tc); h2 = g & (t >= tc)
    sd = _rz(y[good & side]) if (good & side).sum() > 10 else np.nan
    if h1.sum() >= 2 and h2.sum() >= 2 and sd == sd:
        base = np.median(y[good & side]); r['depth'] = float(np.mean(y[g]) - base)
        a = abs(np.mean(y[h1]) - np.mean(y[h2]))
        r['asym_z'] = float(a / (sd * np.sqrt(1 / h1.sum() + 1 / h2.sum()))) if a > 0.3 * abs(r['depth']) else 0.0
    else:
        r['asym_z'] = np.nan; r['depth'] = np.nan
    # C8: opposite-sign bump within 1 d. FIX: bin noise measured from the sector's own 30-min averages.
    event = np.abs(t - tc) < 1.0 * D + 0.02
    near = good & (np.abs(t - tc) < 1.0) & ~event
    if sd == sd and near.sum() > 10:
        base_ = np.median(y[good & side])
        tb_ = np.floor((t[near] - tc) / (30 / 1440.)).astype(int)
        _, iv, cn = np.unique(tb_, return_inverse=True, return_counts=True); mb_ = np.bincount(iv, y[near]) / cn
        far = good & ~event
        kb = np.floor((t[far] - t[far][0]) / (30 / 1440.)).astype(int)
        _, iv2, cn2 = np.unique(kb, return_inverse=True, return_counts=True)
        mb2 = (np.bincount(iv2, y[far]) / cn2)[cn2 >= 2]
        sb_red = _rz(mb2 - median_filter(mb2, 97, mode='nearest')) if len(mb2) > 100 else np.nan
        sb = np.maximum(sd / np.sqrt(np.maximum(cn, 1)), sb_red if sb_red == sb_red else 0)
        zz = ((base_ - mb_) / sb)[cn >= 2]
        r['bump_max'] = float(zz.max()) if len(zz) else np.nan
        r['flare_n'] = int((zz > 4).sum() >= 2 or (zz > 6).any())
    else:
        r['flare_n'] = -1; r['bump_max'] = np.nan
    # C10: quiet star. FIX: the dip itself (+-1 duration) is left out.
    keep = good & ~event
    if keep.sum() > 200:
        tg_ = t[keep]; fg_ = f[keep]; n_ = int(2.0 / cad) | 1
        x = fg_ / median_filter(fg_, n_, mode='nearest')
        k = np.floor((tg_ - tg_[0]) / D).astype(int)
        _, inv, cnt = np.unique(k, return_inverse=True, return_counts=True)
        mb = np.bincount(inv, x) / cnt; okb = cnt >= 0.7 * np.median(cnt)
        white = _rz(np.diff(x)) / np.sqrt(2) / np.sqrt(np.median(cnt))
        r['var_ratio'] = float(_rz(mb[okb]) / white) if white > 0 else np.nan
    else:
        r['var_ratio'] = np.nan
    r['ok'] = True
    return r


def p_min(dur_h, rho_sun):
    """Shortest circular period giving this duration for a central transit: T = 13 h (P/365 d)^(1/3) rho^(-1/3)."""
    return 365.25 * (dur_h / 13.0) ** 3 * rho_sun


def camera_events(per_star_events, per_star_cams):
    """Common-mode table: {(sector, camera): (times, tics)} from every star's events (both signs, SES > 7)."""
    T = {}
    for tic, evs in per_star_events.items():
        cams = per_star_cams.get(tic, {})
        for e in evs:
            if e[3] > 7 and e[4] in cams:
                T.setdefault((e[4], cams[e[4]]), []).append((e[0], tic))
    return {k: (np.array([x[0] for x in v]), np.array([x[1] for x in v])) for k, v in T.items()}


def common_mode_p(table, tic, t, sector, cam, window=0.2, span=27.0):
    """Poisson probability of at least this many OTHER stars on the camera having an event within
    +-window days, given the camera's mean event rate. NaN if the camera is not in the table."""
    from scipy.stats import poisson
    k = (sector, cam)
    if table is None or k not in table:
        return np.nan
    tt, ids = table[k]
    n = len(set(ids[(np.abs(tt - t) < window) & (ids != tic)]))
    lam = len(tt) / span * 2 * window
    return float(poisson.sf(n - 1, lam)) if n > 0 else 1.0
