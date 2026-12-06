"""lccache: shared, download-once cache for TESS light curves and star look-ups.

Every project thread can import this. It checks the shared cache first, downloads
only on a miss, saves the result, and records it in the shared index.

    import sys; sys.path.insert(0, '/mnt/project-files/shared-data')
    import lccache as lc

    d = lc.lightcurve(38699429, 'tess-spoc')       # all FFI sectors, one call
    d['time'], d['pdcsap_flux'], d['quality'], d['sector']
    d.meta['per_sector'][27]['CROWDSAP']

See /mnt/project-files/shared-data/README.md for the full guide.

Rules this module follows:
- A file is written to a temporary name first, then renamed into place, so nobody
  ever reads a half-written file.
- "No data" (HTTP 404) is remembered so nobody asks MAST again. A network failure
  or archive outage is NOT remembered: it raises FetchError, so callers can record
  it as "unmeasured" rather than as a result.
- Nothing outside ROOT is ever written, moved or deleted.
"""
from __future__ import annotations

import atexit
import csv
import gzip
import io
import json
import os
import random
import re
import socket
import sys
import threading
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import numpy as np
import requests

_PROJECT_ROOT = "/mnt/project-files/shared-data"     # Transit Trials' shared folder; outside it, a home-folder cache
ROOT = os.environ.get("LCCACHE_ROOT") or (_PROJECT_ROOT if os.path.isdir(_PROJECT_ROOT)
                                          else os.path.expanduser("~/.cache/diplo/shared"))
# Bulk data (light-curve bundles, TESScut cubes, raw TCE files) lives on THIS machine's local
# disk, never in the project folder (project storage is limited to 10 GB for everything).
BULK = os.environ.get("LCCACHE_BULK", os.path.expanduser("~/.cache/lccache"))
SHARED_CAP_BYTES = int(float(os.environ.get("LCCACHE_SHARED_CAP_GB", "0.5")) * 1e9)
# Index parts are read as plain .csv or gzipped .csv.gz (both always readable). The merged index is
# written gzipped (about 15x smaller) by default; set LCCACHE_INDEX_GZIP=0 to write plain CSV again.
INDEX_SUFFIXES = (".csv", ".csv.gz")
INDEX_GZIP = os.environ.get("LCCACHE_INDEX_GZIP", "1") == "1"
BULK_CAP_BYTES = int(float(os.environ.get("LCCACHE_BULK_CAP_GB", "30")) * 1e9)
# Optional shared copy of the light-curve bundles, read over plain HTTPS (any web folder, S3 or R2 public URL;
# nothing here is specific to one provider). Off unless LCCACHE_REMOTE is set. A miss, an outage or a bad
# file is ignored and the archive is asked as usual, so it can only save time, never change a result.
REMOTE = (os.environ.get("LCCACHE_REMOTE") or "").rstrip("/")
VERSION = "2.0"
UA = "lccache/1.0 (shared research cache)"

SOURCES = ("spoc2min", "tess-spoc", "qlp")
SECTOR_LIST_MAX_AGE_DAYS = 30   # re-ask TESScut which sectors cover a star after this long
NONE_RETRY_DAYS = 45            # re-try a sector that had "no file" after this long (new releases)
_INDEX_COLS = ["tic", "gaia_dr3", "source", "sector", "status", "n_points", "path",
               "fetched_utc", "url", "note"]


class CacheFullError(RuntimeError):
    """A write would push the cache over its size cap. Nothing was written. Do not ignore."""


class FetchError(RuntimeError):
    """The archive could not be reached or answered with an error (not 'no data').
    Treat the measurement as UNMEASURED; nothing was cached."""


# ----------------------------------------------------------------------------
# low-level helpers
# ----------------------------------------------------------------------------
_tls = threading.local()


def _session() -> requests.Session:
    s = getattr(_tls, "s", None)
    if s is None:
        s = requests.Session()
        s.headers["User-Agent"] = UA
        s.mount("https://", requests.adapters.HTTPAdapter(pool_maxsize=32))
        _tls.s = s
    return s


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _p(*parts) -> str:
    return os.path.join(ROOT, *[str(x) for x in parts])


def _b(*parts) -> str:
    return os.path.join(BULK, *[str(x) for x in parts])


_cap_lock = threading.Lock()


def _dir_bytes(top):
    n = 0
    for dp, dn, fn in os.walk(top):
        for f in fn:
            try:
                n += os.path.getsize(os.path.join(dp, f))
            except OSError:
                pass
    return n


def usage():
    """Bytes used now: {'shared': ..., 'shared_cap': ..., 'bulk': ..., 'bulk_cap': ...}."""
    return {"shared": _dir_bytes(ROOT), "shared_cap": SHARED_CAP_BYTES,
            "bulk": _dir_bytes(BULK) if os.path.isdir(BULK) else 0, "bulk_cap": BULK_CAP_BYTES}


USAGE_FILE = ".lccache_usage"       # in each cache folder: "<bytes at last full count> <unix time>", then one line per write
USAGE_RECOUNT_FRACTION = 0.8        # only walk the whole folder when the estimate gets this close to the cap...
USAGE_RECOUNT_DAYS = 7              # ...or the last full count is this old


def _usage_estimate(top):
    """Bytes in `top` from the counter file: last full count + every write logged since.
    No folder walk, so it is fast even on a slow network mount. Returns None if there is no counter yet."""
    try:
        with open(os.path.join(top, USAGE_FILE)) as f:
            lines = f.read().split("\n")
        base, ts = lines[0].split()
        return int(base) + sum(int(x) for x in lines[1:] if x.strip().isdigit()), float(ts)
    except (OSError, ValueError, IndexError):
        return None


def _usage_recount(top):
    n = _dir_bytes(top)
    tmp = os.path.join(top, "%s.tmp-%d-%06x" % (USAGE_FILE, os.getpid(), random.getrandbits(24)))
    try:
        with open(tmp, "w") as f:
            f.write("%d %f\n" % (n, time.time()))
        os.replace(tmp, os.path.join(top, USAGE_FILE))
    except OSError:
        pass                        # a read-only folder just means we recount next time
    return n


def _usage_log(top, nbytes):
    try:
        fd = os.open(os.path.join(top, USAGE_FILE), os.O_WRONLY | os.O_APPEND)
        try:
            os.write(fd, ("%d\n" % nbytes).encode())
        finally:
            os.close(fd)
    except OSError:
        pass


def _check_cap(path, nbytes):
    top, cap = (ROOT, SHARED_CAP_BYTES) if os.path.abspath(path).startswith(os.path.abspath(ROOT)) \
        else (BULK, BULK_CAP_BYTES)
    with _cap_lock:
        used = 0
        if os.path.isdir(top):
            est = _usage_estimate(top)
            if est is None or time.time() - est[1] > USAGE_RECOUNT_DAYS * 86400 \
                    or est[0] + nbytes > USAGE_RECOUNT_FRACTION * cap:
                used = _usage_recount(top)       # the only place that walks the folder
            else:
                used = est[0]
        if used + nbytes > cap:
            raise CacheFullError("lccache: writing %.1f MB to %s would exceed its cap (%.2f of %.2f GB "
                                 "used). Nothing written. Free space or raise LCCACHE_%s_CAP_GB."
                                 % (nbytes / 1e6, top, used / 1e9, cap / 1e9,
                                    "SHARED" if top == ROOT else "BULK"))
        if os.path.isdir(top):
            _usage_log(top, nbytes)


