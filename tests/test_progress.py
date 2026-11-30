"""The progress bar only displays: it never changes a result, and it only moves forward."""
import io

from transit import progress as P


class Log(io.StringIO):
    def isatty(self):
        return False


def test_bar_only_moves_forward_and_ends_at_100():
    bar = P.Progress(stream=Log(), steps=P.SEARCH + P.DEEP + ['triceratops'])
    seen = [bar.fraction()]
    for s in P.SEARCH:
        bar.done(s); seen.append(bar.fraction())
    bar.plan(P.DEEP); seen.append(bar.fraction())           # TRICERATOPS turned out not to be needed
    for s in ('star_fit_shape', 'pixels', 'ffi_tce'):        # some steps skipped
        bar.done(s); seen.append(bar.fraction())
    bar.done('report'); seen.append(bar.fraction())
    assert seen == sorted(seen) and seen[-1] == 1.0, seen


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
    assert 'done' not in out.getvalue()


def test_each_step_shows_its_result_and_a_failure_gives_the_reason():
    from transit.outcome import Check
    out = Log()
    with P.Progress(stream=out) as bar:
        bar.done('download', text='3 TESS sectors')
        bar.done('pixels', [Check('pixel.host', 'fail', 1.0, '', 'the dip comes from a star 23" away'),
                            Check('pixel.centroid', 'info', 1.0, '', '')])
    text = out.getvalue()
    assert '✗ on this star' in text and '23" away' in text
    assert 'so far: 1 outside the cutoff (Dip is on this star)' in text     # counts, never a running tier (0.2)


def test_go_red_not_measured_is_shown_and_counted():
    from transit.outcome import Check
    out = Log()
    with P.Progress(stream=out) as bar:
        bar.done('star_fit_shape', [Check('stellar.density_match', 'pass', 0.5, '', 'fits'),
                                    Check('shape.radius_ratio', 'unmeasured', None, '', 'light curve too noisy')])
    text = out.getvalue()
    assert '? ' in text and 'not measured (light curve too noisy)' in text
    assert 'so far: 1 not measured' in text and 'Strong' not in text and 'within its cutoff' not in text


def test_notes_inside_a_step_only_reach_the_bar():
    out = Log()
    with P.Progress(stream=out) as bar:
        P.note('run 2 of 5')
        assert bar.sub == 'run 2 of 5'
    P.note('after the run: ignored')          # no bar on screen: does nothing


def test_note_with_step_skips_steps_not_run():
    """A step not needed for this star (e.g. NASA's reports) must not hold the bar while TRICERATOPS runs."""
    import io
    from transit import progress as pg
    p = pg.Progress(stream=io.StringIO(), steps=['leo', 'ffi_tce', 'triceratops'])
    with p:
        p.done('leo')
        before = p.fraction()
        pg.note('run 10 of 20', done=0.5, step='triceratops')
        assert p.current() == 'triceratops'
        assert p.fraction() > before + 0.4
