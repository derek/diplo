"""What the `diplo` command shows while it runs (display only: nothing here changes a result).

Each finished step stays on screen with its result in plain words:

    ✓ passed   ✗ failed (with the reason)   ? not measured   · information only

with the time it took, then a running "so far" line and, at the bottom, a bar with the step in progress, a rough
percentage and the minutes left. Long steps report their own progress ("run 3 of 5").

The percentage comes from how long each step took on typical stars (TIC 38699429 and TIC 278139343,
28 Nov 2026), so it is a guide: steps that download data run slower when the archives are busy. The step names
and results are exact: they are the same outcomes the report writes at the end.

On a terminal the bar redraws in place once a second and results are coloured (NO_COLOR turns colour off);
in a log file (not a terminal) there is no bar or colour, only the result lines.
"""
import os
import shutil
import sys
import threading
import time

from .outcome import PASS, FAIL, UNMEASURED, INFO

# step name -> (label shown in the result line, words shown on the bar while it runs, typical seconds)
STEPS = {
    'download': ('data', 'downloading light curves and star data', 30),
    'search': ('search', 'searching the light curve', 150),
    'search_null': ('upside down', 'searching the upside-down light curve', 150),
    'quick': ('quick tests', 'quick tests', 3),
    'star_fit_shape': ('shape vs star', 'fitting the dip shape', 90),
    'pixels': ('on this star', 'pixel test (TESS images)', 450),
    'aperture': ('own photometry', 'own photometry', 10),
    'leo': ('LEO-Vetter', 'LEO-Vetter', 5),
    'holdout': ('held-out data', 'held-out data check', 2),
    'gaia_flags': ('Gaia', 'Gaia checks', 3),
    'kepler': ('Kepler/K2', 'Kepler/K2 check', 50),
    'ffi_tce': ('NASA reports', "NASA's detection reports", 1),
    'triceratops': ('TRICERATOPS', 'TRICERATOPS false-positive score', 3000),   # 20 runs of ~2.5 min (deep_tests n_runs)
    'report': ('report', 'writing the report', 5),
}
# step name -> one plain sentence on what the step just did and why (printed after its result line unless --brief):
# the narration for people new to planet hunting, and for an AI helper to pass along while a hunt runs.
EXPLAIN = {
    'download': "Fetched the star's brightness, measured by TESS every few minutes for weeks at a time, and its size "
                'and temperature from star catalogues.',
    'search': 'Folded the brightness record at thousands of possible orbit lengths, looking for a dip that comes back '
              'at the same interval, as a planet passing in front of its star would.',
    'search_null': 'Ran the same search on the brightness record turned upside down. Real dips cannot appear there, so '
                   'whatever it finds shows how strong a "signal" plain noise can make on this star: a real one must beat it.',
    'quick': 'Quick tests: do odd and even dips match (a pair of stars often gives two different eclipses)? Is there '
             'a second, fainter dip halfway round? Is the dip a sensible length for this star? Is it already known?',
    'star_fit_shape': "Fitted a planet's dip shape: a planet gives a rounded dip whose length matches the star's size; "
                      'two stars grazing each other give a V shape.',
    'pixels': "Looked at TESS's images, pixel by pixel, to see whether the dimming sits on this star or on a "
              'neighbour that shares its pixels.',
    'aperture': "Measured the star's brightness again with our own method, to check the dip is not made by how "
                'NASA added up the pixels.',
    'leo': 'Asked LEO-Vetter, an independent vetting tool written by other astronomers, for a second opinion.',
    'holdout': 'Hid part of the data, found the dip in the rest, and checked it turns up where predicted in the hidden part.',
    'gaia_flags': "Checked the Gaia space telescope's measurements of the star: is it really two stars, or near a "
                  'known eclipsing pair?',
    'kepler': 'Checked whether the older Kepler or K2 telescopes also watched this star.',
    'ffi_tce': "Checked NASA's own detection reports for this star.",
    'triceratops': 'TRICERATOPS worked out how likely it is that something other than a planet makes this dip.',
}
SEARCH = ['download', 'search', 'search_null', 'quick']
DEEP = ['star_fit_shape', 'pixels', 'aperture', 'leo', 'holdout', 'gaia_flags', 'kepler', 'ffi_tce']

