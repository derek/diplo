"""One result type for every gate and test: Check(test, outcome, value, cut, reason).

outcome is 'pass', 'fail' or 'unmeasured'. A test that could not be measured (no data, NaN,
archive down) is 'unmeasured', and `all_pass` treats unmeasured as not passing.
"""
import math
from dataclasses import dataclass, field, asdict

PASS, FAIL, UNMEASURED, INFO = 'pass', 'fail', 'unmeasured', 'info'


@dataclass
class Check:
    test: str                 # gate or test id, e.g. 'C9' or 'pixel.host'
    outcome: str              # pass | fail | unmeasured | info
    value: object = None
    cut: str = ''
    reason: str = ''
    extra: dict = field(default_factory=dict)

    def __post_init__(self):
        if self.outcome not in (PASS, FAIL, UNMEASURED, INFO):
            raise ValueError(f'bad outcome {self.outcome!r}')

    @property
    def passed(self):
        return self.outcome == PASS

    def as_dict(self):
        d = asdict(self)
        d['value'] = jsonable(d['value'])
        d['extra'] = {k: jsonable(v) for k, v in d['extra'].items()}
        return d


def num(x):
    """float, or NaN for anything missing, boolean or non-numeric."""
    if x is None or isinstance(x, bool):
        return math.nan
    try:
        return float(x)
    except (TypeError, ValueError):
        return math.nan


def ok(x):
    """True for a finite number."""
    x = num(x)
    return x == x and not math.isinf(x)


def compare(test, x, op, cut, reason=''):
    """A numeric gate: unmeasured if x is not finite, otherwise pass/fail on `x op cut`."""
    label = f'{op} {cut}'
    if not ok(x):
        return Check(test, UNMEASURED, None, label, reason or 'value missing or not finite')
    x = num(x)
    if op == '>':
        r = x > cut
    elif op == '>=':
        r = x >= cut
    elif op == '<':
        r = x < cut
    elif op == '<=':
        r = x <= cut
    elif op == 'between':
        r = cut[0] < x < cut[1]
    elif op == 'abs<':
        r = abs(x) < cut
    elif op == '==':
        r = x == cut
    else:
        raise ValueError(f'unknown operator {op!r}')
    return Check(test, PASS if r else FAIL, x, label, reason)


# Lines a tool prints when a service it needs was down and it carried on without it. A captured log holding
# one of these means the result was computed on less than it should have been: unmeasured, never a pass.
OUTAGE_PHRASES = ('down for maintenance', 'service unavailable', 'temporarily unavailable', 'bad gateway',
                  'gateway time-out', 'gateway timeout', 'connection refused', 'connection reset',
                  'max retries exceeded', 'read timed out', 'too many requests')


def outage_in(text, extra=()):
    """The first outage phrase found in a captured log (lower-cased match), or None."""
    low = (text or '').lower()
    for p in tuple(OUTAGE_PHRASES) + tuple(extra):
        if p.lower() in low:
            return p
    return None


def all_pass(checks):
    return bool(checks) and all(c.outcome in (PASS, INFO) for c in checks) and any(c.outcome == PASS for c in checks)


def first_failure(checks):
    """The first check that is not a pass (fail or unmeasured), or None."""
    return next((c for c in checks if c.outcome not in (PASS, INFO)), None)


def jsonable(v):
    try:
        import numpy as np
        if isinstance(v, np.generic):
            v = v.item()
        if isinstance(v, np.ndarray):
            v = v.tolist()
    except ImportError:
        pass
    if isinstance(v, float) and v != v:
        return None
    if isinstance(v, (list, tuple)):
        return [jsonable(x) for x in v]
    if isinstance(v, dict):
        return {k: jsonable(x) for k, x in v.items()}
    return v
