"""A progress bar for the `diplo` command (display only: it never changes a result).

Each step gets a fixed share of the bar, from how long it took on typical stars (TIC 38699429 and
TIC 278139343, 28 Nov 2026). The percentage is therefore a rough guide: steps that download data run slower
when the archives are busy. The step names are exact. "Minutes left" scales the remaining shares by how fast
this run has gone so far.

On a terminal the bar redraws in place once a second; otherwise (a log file) one line is printed per step.
"""
import sys
import threading
import time

# step name -> (plain words, typical seconds)
STEPS = {
    'download': ('downloading light curves and star data', 30),
    'search': ('searching the light curve', 150),
    'search_null': ('searching the upside-down light curve', 150),
    'star_fit_shape': ('fitting the dip shape', 90),
    'pixels': ('pixel test (TESS images)', 450),
    'aperture': ('own photometry', 10),
    'leo': ('LEO-Vetter', 5),
    'holdout': ('held-out data check', 2),
    'gaia_flags': ('Gaia checks', 3),
    'kepler': ('Kepler/K2 check', 50),
    'ffi_tce': ("NASA's detection reports", 1),
    'triceratops': ('TRICERATOPS false-positive score', 600),
    'report': ('writing the report', 5),
}
SEARCH = ['download', 'search', 'search_null']
DEEP = ['star_fit_shape', 'pixels', 'aperture', 'leo', 'holdout', 'gaia_flags', 'kepler', 'ffi_tce']


def _mmss(sec):
    sec = max(0, int(round(sec)))
    return f'{sec // 60}:{sec % 60:02d}'


class Progress:
    """plan(steps) sets the steps still to come; done(name) marks a step (and any skipped before it) finished."""

    def __init__(self, stream=None, enabled=True, width=20, steps=None):
        self.stream = stream or sys.stderr
        self.enabled = enabled
        self.tty = enabled and hasattr(self.stream, 'isatty') and self.stream.isatty()
        self.width = width
        # plan for the longest likely run, so the bar only ever jumps forward when a step turns out not to be needed
        self.steps = list(steps if steps is not None else SEARCH + DEEP + ['triceratops']) + ['report']
        self.finished = set()
        self.start = self.step_start = time.time()
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = None
        self._shown = ''

    # --- the plan --------------------------------------------------------------------------------------------
    def plan(self, steps):
        """Replace the steps not yet finished with `steps` (then 'report')."""
        with self._lock:
            kept = [s for s in self.steps if s in self.finished]
            self.steps = kept + [s for s in steps if s not in self.finished] + ['report']
        self._draw(new_line=not self.tty)

    def current(self):
        return next((s for s in self.steps if s not in self.finished), None)

    def fraction(self):
        total = sum(STEPS[s][1] for s in self.steps)
        done = sum(STEPS[s][1] for s in self.steps if s in self.finished)
        return done / total if total else 1.0

    def seconds_left(self):
        done = sum(STEPS[s][1] for s in self.steps if s in self.finished)
        left = sum(STEPS[s][1] for s in self.steps if s not in self.finished)
        if done <= 0:
            return left
        return left * (time.time() - self.start) / done

    # --- events ----------------------------------------------------------------------------------------------
    def done(self, name):
        with self._lock:
            if name in self.steps:
                for s in self.steps[:self.steps.index(name) + 1]:   # steps skipped before it count as done
                    self.finished.add(s)
            self.step_start = time.time()
        self._draw(new_line=not self.tty)

    def log(self, msg):
        """Print a message line without breaking the bar."""
        if not self.enabled:
            print(msg)
            return
        with self._lock:
            if self.tty and self._shown:
                self.stream.write('\r' + ' ' * len(self._shown) + '\r')
            self.stream.write(msg + '\n')
            self._shown = ''
        self._draw()

    def line(self):
        frac = self.fraction()
        cur = self.current()
        n = int(round(frac * self.width))
        bar = '#' * n + '-' * (self.width - n)
        words = STEPS[cur][0] if cur else 'done'
        here = f' ({_mmss(time.time() - self.step_start)})' if cur else ''
        left = f'  ~{max(1, round(self.seconds_left() / 60))} min left' if cur else ''
        return f'[{bar}] {100 * frac:3.0f}%  {words}{here}{left}'

    def _draw(self, new_line=False):
        if not self.enabled:
            return
        with self._lock:
            text = self.line()
            if self.tty:
                pad = max(0, len(self._shown) - len(text))
                self.stream.write('\r' + text + ' ' * pad)
                self._shown = text
            elif new_line and text != self._shown:
                self.stream.write(text + '\n')
                self._shown = text
            self.stream.flush()

    # --- the ticker ------------------------------------------------------------------------------------------
    def __enter__(self):
        if self.tty:
            self._thread = threading.Thread(target=self._tick, daemon=True)
            self._thread.start()
        self._draw(new_line=True)
        return self

    def _tick(self):
        while not self._stop.wait(1.0):
            self._draw()

    def __exit__(self, *exc):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2)
        if self.enabled and exc[0] is None:
            with self._lock:
                self.finished.update(self.steps)
            self._draw(new_line=True)
        if self.tty and self._shown:
            self.stream.write('\n')
            self.stream.flush()
        return False