def _bucket(n) -> str:
    """Spread files over sub-folders so no folder gets huge (TIC 38699429 -> '0038')."""
    return "%04d" % (int(n) // 1_000_000)


def _atomic_write(path: str, data: bytes) -> None:
    """Write to a temp file in the same folder, then rename over the target."""
    _check_cap(path, len(data))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = "%s.tmp-%s-%d-%06x" % (path, socket.gethostname()[:20], os.getpid(), random.getrandbits(24))
    try:
        with open(tmp, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        if os.path.getsize(tmp) != len(data):      # storage full writes can fail silently
            raise OSError("lccache: short write to %s (disk or project storage full?)" % tmp)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def _save_npz(path: str, **arrays) -> None:
    buf = io.BytesIO()
    np.savez_compressed(buf, **arrays)
    _atomic_write(path, buf.getvalue())


def _read_json(path, tries=3):
    """Read a JSON file; None if absent. Retries briefly, because on the network mount a
    file being replaced by another thread can vanish for a moment."""
    for k in range(tries):
        try:
            with open(path) as f:
                return json.load(f)
        except FileNotFoundError:
            if k == tries - 1 or not os.path.exists(os.path.dirname(path)):
                return None
        except ValueError:
            if k == tries - 1:
                return None
        time.sleep(0.2 * (k + 1))
    return None


# ----------------------------------------------------------------------------
# one tidier at a time. On 29 Nov 2026 eight processes saw "too many index parts" in the same
# second and each wrote its own full merged copy (8 x 103 MB), which put the shared folder at
# 0.98 GB against its 0.5 GB cap. Merging stays lock-free and safe (nothing can be lost), but a
# writer that merely *notices* a merge is due now first claims a lease file; while another
# process holds a fresh lease it skips. The folder is a network mount where the last write
# wins, so the claim is checked again after a short pause. Copies left by a race anyway are
# merged by the next writer (see the "leftover" triggers below).
# ----------------------------------------------------------------------------
TIDY_LEASE_SECONDS = 1800      # a lease older than this is from a crashed process: take it over
TIDY_SETTLE_SECONDS = 3.0      # pause before re-reading the lease (last write wins on the mount)


def _claim_tidy(lease: str):
    """Claim the lease file `lease`. Returns our token, or None if another process holds it."""
    try:
        if time.time() - os.path.getmtime(lease) < TIDY_LEASE_SECONDS:
            return None
    except OSError:
        pass                                     # no lease (or it vanished): free
    token = "%s-%d-%06x" % (socket.gethostname()[:20], os.getpid(), random.getrandbits(24))
    try:
        _atomic_write(lease, token.encode())
    except Exception:
        return None                              # cannot claim (e.g. cap): tidy another time
    time.sleep(TIDY_SETTLE_SECONDS)
    try:
        with open(lease, "rb") as f:
            if f.read().decode(errors="replace") != token:
                return None                      # someone else's claim landed last
    except OSError:
        return None
    return token


def _release_tidy(lease: str, token: str) -> None:
    try:
        with open(lease, "rb") as f:
            mine = f.read().decode(errors="replace") == token
        if mine:
            os.remove(lease)
    except OSError:
        pass


def _age_days(path: str) -> float:
    return (time.time() - os.path.getmtime(path)) / 86400.0


def _http(url, *, method="GET", params=None, data=None, timeout=300, tries=4, allow_404=True):
    """Return response bytes, or None for a 404. Raises FetchError on outages."""
    last = None
    for k in range(tries):
        try:
            r = _session().request(method, url, params=params, data=data, timeout=timeout)
            if r.status_code == 200 or r.status_code == 206:
                return r.content
            if r.status_code == 404 and allow_404:
                return None
            last = "HTTP %d" % r.status_code
            if r.status_code < 500 and r.status_code != 429:
                break
        except requests.RequestException as e:
            last = repr(e)[:200]
        time.sleep(2 * (k + 1) + random.random())
    raise FetchError("%s -> %s" % (url, last))


# ----------------------------------------------------------------------------
# packed look-up store. Star look-ups (TIC rows, Gaia rows, sector lists, cones ...) used
# to be one tiny file per star; the project folder allows only 50,000 files, so they are
# now kept in a few SQLite files per kind under ROOT/packs/<kind>/:
#   part-*.sqlite  new rows, one file per batch, written whole by one process
#   base-*.sqlite  merged parts (compact_packs)
# Every pack file is IMMUTABLE once in place: built on local disk, copied in with
# _atomic_write, never edited. So no SQLite locking ever happens on the network mount
# (rclone FUSE has none). Readers copy each pack to local disk once (by its unique name)
# and query it there. Compaction is lock-free: it writes a NEW base holding every row it
# read and only then deletes the files it read, so at every moment the union of files in
# the folder holds every row; two compactions at once just leave two bases. Each row
# carries its fetch time; when a key appears in several files the newest row wins.
# Old loose per-star files are still read as a fallback until they are deleted.
# ----------------------------------------------------------------------------
import sqlite3
import zlib

PACK_FLUSH_ROWS = 200        # buffered single-star rows are written as one part at this size ...
PACK_FLUSH_SECONDS = 60      # ... or when the oldest buffered row is this old (and at exit)
PACK_COMPACT_PARTS = 24      # a writer that sees more parts than this merges them
PACK_RELIST_SECONDS = 15     # how often a reader looks for pack files written by others


def _pack_dir(kind):
    return _p("packs", kind)


def _pack_local(name):
    return _b("packcache", name)


class _PackStore:
    def __init__(self, kind):
        self.kind = kind
        self.lock = threading.RLock()
        self.files = {}          # pack file name -> local sqlite connection
        self.listed = 0.0
        self.pending = {}        # key -> (ts, blob)
        self.pending_since = None

    # -- reading --------------------------------------------------------------
    def _list(self, force=False):
        if not force and time.time() - self.listed < PACK_RELIST_SECONDS:
            return
        d = _pack_dir(self.kind)
        names = sorted(n for n in os.listdir(d) if n.endswith(".sqlite")) if os.path.isdir(d) else []
        for n in [n for n in self.files if n not in names]:
            self.files.pop(n).close()          # merged away by a compaction
        for n in names:
            if n not in self.files:
                c = self._open(n)
                if c is not None:
                    self.files[n] = c
        self.listed = time.time()

    def _open(self, name):
        loc = _pack_local(os.path.join(self.kind, name))
        if not os.path.exists(loc):
            src = os.path.join(_pack_dir(self.kind), name)
            try:
                with open(src, "rb") as f:
                    b = f.read()
            except FileNotFoundError:
                return None                     # compacted away just now; next listing finds the base
            os.makedirs(os.path.dirname(loc), exist_ok=True)
            tmp = loc + ".tmp-%d-%06x" % (os.getpid(), random.getrandbits(24))
            with open(tmp, "wb") as f:
                f.write(b)
            os.replace(tmp, loc)
        try:
            c = sqlite3.connect("file:%s?mode=ro&immutable=1" % loc, uri=True, check_same_thread=False)
            c.execute("SELECT count(*) FROM kv").fetchone()
            return c
        except sqlite3.Error:
            try:                                # damaged local copy: drop it, fetch again next time
                os.remove(loc)
            except OSError:
                pass
            return None

    def _lookup(self, keys):
        out = {}
        for c in self.files.values():
            for k in range(0, len(keys), 500):
                part = keys[k:k + 500]
                q = "SELECT k, ts, v FROM kv WHERE k IN (%s)" % ",".join("?" * len(part))
                for key, ts, v in c.execute(q, part):
                    if key not in out or ts > out[key][0]:
                        out[key] = (ts, v)
        return out

    def get_many(self, keys):
        """{key: (fetch time [unix s], bytes)} for the keys that are stored."""
        keys = [str(k) for k in keys]
        with self.lock:
            self._list()
            out = self._lookup(keys)
            if len(out) < len(keys) and time.time() - self.listed > 1:
                self._list(force=True)          # maybe another process wrote them meanwhile
                out = self._lookup(keys)
            for k in keys:
                p = self.pending.get(k)
                if p is not None and (k not in out or p[0] >= out[k][0]):
                    out[k] = p
        return {k: (ts, zlib.decompress(v)) for k, (ts, v) in out.items()}

    def get(self, key):
        return self.get_many([key]).get(str(key))

    # -- writing --------------------------------------------------------------
    def put_many(self, rows, flush=True):
        """rows: {key: bytes} or {key: (ts, bytes)}. flush=False buffers them (see PACK_FLUSH_*)."""
        with self.lock:
            for k, v in rows.items():
                ts, b = v if isinstance(v, tuple) else (time.time(), v)
                self.pending[str(k)] = (float(ts), zlib.compress(b, 6))
            if self.pending_since is None:
                self.pending_since = time.time()
            if flush or len(self.pending) >= PACK_FLUSH_ROWS or \
                    time.time() - self.pending_since > PACK_FLUSH_SECONDS:
                self.flush()

    def flush(self):
        with self.lock:
            if not self.pending:
                return
            rows = self.pending
            name = "part-%s-%s-%d-%06x.sqlite" % (time.strftime("%Y%m%dT%H%M%S"), socket.gethostname()[:20],
                                                   os.getpid(), random.getrandbits(24))
            self._write(name, ((k, ts, v) for k, (ts, v) in rows.items()))
            self.pending, self.pending_since = {}, None
            self.listed = 0.0
        self._maybe_compact()

    def _write(self, name, rows):
        """Build a pack on local disk, then copy it in whole (atomic rename)."""
        loc = _pack_local(os.path.join(self.kind, name))
        os.makedirs(os.path.dirname(loc), exist_ok=True)
        tmp = loc + ".build-%06x" % random.getrandbits(24)
        c = sqlite3.connect(tmp)
        try:
            c.execute("PRAGMA journal_mode=OFF")
            c.execute("CREATE TABLE kv (k TEXT PRIMARY KEY, ts REAL NOT NULL, v BLOB NOT NULL)")
            c.executemany("INSERT OR REPLACE INTO kv VALUES (?,?,?)", rows)
            c.commit()
            n = c.execute("SELECT count(*) FROM kv").fetchone()[0]
        finally:
            c.close()
        with open(tmp, "rb") as f:
            b = f.read()
        _atomic_write(os.path.join(_pack_dir(self.kind), name), b)
        os.replace(tmp, loc)                    # our own local copy, so we don't download it again
        return n

    def _maybe_compact(self):
        d = _pack_dir(self.kind)
        try:
            names = os.listdir(d)
        except OSError:
            return
        n = sum(1 for x in names if x.startswith("part-") and x.endswith(".sqlite"))
        bases = sum(1 for x in names if x.startswith("base-") and x.endswith(".sqlite"))
        if n > PACK_COMPACT_PARTS or bases > 1:  # bases > 1: leftovers of two merges at once
            lease = os.path.join(d, "compact.lease")
            token = _claim_tidy(lease)
            if token is None:
                return                          # another process is merging this kind now
            try:
                self.compact()
            except Exception as e:              # compaction is housekeeping: never fail a look-up
                print("lccache: packing %s look-ups skipped (%r)" % (self.kind, e))
            finally:
                _release_tidy(lease, token)

    def compact(self):
        """Merge every pack file into one new base. Returns (rows, files merged)."""
        with self.lock:
            self._list(force=True)
            names = sorted(self.files)
            if len(names) < 2:
                return (None, 0)
            best = {}
            for n in names:
                for key, ts, v in self.files[n].execute("SELECT k, ts, v FROM kv"):
                    if key not in best or ts > best[key][0]:
                        best[key] = (ts, v)
            name = "base-%s-%s-%d-%06x.sqlite" % (time.strftime("%Y%m%dT%H%M%S"), socket.gethostname()[:20],
                                                   os.getpid(), random.getrandbits(24))
            n = self._write(name, ((k, ts, v) for k, (ts, v) in best.items()))
            if n != len(best):
                raise RuntimeError("lccache: new %s base holds %d rows, expected %d; inputs kept"
                                   % (self.kind, n, len(best)))
            for old in names:                   # only files whose every row is now in the new base
                try:
                    os.remove(os.path.join(_pack_dir(self.kind), old))
                except FileNotFoundError:
                    pass
            self.listed = 0.0
            return (n, len(names))


_stores: dict = {}
_stores_lock = threading.Lock()


def _store(kind) -> _PackStore:
    with _stores_lock:
        s = _stores.get(kind)
        if s is None:
            s = _stores[kind] = _PackStore(kind)
        return s


def flush_packs():
    """Write buffered look-ups still held in memory (also runs automatically at exit)."""
    for s in list(_stores.values()):
        s.flush()


def compact_packs(kinds=None):
    """Merge each kind's pack files into one base file. Safe to run from any thread at any time."""
    d = _p("packs")
    kinds = kinds or (sorted(os.listdir(d)) if os.path.isdir(d) else [])
    return {k: _store(k).compact() for k in kinds}


atexit.register(flush_packs)


def _legacy_read(path):
    """(mtime, bytes) of an old one-file-per-star look-up, or None."""
    try:
        with open(path, "rb") as f:
            b = f.read()
        return os.path.getmtime(path), b
    except OSError:
        return None


# ----------------------------------------------------------------------------
# index: one row per (tic, source, sector). Writers never append to a shared file:
# each process writes its own small part file, readers combine them.
# ----------------------------------------------------------------------------
_pending: list = []
_lock = threading.Lock()


def _record(rows, flush_at=200):
    with _lock:
        _pending.extend(rows)
        wrote = len(_pending) >= flush_at and _flush_locked()
    if wrote:
        _maybe_compact_index()


def _flush_locked():
    global _pending
    if not _pending:
        return False
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=_INDEX_COLS, extrasaction="ignore")
    w.writeheader()
    for r in _pending:
        w.writerow(r)
    name = "%s-%s-%d-%06x.csv" % (time.strftime("%Y%m%dT%H%M%S"), socket.gethostname()[:20],
                                  os.getpid(), random.getrandbits(24))
    _atomic_write(_p("index", "parts", name), buf.getvalue().encode())
    _pending = []
    return True


def flush_index():
    """Write any index rows still held in memory (also runs automatically at exit)."""
    with _lock:
        wrote = _flush_locked()
    if wrote:
        _maybe_compact_index()


atexit.register(flush_index)


def index():
    """The whole shared index as a pandas DataFrame (latest row wins per key)."""
    import pandas as pd
    flush_index()
    pdir = _p("index", "parts")

    def rd(f):
        try:
            return pd.read_csv(f, dtype=str)
        except FileNotFoundError:
            return "gone"
        except Exception:
            return None
    for attempt in range(4):        # a part merged away mid-read: list again (its rows moved)
        files = [_p("index", "index.csv")] if os.path.exists(_p("index", "index.csv")) else []
        if os.path.isdir(pdir):
            files += [os.path.join(pdir, n) for n in sorted(os.listdir(pdir)) if n.endswith(INDEX_SUFFIXES)]
        with ThreadPoolExecutor(16) as ex:
            got = list(ex.map(rd, files))
        if not any(isinstance(g, str) for g in got):
            break
        time.sleep(0.5 * (attempt + 1))
    frames = [g for g in got if g is not None and not isinstance(g, str)]
    if not frames:
        return pd.DataFrame(columns=_INDEX_COLS)
    df = pd.concat(frames, ignore_index=True).sort_values("fetched_utc", kind="stable")
    df = df.drop_duplicates(["tic", "source", "sector", "path"], keep="last")
    return df.reset_index(drop=True)


INDEX_COMPACT_PARTS = 100   # a writer that sees more index part files than this merges them


def compact_index(min_part_age_hours=0.0):
    """Merge index part files (and an old index/index.csv) into ONE new part file, then delete
    exactly the files that were merged. Lock-free and safe from any thread at any time: the
    merged file is in place before any input is removed, so two merges at once lose nothing
    (they just leave two merged files). Parts younger than min_part_age_hours are left alone.
    Returns (rows, files merged)."""
    import pandas as pd
    flush_index()
    pdir = _p("index", "parts")
    main = _p("index", "index.csv")
    names = sorted(n for n in os.listdir(pdir) if n.endswith(INDEX_SUFFIXES)) if os.path.isdir(pdir) else []
    inputs = [os.path.join(pdir, n) for n in names
              if min_part_age_hours <= 0 or _age_days(os.path.join(pdir, n)) * 24 >= min_part_age_hours]
    if os.path.exists(main):
        inputs.append(main)
    if len(inputs) < 2:
        return (None, 0)

    def rd(f):
        try:
            return pd.read_csv(f, dtype=str)
        except FileNotFoundError:
            return None                   # merged away by another thread just now: its rows are safe
    with ThreadPoolExecutor(16) as ex:
        got = list(ex.map(rd, inputs))
    used = [f for f, g in zip(inputs, got) if g is not None]
    df = pd.concat([g for g in got if g is not None], ignore_index=True)
    df = df.sort_values("fetched_utc", kind="stable").drop_duplicates(keep="last")
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    ext = ".csv.gz" if INDEX_GZIP else ".csv"
    name = "%s-merged-%s-%d-%06x%s" % (time.strftime("%Y%m%dT%H%M%S"), socket.gethostname()[:20],
                                       os.getpid(), random.getrandbits(24), ext)
    data = gzip.compress(buf.getvalue().encode()) if INDEX_GZIP else buf.getvalue().encode()
    _atomic_write(os.path.join(pdir, name), data)
    for f in used:
        try:
            os.remove(f)
        except FileNotFoundError:
            pass
    return len(df), len(used)


def _maybe_compact_index():
    pdir = _p("index", "parts")
    try:
        names = [x for x in os.listdir(pdir) if x.endswith(INDEX_SUFFIXES)]
    except OSError:
        return
    n = len(names)
    merged = sum(1 for x in names if "-merged-" in x)
    if n > INDEX_COMPACT_PARTS or merged > 1:   # merged > 1: leftovers of two merges at once
        lease = _p("index", "compact.lease")
        token = _claim_tidy(lease)
        if token is None:
            return                          # another process is merging the index now
        try:
            compact_index()
        except Exception as e:              # housekeeping: never fail a download over it
            print("lccache: index merge skipped (%r)" % (e,))
        finally:
            _release_tidy(lease, token)


# ----------------------------------------------------------------------------
# star look-ups (TIC, Gaia DR3) - cached one small JSON per star, kept forever
# ----------------------------------------------------------------------------
def _legacy_json_path(folder, i, bucket=None):
    return _p("lookups", folder, (bucket or _bucket)(i), i + ".json")


def _json_cached_many(ids, folder, fetch_chunk, chunk=500, workers=16, bucket=None, valid=None):
    """One JSON row per id, kept forever in the packed store (kind = folder)."""
    ids = [str(int(i)) for i in ids]
    st = _store(folder)
    got = {i: None for i in ids}
    for i, (ts, b) in st.get_many(ids).items():
        try:
            got[i] = json.loads(b)
        except ValueError:
            pass
    rest = [i for i in ids if got[i] is None]
    if rest and os.path.isdir(_p("lookups", folder)):      # old one-file-per-star copies
        def rd(i):
            return i, _legacy_read(_legacy_json_path(folder, i, bucket))
        with ThreadPoolExecutor(workers) as ex:
            for i, r in ex.map(rd, rest):
                if r is not None:
                    try:
                        got[i] = json.loads(r[1])
                    except ValueError:
                        pass
    if valid is not None:            # cached rows written by an older version: redo them
        got = {i: (v if v is not None and valid(v) else None) for i, v in got.items()}
    miss = [i for i in ids if got[i] is None]
    for k in range(0, len(miss), chunk):
        rows = fetch_chunk(miss[k:k + chunk])        # dict id -> row (missing ids absent)
        new = {}
        for i in miss[k:k + chunk]:
            row = rows.get(i, {"_missing": True})
            row["_fetched_utc"] = _now()
            new[i] = json.dumps(row).encode()
            got[i] = row
        st.put_many(new, flush=len(new) > 1)        # a whole batch -> one part file at once
    return got


def _tic_chunk(ids):
    req = {"service": "Mast.Catalogs.Filtered.Tic", "format": "json",
           "params": {"columns": "*", "filters": [{"paramName": "ID", "values": ids}]}}
    b = _http("https://mast.stsci.edu/api/v0/invoke", method="POST",
              data={"request": json.dumps(req)}, allow_404=False)
    out = json.loads(b)
    if out.get("status") != "COMPLETE":
        raise FetchError("MAST TIC query: " + str(out.get("msg"))[:200])
    return {str(r["ID"]): r for r in out["data"]}


def tic_info(tics):
    """TIC v8.2 rows (ra, dec, Tmag, Teff, rad, mass, logg, d, GAIA id, 2MASS J/H/K ...).
    Pass one TIC or a list. Returns a dict for one TIC, a pandas DataFrame for a list."""
    import pandas as pd
    single = np.ndim(tics) == 0
    got = _json_cached_many([tics] if single else list(tics), "tic", _tic_chunk)
    if single:
        return next(iter(got.values()))
    return pd.DataFrame([dict(v, _tic=k) for k, v in got.items()])


def twomass(tics):
    """2MASS J/H/Ks photometry as carried in the TIC (TIC v8.2 is built on 2MASS)."""
    import pandas as pd
    df = tic_info([tics] if np.ndim(tics) == 0 else tics)
    cols = ["_tic", "TWOMASS", "Jmag", "e_Jmag", "Hmag", "e_Hmag", "Kmag", "e_Kmag", "TWOMflag"]
    return df[[c for c in cols if c in df.columns]].copy()


GAIA_TAP = "https://gaia.ari.uni-heidelberg.de/tap/sync"   # ESA archive returned HTML in Nov 2026
# Every Gaia query tries these copies of the same Gaia catalogue in turn (Derek, 3 Dec 2026: "always look for
# other sources of data when timeouts occur or servers are unavailable"). Heidelberg timed out on 3 Dec 2026 while
# ESA's status page said "running smoothly". Both serve the official gaiadr3 / gaiadr4 tables under the same names,
# with one exception found on 6 Dec 2026: Heidelberg now serves gaiadr4 only, and answers every gaiadr3 question
# with HTTP 400 "Unknown table" (a fresh PyPI install lost three tests to it while ESA's quick-answer queue was
# full). So a question is sent first to the copies that hold its data release (GAIA_RELEASE_ORDER), and a copy
# that answers "unknown table" is not asked about that release again in this process. ESA_ASYNC is ESA's own
# server through its queued route: same catalogue, but its own queue, which still takes jobs when the quick-answer
# route refuses with "maximum number of synchronous queued jobs reached" (seen 6 Dec 2026).
# An HTML page instead of CSV still counts as a failure, never as an answer, so a broken copy falls through to the
# next one; if every copy fails the query raises FetchError and the step is not measured.
ESA_SYNC = "https://gea.esac.esa.int/tap-server/tap/sync"
ESA_ASYNC = "https://gea.esac.esa.int/tap-server/tap/async"
GAIA_TAP_COPIES = (GAIA_TAP, ESA_SYNC, ESA_ASYNC)
GAIA_RELEASE_ORDER = {           # data release -> the copies to ask first (any copy not listed comes after)
    "gaiadr3": (ESA_SYNC, ESA_ASYNC),
    "gaiadr4": (GAIA_TAP, ESA_SYNC, ESA_ASYNC),
}
GAIA_TAP_USED = {}      # copy url -> number of queries it answered in this process (for provenance / logs)
_GAIA_LACKS = set()     # (copy url, release) pairs a copy said it does not hold ("Unknown table")


def _gaia_release(adql):
    """'gaiadr3' or 'gaiadr4' when the query reads exactly one of them, else None."""
    found = set(re.findall(r"\b(gaiadr[0-9])\.", adql.lower()))
    return found.pop() if len(found) == 1 else None


def _tap_async(url, adql, timeout):
    """One query through a TAP server's queued (async) route: submit, wait for it, read the CSV.
    Any network error is a FetchError, like _http's, so the next copy is tried."""
    try:
        return _tap_async_job(url, adql, timeout)
    except requests.RequestException as e:
        raise FetchError("%s -> %s" % (url, repr(e)[:200]))


def _tap_async_job(url, adql, timeout):
    s = _session()
    r = s.post(url, data={"REQUEST": "doQuery", "LANG": "ADQL", "FORMAT": "csv", "PHASE": "RUN", "QUERY": adql},
               timeout=60, allow_redirects=False)
    job = r.headers.get("Location")
    if r.status_code not in (200, 201, 303) or not job:
        raise FetchError("%s -> HTTP %d (no job)" % (url, r.status_code))
    end = time.time() + timeout
    wait = 1.0
    while True:
        phase = s.get(job + "/phase", timeout=60).text.strip().upper()
        if phase == "COMPLETED":
            break
        if phase in ("ERROR", "ABORTED"):
            raise FetchError("%s -> job %s" % (url, phase.lower()))
        if time.time() > end:
            raise FetchError("%s -> job still %s after %ds" % (url, phase.lower() or "waiting", timeout))
        time.sleep(wait)
        wait = min(wait * 1.5, 10.0)
    res = s.get(job + "/results/result", timeout=timeout)
    if res.status_code != 200:
        raise FetchError("%s -> result HTTP %d" % (url, res.status_code))
    return res.content


def _tap_csv_one(url, adql, timeout, tries):
    import pandas as pd
    if url.rstrip("/").endswith("/async"):
        b = _tap_async(url, adql, timeout)
    else:
        b = _http(url, method="POST", data={"REQUEST": "doQuery", "LANG": "ADQL", "FORMAT": "csv",
                                            "QUERY": adql}, timeout=timeout, tries=tries, allow_404=False)
    if b.lstrip()[:1] == b"<":
        raise FetchError("TAP returned HTML/XML instead of CSV: " + url)
    return pd.read_csv(io.BytesIO(b))


_GAIA_LAST_GOOD = [None]   # the copy that answered last: asked first next time, so one slow copy costs its
                           # time-out once per process, not once per query (the 3 Dec scorecard ran out of time)
_GAIA_LAST_GOOD_BY_RELEASE = {}   # the same, per data release (a DR3 answer from ESA says nothing about DR4)


def _gaia_copies(adql):
    """The Gaia copies to ask, in order, for this query."""
    rel = _gaia_release(adql)
    first = [c for c in GAIA_RELEASE_ORDER.get(rel, ()) if c in GAIA_TAP_COPIES]
    copies = first + [c for c in GAIA_TAP_COPIES if c not in first]
    good = _GAIA_LAST_GOOD_BY_RELEASE.get(rel) if rel else _GAIA_LAST_GOOD[0]
    if good in copies:
        copies = [good] + [c for c in copies if c != good]
    return tuple(c for c in copies if (c, rel) not in _GAIA_LACKS) or tuple(copies)


def _tap_csv(url, adql, timeout=300):
    copies = _gaia_copies(adql) if url == GAIA_TAP else (url,)
    rel = _gaia_release(adql) if url == GAIA_TAP else None
    errors, refused = [], []
    for i, u in enumerate(copies):
        try:
            df = _tap_csv_one(u, adql, timeout, tries=2 if len(copies) > 1 else 4)
        except FetchError as e:
            errors.append(str(e))
            if rel and "HTTP 400" in str(e):    # refused the question: lacks the release, if another copy answers it
                refused.append(u)
            if i + 1 < len(copies):
                print("lccache: %s did not answer (%s); trying %s" % (u, str(e)[:120], copies[i + 1]),
                      file=sys.stderr)
            continue
        GAIA_TAP_USED[u] = GAIA_TAP_USED.get(u, 0) + 1
        _GAIA_LACKS.update((r, rel) for r in refused)
        if len(copies) > 1:
            _GAIA_LAST_GOOD[0] = u
            if rel:
                _GAIA_LAST_GOOD_BY_RELEASE[rel] = u
        df.attrs["source"] = u
        return df
    raise FetchError(" ; ".join(errors))


def gaia_query_cached(adql):
    """A Gaia query (any copy in GAIA_TAP_COPIES), its answer kept in the look-up store under the query text, so a
    repeat (or a release check with the network off) reads it back. Gaia DR3 and DR4 do not change, so an answer
    never goes stale. Used by the TRICERATOPS Gaia shim (tools/transit/vetters.py)."""
    import hashlib
    import pandas as pd
    key = hashlib.sha1(adql.encode()).hexdigest()
    st = _store("gaia_query")
    hit = st.get(key)
    if hit is not None:
        return pd.read_csv(io.BytesIO(hit[1]))
    df = _tap_csv(GAIA_TAP, adql)
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    st.put_many({key: buf.getvalue().encode()}, flush=False)
    return df


def _gaia_bucket(i):
    """Gaia source_ids encode sky position: group by HEALPix level-5 pixel (12,288 folders max)."""
    return "hp5_%05d" % (int(i) // (2 ** 35 * 4 ** 7))


def _gaia_clean(df):
    return df.astype(object).where(df.notna(), None)


def _gaia_from_dr2(dr2_ids):
    """DR2 id -> best DR3 match via gaiadr3.dr2_neighbourhood (smallest separation, then
    smallest magnitude difference). Returns {dr2_id: (dr3_id, ang_dist_mas, mag_diff, n_cand)}."""
    if not dr2_ids:
        return {}
    nb = _tap_csv(GAIA_TAP, "SELECT * FROM gaiadr3.dr2_neighbourhood WHERE dr2_source_id IN (%s)"
                  % ",".join(dr2_ids))
    out = {}
    for d2, g in nb.groupby("dr2_source_id"):
        g = g.assign(_md=g.magnitude_difference.abs().fillna(99)).sort_values(["angular_distance", "_md"])
        r = g.iloc[0]
        out[str(int(d2))] = (str(int(r.dr3_source_id)), float(r.angular_distance),
                             None if r.magnitude_difference != r.magnitude_difference else float(r.magnitude_difference),
                             len(g))
    return out


def _gaia_rows(dr3_ids):
    if not dr3_ids:
        return {}
    df = _gaia_clean(_tap_csv(GAIA_TAP, "SELECT * FROM gaiadr3.gaia_source WHERE source_id IN (%s)"
                              % ",".join(dr3_ids)))
    return {str(int(r["source_id"])): r for r in df.to_dict("records")}


def _gaia_chunk_factory(from_dr2):
    def chunk(ids):
        out = {}
        direct = {} if from_dr2 else _gaia_rows(ids)
        for i in ids:
            if i in direct:
                out[i] = dict(direct[i], _input_id=i, _match="dr3_id")
        rest = [i for i in ids if i not in out]
        m = _gaia_from_dr2(rest)
        rows = _gaia_rows(sorted({v[0] for v in m.values()}))
        for i in rest:
            if i in m and m[i][0] in rows:
                d3, ad, md, nc = m[i]
                out[i] = dict(rows[d3], _input_id=i, _match="dr2_neighbourhood", _dr2_source_id=i,
                              _dr2_angular_distance_mas=ad, _dr2_magnitude_difference=md,
                              _dr2_n_candidates=nc)
        left = [i for i in rest if i not in out]
        if from_dr2 and left:        # neighbourhood mirror can be incomplete: same id in DR3?
            same = _gaia_rows(left)
            for i in left:
                if i in same:
                    out[i] = dict(same[i], _input_id=i, _match="dr3_same_id_as_dr2", _dr2_source_id=i)
        for i in rest:
            if i not in out:
                out[i] = {"_missing": True, "_input_id": i, "_match": "none"}
        return out
    return chunk


def gaia_dr3(source_ids, from_dr2=False, missing="raise"):
    """Gaia DR3 gaia_source rows. One id -> dict; list -> DataFrame (one row per input id).

    Ids may be DR3 or DR2 (the TIC's GAIA column is DR2!). An id not found in DR3 is
    resolved through gaiadr3.dr2_neighbourhood. from_dr2=True treats every id as DR2 and
    always goes through the neighbourhood table (use this for TIC GAIA ids).
    Each row says how it was matched: _match = 'dr3_id' | 'dr2_neighbourhood' | 'none',
    plus _dr2_angular_distance_mas and _dr2_n_candidates (>1 = ambiguous, check by hand).
    missing='raise' (default) raises KeyError if any id has no match; 'flag' returns the
    row with _match='none' and all values empty, never silent NaN."""
    import pandas as pd
    single = np.ndim(source_ids) == 0
    ids = [source_ids] if single else list(source_ids)
    folder = "gaia_dr3_from_dr2" if from_dr2 else "gaia_dr3"
    got = _json_cached_many(ids, folder, _gaia_chunk_factory(from_dr2), bucket=_gaia_bucket,
                            valid=lambda r: "_match" in r)
    bad = [k for k, v in got.items() if v.get("_match") == "none"]
    if bad and missing == "raise":
        raise KeyError("lccache.gaia_dr3: no DR3 match for %d id(s): %s (use missing='flag' to "
                       "get flagged rows, or gaia_for_tic() for a position match)" % (len(bad), bad[:10]))
    if single:
        return next(iter(got.values()))
    return pd.DataFrame(list(got.values()))


def gaia_for_tic(tic, match_radius_arcsec=3.0):
    """The Gaia DR3 row for a TIC star. TIC v8.2 lists DR2 ids, so this goes through the
    DR2->DR3 neighbourhood table; if that fails, the nearest DR3 source within
    match_radius_arcsec of the TIC position (epoch 2000 position propagated to 2016 with the
    TIC proper motion) is used, flagged _match='position'. Raises KeyError if nothing fits."""
    r = tic_info(tic)
    g = r.get("GAIA")
    if g:
        row = gaia_dr3(int(g), from_dr2=True, missing="flag")
        if row.get("_match") != "none":
            return row
    ra, dec = float(r["ra"]), float(r["dec"])
    pmra, pmdec = (r.get("pmRA") or 0.0), (r.get("pmDEC") or 0.0)
    dt = 16.0
    ra16 = ra + pmra * dt / 3.6e6 / max(np.cos(np.radians(dec)), 1e-6)
    de16 = dec + pmdec * dt / 3.6e6
    c = gaia_cone(None, ra16, de16, radius_arcsec=max(match_radius_arcsec, 5))
    c = c[c.sep_arcsec <= match_radius_arcsec]
    if not len(c):
        raise KeyError("TIC %s: no Gaia DR3 source via DR2 id %s or within %.1f arcsec" % (tic, g, match_radius_arcsec))
    if r.get("Tmag") is not None and "phot_g_mean_mag" in c:
        c = c.assign(_dm=(c.phot_g_mean_mag - float(r["Tmag"]) - 0.4).abs())   # G ~ T + 0.4 roughly
        c = c.sort_values(["sep_arcsec", "_dm"])
    row = _gaia_clean(c.head(1)).to_dict("records")[0]
    row.update(_input_id=str(g), _match="position", _position_sep_arcsec=row.get("sep_arcsec"),
               _position_n_candidates=len(c))
    return row



GAIA_DR4_SCHEMA = "gaiadr4"     # TAP schema name on GAIA_TAP (ARI Heidelberg); ESA uses the same name
DR4_EPOCH = 2017.5               # DR4 reference epoch (DR3: 2016.0, TIC: 2000.0)


def _dr4_tap(adql):
    return _gaia_clean(_tap_csv(GAIA_TAP, adql))


def _dr4_cone(ra, dec, radius_arcsec):
    """DR4 sources near a J2017.5 position: gaia_source first, then all_source_astrometry (DR4's
    gaia_source is only the ~2 of 2.8 billion sources with the best data)."""
    for table in ("gaia_source", "all_source_astrometry"):
        q = ("SELECT source_id, ra, dec, phot_g_mean_mag, DISTANCE(POINT('ICRS',ra,dec), POINT('ICRS',%.8f,%.8f))*3600 "
             "AS sep_arcsec FROM %s.%s WHERE 1=CONTAINS(POINT('ICRS',ra,dec), CIRCLE('ICRS',%.8f,%.8f,%.8f)) "
             "ORDER BY sep_arcsec" % (ra, dec, GAIA_DR4_SCHEMA, table, ra, dec, radius_arcsec / 3600.0))
        if table == "all_source_astrometry":     # no combined photometry column there
            q = q.replace(", phot_g_mean_mag", "")
        c = _dr4_tap(q)
        if len(c):
            return c, table
    return c, None


def gaia_dr4_for_tic(tic, match_radius_arcsec=1.0, missing="raise"):
    """The Gaia DR4 source of a TIC star (docs/gaia_dr4_release_day.md). Never reuses the DR3 number:
    ESA says the same number may be a different star in DR4. Steps: DR3 row via gaia_for_tic() ->
    gaiadr4.dr3_neighbourhood rows with probable_match (< 60 mas, -0.25 <= dG <= 0.35) -> one row =
    match; several = 'ambiguous' (a split source: check by hand, record unmeasured); none = position
    search at J2017.5 (gaia_source, then all_source_astrometry). The TIC's 2MASS id is checked against
    gaiadr4.tmass_psc_xsc_best_neighbour; disagreement = 'ambiguous'.
    Returns a dict: _dr4_source_id, _dr4_match ('dr3_neighbourhood' | 'position' | 'ambiguous' | 'none'),
    _dr4_table, _dr4_angular_distance_mas, _dr4_magnitude_difference, _dr4_n_candidates, _dr3_source_id,
    _dr4_tmass_check ('agrees' | 'disagrees' | 'no_2mass' | 'unmeasured'). An archive outage raises
    FetchError (record unmeasured); missing='raise' raises KeyError when nothing matches, 'flag' returns
    the row with _dr4_match='none'. Results other than 'none' are cached per TIC."""
    def one(t):
        out = dict(_tic=str(t), _dr4_source_id=None, _dr4_match="none", _dr4_table=None,
                   _dr4_angular_distance_mas=None, _dr4_magnitude_difference=None, _dr4_n_candidates=0,
                   _dr3_source_id=None, _dr4_tmass_check="unmeasured")
        info = tic_info(t)
        try:
            d3 = gaia_for_tic(t)
        except KeyError:
            d3 = None
        if d3 is not None and d3.get("source_id") is not None:
            out["_dr3_source_id"] = str(int(d3["source_id"]))
            nb = _dr4_tap("SELECT * FROM %s.dr3_neighbourhood WHERE dr3_source_id = %s"
                          % (GAIA_DR4_SCHEMA, out["_dr3_source_id"]))
            if len(nb) and "probable_match" in nb:
                pm = nb[nb.probable_match.astype(str).str.lower().isin(["true", "1", "t"])]
            else:
                pm = nb.iloc[0:0]
            if len(pm):
                pm = pm.assign(_md=pm.magnitude_difference.map(lambda v: 99.0 if v is None else abs(float(v))))
                pm = pm.sort_values(["angular_distance", "_md"])
                r = pm.iloc[0]
                out.update(_dr4_source_id=str(int(r.source_id)), _dr4_table="gaia_source",
                           _dr4_match="dr3_neighbourhood" if len(pm) == 1 else "ambiguous",
                           _dr4_angular_distance_mas=float(r.angular_distance),
                           _dr4_magnitude_difference=None if r.magnitude_difference is None else float(r.magnitude_difference),
                           _dr4_n_candidates=len(pm))
        if out["_dr4_source_id"] is None:          # position search at the DR4 epoch
            if d3 is not None and d3.get("ra") is not None:
                ra, de, ep = float(d3["ra"]), float(d3["dec"]), 2016.0
                pmra, pmde = float(d3.get("pmra") or 0.0), float(d3.get("pmdec") or 0.0)
            else:
                ra, de, ep = float(info["ra"]), float(info["dec"]), 2000.0
                pmra, pmde = float(info.get("pmRA") or 0.0), float(info.get("pmDEC") or 0.0)
            dt = DR4_EPOCH - ep
            ra += pmra * dt / 3.6e6 / max(np.cos(np.radians(de)), 1e-6)
            de += pmde * dt / 3.6e6
            c, table = _dr4_cone(ra, de, match_radius_arcsec)
            if table is not None:
                c = c[c.sep_arcsec <= match_radius_arcsec]
            if table is not None and len(c):
                g = d3.get("phot_g_mean_mag") if d3 is not None else None
                if g is not None and "phot_g_mean_mag" in c:
                    c = c.assign(_dm=(c.phot_g_mean_mag.astype(float) - float(g)).abs().fillna(99)).sort_values(["sep_arcsec", "_dm"])
                r = c.iloc[0]
                out.update(_dr4_source_id=str(int(r.source_id)), _dr4_table=table,
                           _dr4_match="position" if len(c) == 1 else "ambiguous",
                           _dr4_angular_distance_mas=float(r.sep_arcsec) * 1000.0, _dr4_n_candidates=len(c))
        tm = info.get("TWOMASS")
        if not tm:
            out["_dr4_tmass_check"] = "no_2mass"
        elif out["_dr4_source_id"] is not None:
            try:
                b = _dr4_tap("SELECT source_id FROM %s.tmass_psc_xsc_best_neighbour WHERE original_ext_source_id = '%s'"
                             % (GAIA_DR4_SCHEMA, re.sub(r"[^0-9+\-]", "", str(tm))))
                if not len(b):
                    out["_dr4_tmass_check"] = "unmeasured"
                elif str(int(b.source_id.iloc[0])) == out["_dr4_source_id"]:
                    out["_dr4_tmass_check"] = "agrees"
                else:
                    out["_dr4_tmass_check"] = "disagrees"
                    out["_dr4_match"] = "ambiguous"
            except FetchError:
                out["_dr4_tmass_check"] = "unmeasured"
        return out

    got = _json_cached_many([tic], "gaia_dr4_for_tic", lambda ids: {i: one(int(i)) for i in ids},
                            valid=lambda r: r.get("_dr4_match") not in (None, "none"))
    row = next(iter(got.values()))
    if row.get("_dr4_match") == "none" and missing == "raise":
        raise KeyError("TIC %s: no Gaia DR4 source via dr3_neighbourhood or within %.1f arcsec"
                       % (tic, match_radius_arcsec))
    return row

def _coords(tic):
    r = tic_info(tic)
    if r.get("_missing"):
        raise KeyError("TIC %s not found" % tic)
    return float(r["ra"]), float(r["dec"])


def _cone_cached(kind, tic, ra, dec, radius_arcsec, fetch):
    import pandas as pd
    if ra is None:
        ra, dec = _coords(tic)
    key = ("tic%d" % int(tic)) if tic is not None else ("%.5f_%+.5f" % (ra, dec))
    key = "%s_r%g" % (key, radius_arcsec)
    st = _store(kind)
    hit = st.get(key) or _legacy_read(_p("lookups", kind, key + ".csv"))
    if hit is not None:
        return pd.read_csv(io.BytesIO(hit[1]))
    df = fetch(ra, dec, radius_arcsec / 3600.0)
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    st.put_many({key: buf.getvalue().encode()}, flush=False)
    return df


def gaia_cone(tic=None, ra=None, dec=None, radius_arcsec=60):
    """All Gaia DR3 sources within radius of a TIC (or ra/dec), with separation in arcsec."""
    def f(ra, dec, r):
        q = ("SELECT *, DISTANCE(POINT('ICRS',ra,dec), POINT('ICRS',%.8f,%.8f))*3600 AS sep_arcsec "
             "FROM gaiadr3.gaia_source WHERE 1=CONTAINS(POINT('ICRS',ra,dec), CIRCLE('ICRS',%.8f,%.8f,%.8f)) "
             "ORDER BY sep_arcsec" % (ra, dec, ra, dec, r))
        return _tap_csv(GAIA_TAP, q)
    return _cone_cached("gaia_cone", tic, ra, dec, radius_arcsec, f)


def vsx_cone(tic=None, ra=None, dec=None, radius_arcsec=120):
    """AAVSO VSX variable stars near a target (via the HEASARC copy, table aavsovsx)."""
    def f(ra, dec, r):
        from astropy.io.votable import parse_single_table
        q = ("SELECT * FROM aavsovsx WHERE CONTAINS(POINT('ICRS',ra,dec),CIRCLE('ICRS',%.8f,%.8f,%.8f))=1"
             % (ra, dec, r))
        b = _http("https://heasarc.gsfc.nasa.gov/xamin/vo/tap/sync", method="POST",
                  data={"REQUEST": "doQuery", "LANG": "ADQL", "QUERY": q}, allow_404=False)
        return parse_single_table(io.BytesIO(b)).to_table().to_pandas()
    return _cone_cached("vsx_cone", tic, ra, dec, radius_arcsec, f)


GAIA_TABLES = {   # per-source Gaia DR3 tables gaia_table() may read; key = table, value = columns kept
    "nss_two_body_orbit": "source_id, nss_solution_type, period, period_error, eccentricity, "
                          "semi_amplitude_primary, semi_amplitude_primary_error, significance, goodness_of_fit",
    "nss_acceleration_astro": "source_id, nss_solution_type, significance, goodness_of_fit",
    "vari_classifier_result": "source_id, classifier_name, best_class_name, best_class_score",
    "vari_eclipsing_binary": "source_id, frequency, frequency_error, global_ranking",
    "astrophysical_parameters": "source_id, radius_flame, radius_flame_lower, radius_flame_upper, mass_flame, "
                                "mass_flame_lower, mass_flame_upper, teff_gspphot, teff_gspphot_lower, "
                                "teff_gspphot_upper, teff_gspspec, teff_gspspec_lower, teff_gspspec_upper, "
                                "logg_gspspec, flags_gspspec, evolstage_flame",
}


def gaia_table(source_ids, table):
    """Rows of one per-source Gaia DR3 table (GAIA_TABLES) for DR3 source_ids, batched 500 ids per query and
    cached forever, one small JSON per star. Returns {source_id (str): [row, ...]}; an empty list means the
    star is not in that table (a real 'no'), while an archive error raises FetchError (record UNMEASURED).
    Use DR3 ids (the `source_id` of gaia_for_tic()), never the TIC's DR2 GAIA column."""
    if table not in GAIA_TABLES:
        raise ValueError("gaia_table: unknown table %r (add it to GAIA_TABLES)" % table)
    single = np.ndim(source_ids) == 0
    ids = [source_ids] if single else list(source_ids)

    def chunk(c):
        df = _gaia_clean(_tap_csv(GAIA_TAP, "SELECT %s FROM gaiadr3.%s WHERE source_id IN (%s)"
                                  % (GAIA_TABLES[table], table, ",".join(c))))
        out = {i: {"rows": []} for i in c}
        for r in df.to_dict("records"):
            out[str(int(r["source_id"]))]["rows"].append(r)
        return out
    got = _json_cached_many(ids, "gaia_" + table, chunk, bucket=_gaia_bucket, valid=lambda r: "rows" in r)
    got = {k: v["rows"] for k, v in got.items()}
    return next(iter(got.values())) if single else got


def gaia_eb_cone(tic=None, ra=None, dec=None, radius_arcsec=120):
    """Gaia DR3 vari_eclipsing_binary sources near a target, with frequency, G and separation (arcsec):
    the query of tools/vetting_gates.query_eb_neighbours, cached. Pass the Gaia DR3 position as ra/dec."""
    def f(ra, dec, r):
        q = ("SELECT e.source_id, e.frequency, g.phot_g_mean_mag, "
             "DISTANCE(POINT('ICRS',g.ra,g.dec), POINT('ICRS',%.8f,%.8f))*3600 AS sep "
             "FROM gaiadr3.vari_eclipsing_binary AS e JOIN gaiadr3.gaia_source AS g ON e.source_id=g.source_id "
             "WHERE 1=CONTAINS(POINT('ICRS',g.ra,g.dec), CIRCLE('ICRS',%.8f,%.8f,%.8f)) ORDER BY sep"
             % (ra, dec, ra, dec, r))
        return _tap_csv(GAIA_TAP, q)
    return _cone_cached("gaia_eb_cone", tic, ra, dec, radius_arcsec, f)


LAMOST_URL = "https://vizier.cfa.harvard.edu/viz-bin/asu-tsv"   # CDS VizieR copy at Harvard (CDS often resets)
LAMOST_COLS = "ObsID,snrg,Teff,e_Teff,logg,e_logg,[Fe/H],e_[Fe/H],HRV,e_HRV,SubClass"


def _vizier_tsv(b, columns=()):
    """VizieR asu-tsv bytes -> DataFrame (drops # comments, the units row and the dashes row). No match:
    an empty frame with `columns`, so the cached copy still has a header."""
    import pandas as pd
    lines = [l for l in b.decode("utf-8", "replace").splitlines() if l and not l.startswith("#")]
    if len(lines) < 3:
        return pd.DataFrame(columns=list(columns))
    head = lines[0].split("\t")
    rows = [l.split("\t") for l in lines[3:] if l.strip()]
    df = pd.DataFrame(rows, columns=head)
    for c in df.columns:
        v = pd.to_numeric(df[c].str.strip(), errors="coerce")
        df[c] = v if v.notna().sum() >= df[c].str.strip().astype(bool).sum() else df[c].str.strip()
    return df


def lamost_cone(tic=None, ra=None, dec=None, radius_arcsec=3):
    """LAMOST DR5 low-resolution spectra (VizieR V/164/stellar5: AFGK stars, Teff, logg, [Fe/H], radial
    velocity HRV) within radius of a position, nearest first, one row per spectrum; _r = separation (arcsec).
    LAMOST covers the northern sky (dec > about -10). Cached; an outage raises FetchError."""
    def f(ra, dec, r):
        b = _http(LAMOST_URL, params={"-source": "V/164/stellar5", "-c": "%.7f %+.7f" % (ra, dec),
                                      "-c.rs": "%g" % (r * 3600), "-out": LAMOST_COLS, "-out.add": "_r",
                                      "-sort": "_r", "-out.max": "200"}, allow_404=False)
        if b.lstrip()[:1] == b"<":
            raise FetchError("VizieR returned HTML instead of TSV")
        return _vizier_tsv(b, ['_r'] + LAMOST_COLS.split(','))
    return _cone_cached("lamost_dr5_cone", tic, ra, dec, radius_arcsec, f)


PS1_URL = "https://catalogs.mast.stsci.edu/api/v0.1/panstarrs/dr2/mean.csv"
PS1_COLS = ("objID,raMean,decMean,nDetections,qualityFlag,gMeanPSFMag,rMeanPSFMag,iMeanPSFMag,zMeanPSFMag,"
            "yMeanPSFMag")


def ps1_cone(tic=None, ra=None, dec=None, radius_arcsec=42):
    """Pan-STARRS1 DR2 mean-object catalogue (MAST catalogs API) within radius, sources seen at least twice,
    nearest first; sep = separation (arcsec); -999 magnitudes become NaN. Covers dec > -30. Positions are at
    the mean PS1 epoch (about 2012). Cached; an outage raises FetchError."""
    import pandas as pd

    def f(ra, dec, r):
        b = _http(PS1_URL, params={"ra": "%.7f" % ra, "dec": "%.7f" % dec, "radius": "%.6f" % r,
                                   "nDetections.gte": "2", "pagesize": "50000",
                                   "columns": "[" + PS1_COLS + "]"}, allow_404=False)
        if b.lstrip()[:1] in (b"<", b"{"):
            raise FetchError("MAST Pan-STARRS returned no CSV")
        df = pd.read_csv(io.BytesIO(b)) if b.strip() else pd.DataFrame(columns=PS1_COLS.split(","))
        for c in PS1_COLS.split(","):
            if c.endswith("PSFMag"):
                df[c] = df[c].where(df[c] > -990)
        d = np.radians(df["decMean"].astype(float)); d0 = np.radians(dec)
        dra = np.radians(df["raMean"].astype(float) - ra)
        df["sep"] = np.degrees(np.arccos(np.clip(np.sin(d) * np.sin(d0) + np.cos(d) * np.cos(d0) * np.cos(dra),
                                                 -1, 1))) * 3600
        return df.sort_values("sep").reset_index(drop=True)
    return _cone_cached("ps1_dr2_cone", tic, ra, dec, radius_arcsec, f)


KEPLER_MATCH_ARCSEC = 4.0      # one Kepler pixel; Kepler and K2 targets this close to the TIC position
KEPLER_DIR = "https://archive.stsci.edu/missions/kepler/lightcurves/%s/%s/"
K2_DIR = "https://archive.stsci.edu/missions/k2/lightcurves/c%d/%s00000/%s000/"
BKJD_TO_BTJD = 2454833.0 - 2457000.0   # Kepler time (BJD - 2454833) to TESS time (BJD - 2457000)


def kepler_products(tic):
    """Kepler and K2 long-cadence light-curve files for a TIC star (official pipeline, PDCSAP), found by a MAST
    cone of one Kepler pixel around the TIC position. Cached forever (both missions are over); an outage raises
    FetchError. Returns a list of dicts: mission ('Kepler' or 'K2'), target (KIC or EPIC id), segment (quarter
    file stamp or campaign), url."""
    st = _store("kepler_products")
    key = "tic%d" % int(tic)
    hit = st.get(key)
    if hit is not None:
        return json.loads(hit[1])["products"]
    ra, dec = _coords(tic)
    req = {"service": "Mast.Caom.Cone", "format": "json", "pagesize": 2000,
           "params": {"ra": ra, "dec": dec, "radius": KEPLER_MATCH_ARCSEC / 3600.0}}
    b = _http("https://mast.stsci.edu/api/v0/invoke", method="POST", data={"request": json.dumps(req)},
              allow_404=False)
    out = json.loads(b)
    if out.get("status") != "COMPLETE":
        raise FetchError("MAST Caom cone: " + str(out.get("msg"))[:200])
    prods = []
    for r in out.get("data", []):
        oid = str(r.get("obs_id") or "")
        m = re.fullmatch(r"kplr(\d{9})_lc_Q\d+", oid)
        if r.get("obs_collection") == "Kepler" and m:
            kic = m.group(1)
            page = _http(KEPLER_DIR % (kic[:4], kic), allow_404=True) or b""
            for name in sorted(set(re.findall(rb"kplr%s-\d{13}_llc\.fits" % kic.encode(), page))):
                prods.append(dict(mission="Kepler", target=int(kic), segment=name.decode()[14:27],
                                  url=KEPLER_DIR % (kic[:4], kic) + name.decode()))
        m = re.fullmatch(r"ktwo(\d{9})-c(\d+)_lc", oid)
        if r.get("obs_collection") == "K2" and m:
            epic, c = m.group(1), int(m.group(2))
            prods.append(dict(mission="K2", target=int(epic), segment="c%d" % c,
                              url=K2_DIR % (c, epic[:4], epic[4:6]) + "ktwo%s-c%02d_llc.fits" % (epic, c)))
    seen, uniq = set(), []
    for p in prods:
        if p["url"] not in seen:
            seen.add(p["url"]); uniq.append(p)
    st.put_many({key: json.dumps({"products": uniq, "fetched_utc": _now()}).encode()}, flush=False)
    return uniq


def kepler_lc(tic):
    """Kepler and K2 long-cadence PDCSAP light curves for a TIC star, stacked: dict of arrays time (BTJD, the
    TESS time scale), flux and flux_err (each file divided by its median), quality, segment (index into
    meta['products']), plus .meta. None if Kepler and K2 never observed the star. Bulk data on local disk
    (BULK/lc/kepler/...); files that are missing in the archive are skipped and listed in meta['missing']."""
    from astropy.io import fits
    prods = kepler_products(tic)
    if not prods:
        return None
    path = _b("lc", "kepler", _bucket(tic), "tic%d.npz" % int(tic))
    if os.path.exists(path):
        try:
            with np.load(path) as z:
                meta = json.loads(str(z["_meta"]))
                if [p["url"] for p in meta["products"]] == [p["url"] for p in prods]:
                    out = LightCurve({k: z[k] for k in z.files if k != "_meta"})
                    out.meta = meta
                    return out
        except Exception:
            pass

    def one(i_p):
        i, p = i_p
        b = _http(p["url"])
        if b is None:
            return i, None
        with fits.open(io.BytesIO(b)) as h:
            d = h[1].data
            t = np.asarray(d["TIME"], float) + BKJD_TO_BTJD
            f = np.asarray(d["PDCSAP_FLUX"], float); e = np.asarray(d["PDCSAP_FLUX_ERR"], float)
            q = np.asarray(d["SAP_QUALITY"], np.int64)
        med = np.nanmedian(f[(q == 0) & np.isfinite(f)]) if np.isfinite(f).any() else np.nan
        return i, dict(time=t, flux=f / med, flux_err=e / med, quality=q, segment=np.full(len(t), i, np.int16))
    with ThreadPoolExecutor(min(8, len(prods))) as ex:
        got = list(ex.map(one, enumerate(prods)))
    parts = [c for _, c in got if c is not None]
    meta = dict(tic=int(tic), products=prods, missing=[prods[i]["url"] for i, c in got if c is None],
                fetched_utc=_now(), lccache_version=VERSION)
    if not parts:
        return None
    data = {k: np.concatenate([c[k] for c in parts]) for k in parts[0]}
    o = np.argsort(data["time"], kind="stable")
    data = {k: v[o] for k, v in data.items()}
    _save_npz(path, _meta=np.array(json.dumps(meta)), **data)
    out = LightCurve(data)
    out.meta = meta
    return out


KERVELLA_COLS = "GaiaEDR3,snrPMaH2EG3b,BinH2EG3b,dVt,e_dVt,M23au,M25au,RUWE"


def kervella_pma(source_ids):
    """Hipparcos-Gaia proper-motion anomaly (Kervella et al. 2022, VizieR J/A+A/657/A7/tablea1) for Gaia DR3
    source_ids (EDR3 ids are the same numbers). Only Hipparcos stars (roughly V < 11) are in it. A wobble of the
    star's motion between 1991 and 2016 means an unseen companion on a years-long orbit. Batched 100 ids per
    query, cached forever per star. Returns {source_id (str): row dict or None (not in the catalogue)}."""
    single = np.ndim(source_ids) == 0
    ids = [source_ids] if single else list(source_ids)

    def chunk(c):
        b = _http(LAMOST_URL, params={"-source": "J/A+A/657/A7/tablea1", "GaiaEDR3": "=" + ",".join(c),
                                      "-out": KERVELLA_COLS, "-out.max": "10000"}, allow_404=False)
        if b.lstrip()[:1] == b"<":
            raise FetchError("VizieR returned HTML instead of TSV")
        df = _vizier_tsv(b, KERVELLA_COLS.split(","))
        out = {i: {"row": None} for i in c}
        for r in df.to_dict("records"):
            k = str(int(r["GaiaEDR3"]))
            if k in out:
                out[k] = {"row": {kk: (None if v != v else v) for kk, v in r.items()}}
        return out
    got = _json_cached_many(ids, "kervella2022_pma", chunk, chunk=100, bucket=_gaia_bucket,
                            valid=lambda r: "row" in r)
    got = {k: v["row"] for k, v in got.items()}
    return next(iter(got.values())) if single else got


# ----------------------------------------------------------------------------
# whole-catalogue lists (TOI, CTOI, SPOC TCEs)
# ----------------------------------------------------------------------------
def _dated_list(name, url, max_age_days, params=None):
    import pandas as pd
    d = _p("lists", name)
    os.makedirs(d, exist_ok=True)
    have = sorted(n for n in os.listdir(d) if n.endswith(".csv"))
    if have and _age_days(os.path.join(d, have[-1])) <= max_age_days:
        path = os.path.join(d, have[-1])
    else:
        try:
            b = _http(url, params=params, allow_404=False)
        except FetchError:
            if not have:
                raise
            path = os.path.join(d, have[-1])
            print("lccache: %s download failed; using copy from %s" % (name, have[-1]))
        else:
            path = os.path.join(d, time.strftime("%Y-%m-%d", time.gmtime()) + ".csv")
            _atomic_write(path, b)
            for old in sorted(n for n in os.listdir(d) if n.endswith(".csv"))[:-2]:
                try:      # keep only the two newest copies (each is a few MB)
                    os.remove(os.path.join(d, old))
                except OSError:
                    pass
    df = pd.read_csv(path, comment="#", low_memory=False)
    df.attrs["file"] = path
    df.attrs["fetched_utc"] = datetime.fromtimestamp(os.path.getmtime(path), timezone.utc).isoformat()
    return df


def toi_table(max_age_days=1.0):
    """ExoFOP TOI list (refreshed if the newest copy is older than max_age_days).
    df.attrs['fetched_utc'] says how fresh it is; quote that date in any novelty claim."""
    return _dated_list("exofop_toi", "https://exofop.ipac.caltech.edu/tess/download_toi.php",
                       max_age_days, {"sort": "toi", "output": "csv"})


def ctoi_table(max_age_days=1.0):
    """ExoFOP community TOI (CTOI) list."""
    return _dated_list("exofop_ctoi", "https://exofop.ipac.caltech.edu/tess/download_ctoi.php",
                       max_age_days, {"sort": "ctoi", "output": "csv"})


TCE_KEY_COLS = ["tceid", "ticid", "tce_plnt_num", "sectors", "tce_file", "tce_period", "tce_period_err",
                "tce_time0bt", "tce_time0bt_err", "tce_duration", "tce_depth", "tce_depth_err", "tce_ror",
                "tce_impact", "tce_prad", "tce_num_transits", "tce_model_snr", "tce_max_mult_ev",
                "tce_max_sngle_ev", "tce_bin_oedp_stat", "tce_steff", "tce_sradius", "tce_dicco_msky",
                "tce_dicco_msky_err", "tce_ditco_msky", "tce_ditco_msky_err"]


def tce_tables(full=False, refresh_listing_days=30):
    """All SPOC DV TCE statistics (342k TCEs from 133 files), one DataFrame, 'tce_file' column.
    Default: the compact shared copy with the 26 most-used columns (period, epoch, depth, duration,
    SNR/MES, odd-even, centroid offsets...), 29 MB, no download. full=True: every column, from
    the raw files cached on this machine's local disk (downloaded once per machine, ~0.5 GB)."""
    import pandas as pd
    key = _p("lists", "spoc_tce_key.parquet")
    if not full and os.path.exists(key):
        return pd.read_parquet(key)
    d = _b("lists", "spoc_tce")
    os.makedirs(d, exist_ok=True)
    lst = _p("lists", "spoc_tce_listing.json")
    urls = _read_json(lst) if (os.path.exists(lst) and _age_days(lst) <= refresh_listing_days) else None
    if not urls:
        h = _http("https://archive.stsci.edu/tess/bulk_downloads/bulk_downloads_tce.html",
                  allow_404=False).decode()
        urls = []
        for u in sorted(set(re.findall(r'href="([^"]*dvr-tcestats\.csv)"', h))):
            if not u.startswith("http"):
                u = "https://archive.stsci.edu" + u if u.startswith("/") else \
                    "https://archive.stsci.edu/tess/bulk_downloads/" + u
            urls.append(u)
        _atomic_write(lst, json.dumps(urls).encode())

    def get(u):
        fn = os.path.join(d, u.split("/")[-1])
        if not os.path.exists(fn):
            _atomic_write(fn, _http(u, allow_404=False))
        try:
            t = pd.read_csv(fn, comment="#", low_memory=False).copy()
        except Exception:
            return None
        t["tce_file"] = os.path.basename(fn)
        return t
    with ThreadPoolExecutor(8) as ex:
        parts = [t for t in ex.map(get, urls) if t is not None]
    df = pd.concat(parts, ignore_index=True)
    if not os.path.exists(key) or _age_days(key) > refresh_listing_days:
        k = df[[c for c in TCE_KEY_COLS if c in df.columns]].copy()
        for c in k.columns:
            if c not in ("tceid", "sectors", "tce_file"):
                k[c] = pd.to_numeric(k[c], errors="coerce")
                if c not in ("ticid", "tce_plnt_num", "tce_period", "tce_time0bt"):
                    k[c] = k[c].astype("float32")
        buf = io.BytesIO()
        k.to_parquet(buf, compression="zstd", index=False)
        _atomic_write(key, buf.getvalue())
    return df if full else df[[c for c in TCE_KEY_COLS if c in df.columns]]


# ----------------------------------------------------------------------------
# which sectors cover a star (TESScut footprint service)
# ----------------------------------------------------------------------------
def sectors_observed(tic, max_age_days=SECTOR_LIST_MAX_AGE_DAYS):
    """Sorted list of TESS sectors whose full-frame images cover this star."""
    key = str(int(tic))
    st = _store("sectors")
    hit = st.get(key) or _legacy_read(_p("lookups", "sectors", _bucket(tic), key + ".json"))
    if hit is not None and (time.time() - hit[0]) / 86400.0 <= max_age_days:
        try:
            return json.loads(hit[1])["sectors"]
        except (ValueError, KeyError):
            pass
    ra, dec = _coords(tic)
    b = _http("https://mast.stsci.edu/tesscut/api/v0.1/sector",
              params={"ra": ra, "dec": dec, "radius": "0m"}, allow_404=False)
    res = json.loads(b)["results"]
    secs = sorted({int(x["sector"]) for x in res})
    cams = {int(x["sector"]): (int(x["camera"]), int(x["ccd"])) for x in res}
    st.put_many({key: json.dumps({"sectors": secs, "camera_ccd": cams, "ra": ra, "dec": dec,
                                  "fetched_utc": _now()}).encode()}, flush=False)
    return secs


# ----------------------------------------------------------------------------
# light curves: one compressed .npz bundle per (star, source), all sectors inside
# ----------------------------------------------------------------------------
_spoc_prefix_cache: dict = {}


def _spoc2min_prefix(sector):
    """('tess2018206045859', '0120') file-name parts for a 2-min sector, read from the first
    line of MAST's per-sector download script. One tiny file per sector, cached forever."""
    sector = int(sector)
    if sector in _spoc_prefix_cache:
        return _spoc_prefix_cache[sector]
    key = "s%04d" % sector
    st = _store("spoc2min_prefix")
    hit = st.get(key) or _legacy_read(_p("lookups", "spoc2min_prefix", key + ".json"))
    v = None
    if hit is not None:
        try:
            v = json.loads(hit[1])
        except ValueError:
            v = None
    if v is None:
        url = ("https://archive.stsci.edu/missions/tess/download_scripts/sector/"
               "tesscurl_sector_%d_lc.sh" % sector)
        try:
            head = _session().get(url, headers={"Range": "bytes=0-600"}, timeout=60)
        except requests.RequestException as e:
            raise FetchError(repr(e)[:200])
        if head.status_code == 404:
            v = {"prefix": None}            # sector has no 2-min data (yet)
        elif head.status_code not in (200, 206):
            raise FetchError("%s -> HTTP %d" % (url, head.status_code))
        else:
            m = re.search(r"(tess\d{13})-s(\d{4})-\d{16}-(\d{4})-s_lc\.fits", head.text)
            v = {"prefix": [m.group(1), m.group(3)] if m else None}
        if v["prefix"] is not None:          # don't remember "not released yet" forever
            st.put_many({key: json.dumps(v).encode()})
    _spoc_prefix_cache[sector] = v["prefix"]
    return v["prefix"]


def lc_url(tic, source, sector):
    z = "%016d" % int(tic)
    if source == "tess-spoc":
        return ("https://archive.stsci.edu/hlsps/tess-spoc/s%04d/target/%s/%s/%s/%s/"
                "hlsp_tess-spoc_tess_phot_%s-s%04d_tess_v1_lc.fits"
                % (sector, z[:4], z[4:8], z[8:12], z[12:], z, sector))
    if source == "qlp":
        return ("https://archive.stsci.edu/hlsps/qlp/s%04d/%s/%s/%s/%s/"
                "hlsp_qlp_tess_ffi_s%04d-%s_tess_v01_llc.fits"
                % (sector, z[:4], z[4:8], z[8:12], z[12:], sector, z))
    if source == "spoc2min":
        pre = _spoc2min_prefix(sector)
        if pre is None:
            return None
        return ("https://archive.stsci.edu/missions/tess/tid/s%04d/%s/%s/%s/%s/"
                "%s-s%04d-%s-%s-s_lc.fits" % (sector, z[:4], z[4:8], z[8:12], z[12:],
                                              pre[0], sector, z, pre[1]))
    raise ValueError("source must be one of %s" % (SOURCES,))


MAST_DOWNLOAD = "https://mast.stsci.edu/api/v0.1/Download/file?uri="


def mirror_url(url):
    """The same light-curve file through MAST's download API, or None.

    archive.stsci.edu sometimes refuses connections (28 Nov 2026: it reset every connection
    from cloud machines while mast.stsci.edu answered), so a failed fetch is retried here."""
    if not url:
        return None
    if url.startswith("https://archive.stsci.edu/hlsps/"):
        return MAST_DOWNLOAD + "mast:HLSP/" + url[len("https://archive.stsci.edu/hlsps/"):]
    if url.startswith("https://archive.stsci.edu/missions/tess/tid/"):
        return MAST_DOWNLOAD + "mast:TESS/product/" + url.rsplit("/", 1)[1]
    return None


AWS_OPEN_DATA = "https://stpubdata.s3.amazonaws.com/mast/hlsp/"


def aws_url(url):
    """The same light-curve file from the public AWS Open Data copy (no account), or None.

    Only the two HLSP pipelines are there (TESS-SPOC full-frame and QLP); the 2-minute SPOC files are not.
    The folder layout is the archive's own. 5 Dec 2026: 57 of 57 files tested were byte-identical to the
    archive's, and both sources agreed on which files exist."""
    if not url:
        return None
    for name in ("tess-spoc", "qlp"):
        pre = "https://archive.stsci.edu/hlsps/%s/" % name
        if url.startswith(pre):
            return AWS_OPEN_DATA + name + "/" + url[len(pre):]
    return None


def _http_lc(url):
    """Fetch a light-curve file; on an outage, try the MAST download API mirror, then the AWS copy.
    Each alternative is the same file, so which one answered never changes a result. If every route
    fails, the first error is raised (the measurement stays unmeasured)."""
    try:
        return _http(url)
    except FetchError as first:
        for alt in (mirror_url(url), aws_url(url)):
            if alt is None:
                continue
            try:
                return _http(alt, tries=2)
            except FetchError:
                continue
        raise first


_HDR_KEYS = ["SECTOR", "CAMERA", "CCD", "TESSMAG", "TEFF", "LOGG", "RADIUS", "RA_OBJ", "DEC_OBJ",
             "PMRA", "PMDEC", "TIMEDEL", "EXPOSURE", "CROWDSAP", "FLFRCSAP", "PDCVAR", "PDCMETHD",
             "CDPP0_5", "CDPP1_0", "CDPP2_0", "NUMBAND", "DATA_REL", "PROCVER", "FILEVER"]


def _parse_lc_fits(b):
    from astropy.io import fits
    with fits.open(io.BytesIO(b), memmap=False) as h:
        tab = h[1].data
        hdr = {}
        for hh in (h[0].header, h[1].header):
            for k in _HDR_KEYS:
                if k in hh and k not in hdr:
                    v = hh[k]
                    hdr[k] = v if isinstance(v, (int, float, str, bool)) else str(v)
        cols = {}
        for name in tab.columns.names:
            a = np.asarray(tab[name])
            if a.ndim != 1 or a.dtype.kind not in "fiub":
                continue
            key = name.lower()
            if key == "time":
                cols[key] = a.astype(np.float64)
            elif a.dtype.kind == "f":
                cols[key] = a.astype(np.float32)
            else:
                cols[key] = a.astype(np.int32)
        ap = np.asarray(h[2].data).astype(np.int32) if len(h) > 2 and h[2].data is not None else None
    return cols, hdr, ap


class LightCurve(dict):
    """dict of numpy arrays (time [BTJD], sector, quality, flux columns ...) plus .meta."""
    meta: dict

    @property
    def sectors(self):
        return sorted(self.meta.get("sectors_ok", []))

    def good(self):
        """Copy restricted to QUALITY == 0 and finite time (most searches want this)."""
        q = np.ones(len(self["time"]), bool) if "time" in self else np.zeros(0, bool)
        if "quality" in self:
            q &= self["quality"] == 0
        if "time" in self:
            q &= np.isfinite(self["time"])
        out = LightCurve({k: v[q] for k, v in self.items()})
        out.meta = self.meta
        return out

    def to_pandas(self):
        import pandas as pd
        return pd.DataFrame(dict(self))


def lc_path(tic, source):
    """Local-disk path of a star's bundle (bulk data is per machine, see BULK)."""
    return _b("lc", source, _bucket(tic), "tic%d.npz" % int(tic))


def _read_bundle(path, tries=3):
    for k in range(tries):          # retry: a file being replaced can vanish briefly
        try:
            with np.load(path, allow_pickle=False) as z:
                meta = json.loads(str(z["_meta"]))
                data = {k: z[k] for k in z.files if not k.startswith("_")}
            break
        except (FileNotFoundError, OSError, ValueError, KeyError):
            if k == tries - 1:
                raise
            time.sleep(0.3 * (k + 1))
    meta["per_sector"] = {int(k): v for k, v in meta.get("per_sector", {}).items()}
    return data, meta


def _remote_bundle(tic, source, path):
    """Fetch a star's bundle from the optional shared copy into `path`. True only if a valid bundle for
    this exact star and source was saved; any failure returns False (the archive is used instead)."""
    if not REMOTE:
        return False
    url = "%s/lc/%s/%s/tic%d.npz" % (REMOTE, source, _bucket(tic), int(tic))
    try:
        r = _session().get(url, timeout=60)
        if r.status_code != 200 or not r.content:
            return False
        with np.load(io.BytesIO(r.content), allow_pickle=False) as z:
            meta = json.loads(str(z["_meta"]))
            if int(meta.get("tic", -1)) != int(tic) or meta.get("source") != source or "time" not in z.files:
                return False
        _atomic_write(path, r.content)
        return True
    except Exception:
        return False


def lightcurve(tic, source="tess-spoc", sectors=None, refresh=False, workers=8):
    """All cadences for one star from one pipeline, every sector stacked, from the shared cache.

    source: 'tess-spoc' (SPOC FFI light curves, 200 s-30 min), 'spoc2min' (SPOC 2-min targets),
            'qlp' (MIT Quick-Look Pipeline FFI light curves).
    sectors: None = every sector whose images cover the star; or a list of sector numbers.
    Only sectors never tried before are downloaded. Sectors with no file (404) are remembered.
    Returned arrays keep EVERY cadence; use .good() for QUALITY==0, or filter yourself.
    Raises FetchError if an archive is down (nothing is cached for the failed sectors)."""
    if source not in SOURCES:
        raise ValueError("source must be one of %s" % (SOURCES,))
    tic = int(tic)
    path = lc_path(tic, source)
    want = sorted(set(int(s) for s in (sectors if sectors is not None else sectors_observed(tic))))
    data, meta = {}, {"tic": tic, "source": source, "sectors_ok": [], "sectors_none": [],
                      "per_sector": {}, "apertures": {}}
    if not os.path.exists(path) and not refresh:
        _remote_bundle(tic, source, path)
    if os.path.exists(path) and not refresh:
        try:
            data, meta = _read_bundle(path)
        except Exception:
            data, meta = {}, dict(meta)        # corrupt/partial file: refetch
    # forget "no file" answers older than NONE_RETRY_DAYS: pipelines release sectors late
    nt = meta.setdefault("none_checked", {})
    stale = [s for s in meta["sectors_none"] if time.time() - nt.get(str(s), 0) > NONE_RETRY_DAYS * 86400]
    meta["sectors_none"] = [s for s in meta["sectors_none"] if s not in stale]
    tried = set(meta["sectors_ok"]) | set(meta["sectors_none"])
    todo = [s for s in want if s not in tried]
    if todo:
        def one(s):
            u = lc_url(tic, source, s)
            if u is None:
                return s, u, None
            b = _http_lc(u)
            return s, u, (None if b is None else _parse_lc_fits(b))
        with ThreadPoolExecutor(min(workers, len(todo))) as ex:
            got = list(ex.map(one, todo))          # FetchError propagates: nothing written
        # merge with what is in the bundle now (another thread may have added sectors)
        if os.path.exists(path):
            try:
                d2, m2 = _read_bundle(path)
                if set(m2["sectors_ok"]) | set(m2["sectors_none"]) > tried:
                    data, meta = d2, m2
            except Exception:
                pass
        rows = []
        chunks = [data] if data else []
        for s, u, res in got:
            if s in meta["sectors_ok"]:
                continue
            if res is None:
                if s not in meta["sectors_none"]:
                    meta["sectors_none"].append(s)
                meta.setdefault("none_checked", {})[str(s)] = time.time()
                rows.append(dict(tic=tic, source=source, sector=s, status="none", n_points=0,
                                 path="", fetched_utc=_now(), url=u or ""))
                continue
            cols, hdr, ap = res
            if s in meta["sectors_none"]:
                meta["sectors_none"].remove(s)
            cols["sector"] = np.full(len(cols["time"]), s, np.int16)
            chunks.append(cols)
            meta["sectors_ok"].append(s)
            meta["per_sector"][s] = hdr
            if ap is not None:
                data_ap = ap
                meta.setdefault("apertures", {})[str(s)] = {"shape": list(data_ap.shape)}
                cols["_ap_%d" % s] = data_ap          # kept out of the cadence arrays below
            rows.append(dict(tic=tic, source=source, sector=s, status="ok",
                             n_points=len(cols["time"]), path="BULK/" + os.path.relpath(path, BULK),
                             fetched_utc=_now(), url=u))
        aps = {}
        for c in chunks:
            for k in [k for k in c if k.startswith("_ap_")]:
                aps[k] = c.pop(k)
        keys = sorted(set().union(*[set(c) for c in chunks])) if chunks else []
        merged = {}
        for k in keys:
            parts = []
            for c in chunks:
                n = len(c["time"])
                if k in c:
                    parts.append(c[k])
                else:   # column missing in that sector: fill with NaN / -1
                    proto = next(cc[k] for cc in chunks if k in cc)
                    parts.append(np.full(n, np.nan if proto.dtype.kind == "f" else -1, proto.dtype))
            merged[k] = np.concatenate(parts)
        if "time" in merged:
            o = np.argsort(merged["time"], kind="stable")
            merged = {k: v[o] for k, v in merged.items()}
        data = merged
        old_aps = {}
        if os.path.exists(path):
            try:
                with np.load(path) as z:
                    old_aps = {k: z[k] for k in z.files if k.startswith("_ap_")}
            except Exception:
                pass
        old_aps.update(aps)
        meta["sectors_ok"] = sorted(set(meta["sectors_ok"]))
        meta["sectors_none"] = sorted(set(meta["sectors_none"]))
        meta["fetched_utc"] = _now()
        meta["lccache_version"] = VERSION
        m_out = dict(meta)
        m_out["per_sector"] = {str(k): v for k, v in meta["per_sector"].items()}
        _save_npz(path, _meta=np.array(json.dumps(m_out)), **data, **old_aps)
        _record(rows)
    sel = np.isin(data["sector"], want) if (sectors is not None and "sector" in data) else None
    out = LightCurve({k: (v[sel] if sel is not None else v) for k, v in data.items()})
    out.meta = meta
    return out


def aperture(tic, source, sector):
    """The pipeline's aperture/bitmask image for one sector (from the light-curve file)."""
    with np.load(lc_path(tic, source)) as z:
        k = "_ap_%d" % int(sector)
        return z[k] if k in z.files else None


def lightcurves(tics, source="tess-spoc", workers=8, sector_workers=4, on_error="skip"):
    """Many stars in parallel. Yields (tic, LightCurve or None, error string or None).
    Cache hits cost one file read; misses download. Errors are reported, never cached."""
    def one(t):
        try:
            return t, lightcurve(t, source, workers=sector_workers), None
        except Exception as e:
            if on_error == "raise":
                raise
            return t, None, repr(e)[:300]
    with ThreadPoolExecutor(workers) as ex:
        yield from ex.map(one, tics)


def prefetch_lookups(tics, workers=16):
    """Warm TIC rows and sector lists for many stars (cheap; do this before a big run)."""
    tic_info(list(tics))
    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(lambda t: _safe(sectors_observed, t), tics))
    flush_packs()


def _safe(f, *a):
    try:
        return f(*a)
    except Exception as e:
        return e


# ----------------------------------------------------------------------------
# TESScut pixel cutouts: raw FITS kept as delivered, one file per (star, sector, size)
# ----------------------------------------------------------------------------
def tesscut(tic, sectors=None, size=15, workers=3):
    """Paths of TESScut FFI cutout FITS files (size x size pixels) for each sector.
    Open them with astropy.io.fits as usual. Returns {sector: path}; sectors with no
    cutout are absent. TESScut is slow (often 10-60 s per sector), so this is where the
    cache saves the most time."""
    tic = int(tic)
    ra, dec = _coords(tic)
    want = sorted(int(s) for s in (sectors if sectors is not None else sectors_observed(tic)))
    d = _b("tesscut", _bucket(tic), "tic%d" % tic)
    out, todo = {}, []
    for s in want:
        f = os.path.join(d, "s%04d_%dx%d.fits" % (s, size, size))
        if os.path.exists(f):
            out[s] = f
        elif not os.path.exists(f + ".none"):
            todo.append((s, f))

    def one(sf):
        s, f = sf
        u = "https://mast.stsci.edu/tesscut/api/v0.1/astrocut"
        b = _http(u, params={"ra": ra, "dec": dec, "x": size, "y": size, "sector": s}, timeout=900)
        if b is None or len(b) < 100:
            _atomic_write(f + ".none", b"")
            return s, None, 0
        zf = zipfile.ZipFile(io.BytesIO(b))
        names = [n for n in zf.namelist() if n.endswith(".fits")]
        if not names:
            _atomic_write(f + ".none", b"")
            return s, None, 0
        _atomic_write(f, zf.read(names[0]))
        return s, f, 1
    rows = []
    if todo:
        with ThreadPoolExecutor(min(workers, len(todo))) as ex:
            for s, f, ok in ex.map(one, todo):
                if f:
                    out[s] = f
                rows.append(dict(tic=tic, source="tesscut%d" % size, sector=s,
                                 status="ok" if ok else "none", n_points=0,
                                 path=("BULK/" + os.path.relpath(f, BULK)) if f else "", fetched_utc=_now(),
                                 url="tesscut ra=%.6f dec=%.6f" % (ra, dec)))
        _record(rows)
    return dict(sorted(out.items()))


# ----------------------------------------------------------------------------
# anything else (Gaia epoch photometry, a paper's table, a one-off catalogue ...)
# ----------------------------------------------------------------------------
def cached_url(url, relpath, max_age_days=None, params=None):
    """Download url once into ROOT/other/<relpath> and return the local path.
    Re-downloads only if max_age_days is set and the copy is older."""
    path = _p("other", relpath)
    if os.path.exists(path) and (max_age_days is None or _age_days(path) <= max_age_days):
        return path
    b = _http(url, params=params)
    if b is None:
        raise FileNotFoundError(url)
    _atomic_write(path, b)
    return path


def cached_file(relpath, make, max_age_days=None):
    """Generic: if ROOT/other/<relpath> exists return it, else call make() -> bytes, save, return path."""
    path = _p("other", relpath)
    if os.path.exists(path) and (max_age_days is None or _age_days(path) <= max_age_days):
        return path
    _atomic_write(path, make())
    return path


def status():
    """Short human summary of what is in the cache."""
    df = index()
    if df.empty:
        return "cache is empty"
    ok = df[df.status == "ok"]
    lines = ["%d star-sector light curves cached (%d stars)" % (len(ok), ok.tic.nunique())]
    for src, g in ok.groupby("source"):
        lines.append("  %-10s %6d sectors  %5d stars" % (src, len(g), g.tic.nunique()))
    return "\n".join(lines)