SYMBOL = {PASS: '✓', FAIL: '✗', UNMEASURED: '?', INFO: '·'}
COLOUR = {PASS: '32', FAIL: '31', UNMEASURED: '33', INFO: '2'}     # green, red, yellow, dim

_active = None          # the Progress now on screen, so long steps can report inside themselves (note())


def hide_library_notices():
    """Hide notices that libraries print about their own code, never about the star (display only): the
    "invalid escape sequence" SyntaxWarnings Python 3.12+ prints the first time it compiles pytransit and
    batman, the pkg_resources deprecation notice, and lightkurve's missing optional submodule."""
    import warnings
    warnings.filterwarnings('ignore', category=SyntaxWarning)
    warnings.filterwarnings('ignore', message='.*pkg_resources is deprecated.*')
    warnings.filterwarnings('ignore', message='.*tpfmodel submodule is not available.*')


def note(text, done=None, step=None):
    """Report progress inside a long step, e.g. note('run 3 of 5', done=2/5, step='triceratops'): `done` is the
    part of the step already finished, which sharpens the percentage and minutes left. `step` names the step
    running, so steps skipped before it (e.g. a check not needed for this star) stop being counted as the one in
    progress. Does nothing when no bar is shown."""
    bar = _active
    if bar is not None:
        if step is not None:
            bar.begin(step)
        bar.sub = text
        if done is not None:
            bar.step_done = max(0.0, min(1.0, float(done)))
        bar._draw()


def _mmss(sec):
    sec = max(0, int(round(sec)))
    return f'{sec // 60}:{sec % 60:02d}'


def _plain(test):
    from .report import PLAIN
    return PLAIN.get(test, (test,))[0]


def _short(reason, n=90):
    reason = ' '.join(str(reason or '').split())
    for lead in ('Recorded only, not part of the verdict. ', 'not measured: '):
        reason = reason.replace(lead, '')
    return reason if len(reason) <= n else reason[:n - 1].rstrip() + '…'


def summarize(checks, rules=True):
    """[(outcome, text)] for the result lines of one step: one line for what passed, then each failure, then
    each test not measured (or, if nothing was judged, one line of information)."""
    checks = [c for c in checks if c is not None]
    fails = [c for c in checks if c.outcome == FAIL]
    unm = [c for c in checks if c.outcome == UNMEASURED]
    passes = [c for c in checks if c.outcome == PASS]
    infos = [c for c in checks if c.outcome == INFO]
    out = []
    ok, bad = ('passed', 'failed') if rules else ('within the cutoff', 'outside the cutoff')
    if passes:
        names = [_plain(c.test) for c in passes]
        n = len(checks) - len(infos)
        out.append((PASS, f'{_plain(passes[0].test)}: {_short(passes[0].reason) or ok}' if len(checks) - len(infos) == 1
                    else f'{len(passes)} of {n} {"passed" if rules else "within their cutoffs"}: ' + _short(', '.join(names), 80)))
    out += [(FAIL, f'{_plain(c.test)} {bad}: {_short(c.reason) or "see the report"}') for c in fails]
    out += [(UNMEASURED, f'{_plain(c.test)}: not measured ({_short(c.reason, 70) or "no reason given"})') for c in unm]
    if not out:
        out = [(INFO, _short(infos[0].reason) or 'information only')] if infos else [(INFO, 'nothing to judge')]
    return out


def step_outcome(checks):
    """The symbol for a whole step: failed if anything failed, else not measured, else passed, else information."""
    oc = {c.outcome for c in checks if c is not None}
    return next((o for o in (FAIL, UNMEASURED, PASS) if o in oc), INFO)


