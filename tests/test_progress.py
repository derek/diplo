"""The progress bar only displays: it never changes a result, and it only moves forward."""
import io

from transit import progress as P


class Log(io.StringIO):
    def isatty(self):
        return False


def percents(text):
    return [int(line.split('%')[0].split(']')[1]) for line in text.splitlines() if '%' in line]


def test_bar_only_moves_forward_and_ends_at_100():
    out = Log()
    with P.Progress(stream=out, steps=P.SEARCH + P.DEEP + ['triceratops']) as bar:
        for s in P.SEARCH:
            bar.done(s)
        bar.plan(P.DEEP)                      # TRICERATOPS turned out not to be needed
        bar.done('star_fit_shape'); bar.done('pixels'); bar.done('ffi_tce')   # some steps skipped
    p = percents(out.getvalue())
    assert p == sorted(p) and p[-1] == 100, p
    assert out.getvalue().rstrip().endswith('done')


def test_quiet_prints_messages_without_a_bar(capsys):
    out = Log()
    with P.Progress(stream=out, enabled=False) as bar:
        bar.log('TIC 1: downloading'); bar.done('download')
    assert out.getvalue() == ''
    assert capsys.readouterr().out == 'TIC 1: downloading\n'


def test_go_red_a_failed_run_does_not_claim_done():
    out = Log()
    try:
        with P.Progress(stream=out) as bar:
            bar.done('download')
            raise RuntimeError('archive down')
    except RuntimeError:
        pass
    assert 'done' not in out.getvalue().splitlines()[-1]
