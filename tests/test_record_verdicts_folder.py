"""transit.record finds the shared verdicts table through transit.data.SHARED. Commit 991f7dc (one lccache, 29 Nov
2026) removed that name and every Recorder made without vd= crashed with ImportError (seen in TTS-0096, 30 Nov
2026). go-red: without SHARED in transit.data this test fails the same way."""
from transit import data, record


def test_recorder_finds_the_shared_verdicts_table(tmp_path, monkeypatch):
    (tmp_path / 'verdicts.py').write_text('WHERE = "shared folder"\n')
    monkeypatch.setattr(data, 'SHARED', str(tmp_path))
    assert record._vd().WHERE == 'shared folder'


def test_shared_folder_name_is_still_there():
    assert isinstance(data.SHARED, str) and data.SHARED
