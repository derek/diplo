"""The shared index may hold plain .csv and gzipped .csv.gz parts; both must be read, and the
merged index can be written gzipped (LCCACHE_INDEX_GZIP=1). Writing stays plain by default."""
import gzip
import importlib.util
import os

import pytest

import transit                                                    # noqa: E402

# CI runs the tests against the installed package (lccache.py is installed next to the transit folder).
TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(transit.__file__)))


@pytest.fixture
def lc(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location('lccache_under_test', os.path.join(TOOLS, 'lccache.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, 'ROOT', str(tmp_path / 'shared'))
    monkeypatch.setattr(mod, 'INDEX_GZIP', False)
    return mod


def _rows(lc_mod, tics, stamp):
    out = []
    for t in tics:
        out.append({'tic': str(t), 'gaia_dr3': '', 'source': 'tess-spoc', 'sector': '1', 'status': 'ok',
                    'n_points': '100', 'path': 'BULK/lc/%d.npz' % t, 'fetched_utc': stamp,
                    'url': 'https://example.invalid/%d' % t, 'note': ''})
    return out


def _write_part(lc_mod, rows, name, gz):
    import csv, io
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=lc_mod._INDEX_COLS, extrasaction='ignore')
    w.writeheader()
    for r in rows:
        w.writerow(r)
    data = buf.getvalue().encode()
    if gz:
        data = gzip.compress(data)
    lc_mod._atomic_write(os.path.join(lc_mod.ROOT, 'index', 'parts', name), data)


def test_reader_takes_plain_and_gzipped_parts(lc):
    _write_part(lc, _rows(lc, [1, 2], '2026-12-01T00:00:00Z'), '20261201T000000-a-1-000001.csv', gz=False)
    _write_part(lc, _rows(lc, [3, 4], '2026-12-02T00:00:00Z'), '20261202T000000-b-1-000002.csv.gz', gz=True)
    df = lc.index()
    assert sorted(df['tic'].tolist()) == ['1', '2', '3', '4']


def test_merge_writes_gzip_when_switched_on_and_reads_back_the_same(lc, monkeypatch):
    _write_part(lc, _rows(lc, range(10, 20), '2026-12-01T00:00:00Z'), '20261201T000000-a-1-000003.csv', gz=False)
    _write_part(lc, _rows(lc, range(20, 30), '2026-12-01T01:00:00Z'), '20261201T010000-a-1-000004.csv', gz=False)
    before = sorted(lc.index()['tic'].tolist())
    monkeypatch.setattr(lc, 'INDEX_GZIP', True)
    rows, merged_from = lc.compact_index()
    assert merged_from == 2 and rows == 20
    names = os.listdir(os.path.join(lc.ROOT, 'index', 'parts'))
    assert [n for n in names if '-merged-' in n and n.endswith('.csv.gz')]
    assert not [n for n in names if n.endswith('.csv')]          # the inputs were removed after the merge
    assert sorted(lc.index()['tic'].tolist()) == before


def test_merge_stays_plain_by_default(lc):
    _write_part(lc, _rows(lc, [5], '2026-12-01T00:00:00Z'), '20261201T000000-a-1-000005.csv', gz=False)
    _write_part(lc, _rows(lc, [6], '2026-12-01T00:00:00Z'), '20261201T000000-a-1-000006.csv', gz=False)
    lc.compact_index()
    names = os.listdir(os.path.join(lc.ROOT, 'index', 'parts'))
    assert [n for n in names if '-merged-' in n and n.endswith('.csv') and not n.endswith('.csv.gz')]