class Progress:
    """plan(steps) sets the steps still to come; done(name, ...) finishes a step and prints its result."""

    def __init__(self, stream=None, enabled=True, width=20, steps=None, colour=None, rules=False, explain=False):
        self.stream = stream or sys.stderr
        self.enabled = enabled
        self.tty = enabled and hasattr(self.stream, 'isatty') and self.stream.isatty()
        self.colour = (self.tty and not os.environ.get('NO_COLOR')) if colour is None else colour
        self.width = width
        # plan for the longest likely run, so the bar only ever jumps forward when a step turns out not to be needed
        self.steps = list(steps if steps is not None else SEARCH + DEEP + ['triceratops']) + ['report']
        self.finished = set()
        self.start = self.step_start = time.time()
        self.sub = ''
        self.step_done = 0.0     # part of the current step finished, when the step reports it (note(done=...))
        self.seen = []           # every check shown so far, for the "so far" line
        self.rules = rules       # None: neutral, the running line counts results instead of naming a tier
        self.explain = explain   # print each step's plain sentence (EXPLAIN) after its result line
        self.explained = set()
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._thread = None
        self._shown = ''

    # --- the plan --------------------------------------------------------------------------------------------
    def plan(self, steps):
        """Replace the steps not yet finished with `steps` (then 'report')."""
        with self._lock:
            kept = [s for s in self.steps if s in self.finished]
            self.steps = kept + [s for s in steps if s not in self.finished] + ['report']
        self._draw()

    def begin(self, name):
        """Mark `name` as the step running now: the steps planned before it were skipped and count as done."""
        with self._lock:
            if name in self.steps and self.current() != name:
                for s in self.steps[:self.steps.index(name)]:
                    self.finished.add(s)
                self.step_done = 0.0

    def current(self):
        return next((s for s in self.steps if s not in self.finished), None)

    def _done_weight(self):
        cur = self.current()
        return (sum(STEPS[s][2] for s in self.steps if s in self.finished)
                + (STEPS[cur][2] * self.step_done if cur else 0))

    def fraction(self):
        total = sum(STEPS[s][2] for s in self.steps)
        return self._done_weight() / total if total else 1.0

    def seconds_left(self):
        cur = self.current()
        later = sum(STEPS[s][2] for s in self.steps if s not in self.finished and s != cur)
        done = sum(STEPS[s][2] for s in self.steps if s in self.finished)
        pace = (self.step_start - self.start) / done if done > 0 else 1.0     # real seconds per typical second
        if cur and self.step_done > 0:          # the step says how far it is: finish it at its own pace
            here = (time.time() - self.step_start) * (1 - self.step_done) / self.step_done
        else:
            here = max(0.0, STEPS[cur][2] * pace - (time.time() - self.step_start)) if cur else 0.0
        return here + later * pace

    # --- printing --------------------------------------------------------------------------------------------
    def _paint(self, text, code):
        return f'\033[{code}m{text}\033[0m' if self.colour else text

    def _write_line(self, text):
        """Print a lasting line above the bar."""
        with self._lock:
            if self.tty and self._shown:
                self.stream.write('\r\033[K')
            self.stream.write(text + '\n')
            self._shown = ''
            self.stream.flush()
        self._draw()

    def log(self, msg):
        """Print a message line without breaking the bar (plain print when the display is off)."""
        if not self.enabled:
            print(msg)
            return
        self._write_line(msg)

    def header(self, text):
        if self.enabled:
            self._write_line(self._paint(text, '1'))

    def result(self, label, outcome, text, secs=None):
        """One result line: symbol, label, plain words, time taken."""
        if not self.enabled:
            return
        cols = shutil.get_terminal_size((100, 24)).columns if self.tty else 10 ** 6
        when = f'  {_mmss(secs)}' if secs is not None else ''
        line = f'{SYMBOL[outcome]} {label:<14} {text}'
        if len(line) + len(when) > cols - 1:
            line = line[:cols - 2 - len(when)] + '…'
        line = (line + ' ' * (cols - 1 - len(line) - len(when)) if self.tty else line) + when
        self._write_line(self._paint(line, COLOUR[outcome]))

    def so_far(self):
        """What has come out so far, as counts (display only). No running tier: the tier, if any, comes from the
        rule file at the end of the run."""
        judged = [c for c in self.seen if c.outcome in (FAIL, UNMEASURED) and c.test != 'search.sde']
        fails = [c for c in judged if c.outcome == FAIL]
        unm = [c for c in judged if c.outcome == UNMEASURED]
        bad, ok = ('failed', 'nothing failed') if self.rules else ('outside the cutoff', 'every test within its cutoff')
        bits = ([f'{len(fails)} {bad} (' + ', '.join(dict.fromkeys(_plain(c.test) for c in fails)) + ')']
                if fails else []) + ([f'{len(unm)} not measured'] if unm else [])
        return (FAIL if fails else UNMEASURED if unm else PASS), 'so far: ' + ('; '.join(bits) or ok)

    # --- events ----------------------------------------------------------------------------------------------
    def done(self, name, checks=None, text=None, outcome=None, so_far=None):
        """Finish a step. With `checks`, print their result lines; with `text`, print that one line.
        so_far: print the running tier after it (default: when this step failed or left a test not measured)."""
        with self._lock:
            secs = time.time() - self.step_start
            if name in self.steps:
                for s in self.steps[:self.steps.index(name) + 1]:   # steps skipped before it count as done
                    self.finished.add(s)
            self.step_start = time.time()
            self.sub = ''
            self.step_done = 0.0
        label = STEPS.get(name, (name,))[0]
        checks = [c for c in (checks or []) if c is not None]
        self.seen += checks
        if text is not None:
            self.result(label, outcome or step_outcome(checks) if checks else (outcome or PASS), text, secs)
        elif checks:
            for i, (oc, words) in enumerate(summarize(checks, self.rules)):
                self.result(label if i == 0 else '', oc, words, secs if i == 0 else None)
        if text is not None or checks:
            self.explain_step(name)
        if so_far if so_far is not None else any(c.outcome in (FAIL, UNMEASURED) for c in checks
                                                  if c.test != 'search.sde'):
            oc, words = self.so_far()
            if self.enabled:
                self._write_line(self._paint('  ' + words, COLOUR[oc]))
        self._draw()

    def explain_step(self, name):
        """Print the step's plain sentence (EXPLAIN) once, when explanations are on."""
        if self.enabled and self.explain and name in EXPLAIN and name not in self.explained:
            self.explained.add(name)
            self._write_line(self._paint('    ' + EXPLAIN[name], '2'))

    def line(self):
        frac = self.fraction()
        cur = self.current()
        n = int(round(frac * self.width))
        bar = '#' * n + '-' * (self.width - n)
        words = STEPS[cur][1] if cur else 'done'
        if cur and self.sub:
            words += f': {self.sub}'
        here = f' ({_mmss(time.time() - self.step_start)})' if cur else ''
        left = f'  ~{max(1, round(self.seconds_left() / 60))} min left' if cur else ''
        return f'[{bar}] {100 * frac:3.0f}%  {words}{here}{left}'

    def _draw(self):
        if not self.tty:
            return
        with self._lock:
            cols = shutil.get_terminal_size((100, 24)).columns
            text = self.line()[:cols - 1]
            self.stream.write('\r\033[K' + text)
            self._shown = text
            self.stream.flush()

    # --- the ticker ------------------------------------------------------------------------------------------
    def __enter__(self):
        global _active
        _active = self
        if self.tty:
            self._thread = threading.Thread(target=self._tick, daemon=True)
            self._thread.start()
        self._draw()
        return self

    def _tick(self):
        while not self._stop.wait(1.0):
            self._draw()

    def __exit__(self, *exc):
        global _active
        _active = None
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2)
        if self.enabled and exc[0] is None:
            with self._lock:
                self.finished.update(self.steps)
                self.sub = ''
            if self.tty:
                self._draw()
            else:
                self.stream.write('done\n')
        if self.tty and self._shown:
            self.stream.write('\n')
            self.stream.flush()
        return False
