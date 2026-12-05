"""0.8.1 speed work: the cache size check must not walk the whole folder on every write, the cap must
still be enforced, and the optional shared copy (LCCACHE_REMOTE) may only help: a miss, an outage or a
file for the wrong star is ignored and the archive is used. Nothing here changes a science result."""
import importlib.util
import io
import json
import os

import numpy as np
import pytest

import transit                                                    # noqa: E402

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(transit.__file__)))


@pytest.fixture
def lc(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location('lccache_fastcap_test', os.path.join(TOOLS, 'lccache.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, 'ROOT', str(tmp_path / 'shared'))
    monkeypatch.setattr(mod, 'BULK', str(tmp_path / 'bulk'))
    os.makedirs(mod.ROOT)
    os.makedirs(mod.BULK)
    return mod


def test_writes_do_not_walk_the_folder(lc, monkeypatch):
    calls = []
    real = lc._dir_bytes
    monkeypatch.setattr(lc, '_dir_bytes', lambda top: (calls.append(top), real(top))[1])
    for i in range(5):
        lc._atomic_write(os.path.join(lc.ROOT, 'other', 'f%d' % i), b'x' * 1000)
    assert len(calls) == 1                       # one first count, then the counter file is used


def test_cap_is_still_enforced(lc, monkeypatch):
    monkeypatch.setattr(lc, 'SHARED_CAP_BYTES', 10_000)
    lc._atomic_write(os.path.join(lc.ROOT, 'a'), b'x' * 6000)
    with pytest.raises(lc.CacheFullError):
        lc._atomic_write(os.path.join(lc.ROOT, 'b'), b'x' * 6000)
    assert not os.path.exists(os.path.join(lc.ROOT, 'b'))


def _bundle(tic, source):
    buf = io.BytesIO()
    meta = {'tic': tic, 'source': source, 'sectors_ok': [1], 'sectors_none': [], 'per_sector': {}}
    np.savez_compressed(buf, _meta=np.array(json.dumps(meta)), time=np.arange(3.0))
    return buf.getvalue()


class _Resp:
    def __init__(self, code, content=b''):
        self.status_code, self.content = code, content


def _fake_session(lc, monkeypatch, resp):
    class S:
        def get(self, url, timeout=0):
            if isinstance(resp, Exception):
                raise resp
            return resp
    monkeypatch.setattr(lc, '_session', lambda: S())
    monkeypatch.setattr(lc, 'REMOTE', 'https://cache.invalid')


def test_remote_off_by_default(lc):
    assert lc._remote_bundle(1, 'tess-spoc', os.path.join(lc.BULK, 'x.npz')) is False


def test_remote_hit_is_saved(lc, monkeypatch):
    _fake_session(lc, monkeypatch, _Resp(200, _bundle(7, 'tess-spoc')))
    p = lc.lc_path(7, 'tess-spoc')
    assert lc._remote_bundle(7, 'tess-spoc', p) is True
    assert os.path.exists(p)


@pytest.mark.parametrize('resp', [_Resp(404), _Resp(500), _Resp(200, b'junk'), _Resp(200, _bundle(8, 'tess-spoc')),
                                  _Resp(200, _bundle(7, 'qlp')), OSError('down')])
def test_remote_problems_fall_back_to_the_archive(lc, monkeypatch, resp):
    _fake_session(lc, monkeypatch, resp)
    p = lc.lc_path(7, 'tess-spoc')
    assert lc._remote_bundle(7, 'tess-spoc', p) is False      # wrong star, wrong source, junk, outage: ignored
    assert not os.path.exists(p)
