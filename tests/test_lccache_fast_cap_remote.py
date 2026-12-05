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


def test_aws_url_maps_only_the_hlsp_pipelines(lc):
    u = ('https://archive.stsci.edu/hlsps/tess-spoc/s0027/target/0000/0000/3869/9429/'
         'hlsp_tess-spoc_tess_phot_0000000038699429-s0027_tess_v1_lc.fits')
    assert lc.aws_url(u) == ('https://stpubdata.s3.amazonaws.com/mast/hlsp/tess-spoc/s0027/target/0000/0000/3869/9429/'
                             'hlsp_tess-spoc_tess_phot_0000000038699429-s0027_tess_v1_lc.fits')
    q = 'https://archive.stsci.edu/hlsps/qlp/s0027/0000/0000/3869/9429/x.fits'
    assert lc.aws_url(q).startswith('https://stpubdata.s3.amazonaws.com/mast/hlsp/qlp/s0027/')
    assert lc.aws_url('https://archive.stsci.edu/missions/tess/tid/s0027/a.fits') is None
    assert lc.aws_url(None) is None


def test_fallback_order_and_all_routes_down_is_an_error(lc, monkeypatch):
    u = 'https://archive.stsci.edu/hlsps/tess-spoc/s0001/target/0000/0000/0000/0007/f.fits'
    asked = []

    def fake(url, **kw):
        asked.append(url)
        if url.startswith('https://stpubdata'):
            return b'bytes'
        raise lc.FetchError('down')
    monkeypatch.setattr(lc, '_http', fake)
    assert lc._http_lc(u) == b'bytes'
    assert asked[0] == u and 'mast.stsci.edu' in asked[1] and asked[2].startswith('https://stpubdata')

    def alldown(url, **kw):
        raise lc.FetchError('down')
    monkeypatch.setattr(lc, '_http', alldown)
    with pytest.raises(lc.FetchError):        # never a pass: nothing measured
        lc._http_lc(u)
