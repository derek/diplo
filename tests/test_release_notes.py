"""Full release notes (scripts/release_notes.py): pure pieces, offline."""
import importlib.util
import pathlib
import pytest

spec = importlib.util.spec_from_file_location(
    'release_notes', pathlib.Path(__file__).resolve().parent.parent / 'scripts' / 'release_notes.py')
rn = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rn)

ROADMAP = """
| Release | What it changes | State |
| --- | --- | --- |
| 0.5 | A sky check | Built |
| 0.6 | The mirror test | Graded |
| 0.7 | TRICERATOPS guard | Built |
| 0.8 | Exposure times | Planned |
| 1.0 | After review | Waiting |

### 0.6: pulsating stars, the "mirror test" (new)

First paragraph. See [docs/MIRROR.md](docs/MIRROR.md).

Second paragraph.

### 0.7: next
"""
SC = ('**Deep scorecard: nothing worse** ([run](http://x))\n\n| Metric | a |\n| --- | --- |\n'
      '| `a` | 1 | 1 | same |\n| `b` | 1 | 2 | better |\n')
TW = ('### Release benchmark: 0.5.0 → 0.6.0\n\n| Science | 0.5.0 | 0.6.0 | |\n|---|---:|---:|---|\n| found | 4 | 4 | |\n\n'
      '| median seconds per star (without archive lookups) | 80 | 113 | +41% |\n'
      '| change star by star, same machine (median) | | | +9% |\n- speed: slower\n')


def info(**kw):
    d = dict(tag='v0.6.0', repo='derek/diplo', prev='v0.5.0', rcs=['v0.6.0-rc1'], roadmap=ROADMAP,
             subjects=['feat: the mirror test (#60)', 'fix(ci): a crash (#57)', 'chore: start the 0.6.0 release candidates',
                       'docs: plan (#52)'], scorecard_comment=SC, trackway_comment=TW, release_pr=69)
    d.update(kw)
    return d


def test_versions():
    tags = ['v0.5.0', 'v0.6.0-rc1', 'v0.6.0', 'v0.5.1-rc1']
    assert rn.previous_official('v0.6.0', tags) == 'v0.5.0'
    assert rn.candidates_of('v0.6.0', tags) == ['v0.6.0-rc1']


def test_classify_drops_bookkeeping():
    assert rn.classify('chore: start the 0.6.0 release candidates') is None
    assert rn.classify('feat(x): the thing (#59)') == ('New', 'The thing', 59)


def test_full_notes_have_every_section():
    n = rn.build(info())
    for part in ['## DIPLO 0.6.0: pulsating stars', 'First paragraph', '(https://github.com/derek/diplo/blob/main/docs/MIRROR.md)',
                 '1 of 2 scorecard lines', '[#60](https://github.com/derek/diplo/pull/60)', '113 s now (+41%)',
                 '## What is next', '**0.7**', '**0.8**', 'v0.6.0-rc1', 'compare/v0.5.0...v0.6.0']:
        assert part in n, part
    assert 'Second paragraph' not in n and '1.0' not in n.split('## What is next')[1].split('##')[0]


def test_missing_evidence_is_said_not_hidden():
    n = rn.build(info(scorecard_comment=None, trackway_comment=None))
    assert 'not found' in n and 'No Trackway comment' in n


def test_banned_words_fail_go_red():
    with pytest.raises(ValueError):
        rn.build(info(subjects=['feat: planet confirmed by the search (#1)']))
