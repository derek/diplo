"""Rule files: how a report turns measurements into a tier (named by `rules:` in a config, docs/CONFIG.md).

A rule file only reads the measurements. It can never move a cutoff or change a measurement, so the test table is
the same whatever rules are used, and with no rules at all (the neutral report). DIPLO ships no rules of its own:
the Transit Trials project keeps its rules, rules/gauntlet.yaml, in its own repository, and that file's comments
explain the format (a copy for DIPLO's tests is tests/data/gauntlet.yaml). One safeguard is DIPLO's, not the file's: a tier that
counts as a pass is never given while a test that could rule the signal out was not measured (or the deep tests did
not run). Such a rule is skipped and the next one is tried.
"""
import ast
import hashlib
import os
import re

import yaml

from .outcome import FAIL, UNMEASURED

NAMES = ('quick_failed', 'quick_unmeasured', 'below_noise_cutoff', 'deep_run', 'deep_ruled_out', 'deep_failed',
         'deep_why', 'deep_unmeasured', 'deep_unmeasured_share', 'fpp_measured', 'fpp', 'fpp_runs', 'fpp_line',
         'fpp_pct', 'fpp_line_pct')
OUTCOMES = ('pass', 'unmeasured', 'fail')


class RulesError(ValueError):
    """A rule file that can't be used, with a plain reason."""


def load(path):
    """A RuleSet from the path of a .yaml rule file."""
    if not os.path.isfile(path):
        raise RulesError(f'no rule file at {path!r}: give the path of a .yaml rule file (for example the Transit '
                         'Trials project\'s rules/gauntlet.yaml)')
    with open(path, 'rb') as fh:
        raw = fh.read()
    try:
        d = yaml.safe_load(raw)
    except yaml.YAMLError as ex:
        raise RulesError(f'{path} is not valid YAML: {ex}') from None
    return RuleSet(d, path=os.path.abspath(path), sha256=hashlib.sha256(raw).hexdigest())


class RuleSet:
    def __init__(self, d, path='', sha256=''):
        if not isinstance(d, dict):
            raise RulesError(f'{path}: a rule file is a YAML mapping with name, version, tiers and rules')
        for key in ('name', 'version', 'tiers', 'rules'):
            if key not in d:
                raise RulesError(f'{path}: missing {key!r}')
        self.name, self.version, self.description = str(d['name']), d['version'], d.get('description', '')
        self.path, self.sha256 = path, sha256
        self.tiers = d['tiers']
        if not isinstance(self.tiers, dict) or not self.tiers:
            raise RulesError(f'{path}: tiers must list at least one tier')
        for k, t in self.tiers.items():
            if not isinstance(t, dict) or 'name' not in t:
                raise RulesError(f'{path}: tier {k!r} needs a name')
            if t.get('outcome', 'unmeasured') not in OUTCOMES:
                raise RulesError(f'{path}: tier {k!r} outcome must be one of {", ".join(OUTCOMES)}')
        self.rules = []
        for i, r in enumerate(d['rules'] or []):
            if not isinstance(r, dict) or r.get('tier') not in self.tiers:
                raise RulesError(f'{path}: rule {i + 1} must name one of the tiers ({", ".join(self.tiers)})')
            when = r.get('when', True)
            self.rules.append(dict(tier=r['tier'], when=_compile(when, f'{path}: rule {i + 1}'),
                                   text=str(when), why=str(r.get('why', ''))))
        if not self.rules:
            raise RulesError(f'{path}: rules must list at least one rule')

    def record(self):
        """What results.json and the report say about these rules."""
        return dict(name=self.name, version=self.version, sha256=self.sha256, file=os.path.basename(self.path),
                    path=self.path)

    def tier_name(self, key):
        return self.tiers[key]['name']

    def outcome(self, key):
        return {'pass': 'pass', 'fail': FAIL, 'unmeasured': UNMEASURED}[self.tiers[key].get('outcome', 'unmeasured')]

    def apply(self, cheap, deep, above_cut, deep_cal):
        """(tier key, one-line reason) for one signal."""
        values, words = facts(cheap, deep, above_cut, deep_cal)
        unmeasured = values['quick_unmeasured'] or values['deep_unmeasured'] or not values['deep_run']
        for r in self.rules:
            if not _true(r['when'], values):
                continue
            if self.tiers[r['tier']].get('counts_as_pass') is not False and unmeasured:
                continue        # DIPLO's own rule: something not measured never counts as a pass
            try:
                why = r['why'].format_map(words)
            except (KeyError, ValueError, TypeError, IndexError):
                why = r['why']
            return r['tier'], why
        raise RulesError(f'{self.path}: no rule matched this signal; end the rules with one whose when is true')


def facts(cheap, deep, above_cut, deep_cal):
    """The measurements a rule can use: (values for `when`, words for `why`)."""
    from .cli import plain_list
    from .pipeline import overall
    cheap = [c for c in cheap if c is not None]
    q_fail = [c.test for c in cheap if c.outcome == FAIL and c.test != 'search.sde']
    q_unm = [c.test for c in cheap if c.outcome == UNMEASURED]
    below = (not above_cut) or any(c.outcome == FAIL and c.test == 'search.sde' for c in cheap)
    d_fail, d_unm, share, d_why, ruled = [], [], 0.0, '', False
    tri, line = None, float(((deep_cal or {}).get('triceratops') or {}).get('validate_below', float('nan')))
    if deep is not None:
        verdict, why = overall(deep, deep_cal)
        out = set(deep_cal['kill_tests']) | set(deep_cal.get('rule_out_tests') or {})
        if verdict == 'fail':
            ruled, d_why = True, why
            d_fail = [c.test for c in deep if c.outcome == FAIL and c.test in out]
        kill = set(deep_cal['kill_tests'])
        k = [c for c in deep if c.test in kill]
        d_unm = [c.test for c in k if c.outcome == UNMEASURED]
        share = len(d_unm) / len(k) if k else 0.0
        tri = next((c for c in deep if c.test == 'fpp.triceratops'), None)
    measured = tri is not None and tri.outcome != UNMEASURED and tri.value is not None
    fpp = float(tri.value) if measured else None
    runs = len((tri.extra or {}).get('runs') or []) if measured else 0
    values = dict(quick_failed=len(q_fail), quick_unmeasured=len(q_unm), below_noise_cutoff=below,
                  deep_run=deep is not None, deep_ruled_out=ruled, deep_failed=len(d_fail), deep_why=d_why,
                  deep_unmeasured=len(d_unm), deep_unmeasured_share=share, fpp_measured=measured, fpp=fpp,
                  fpp_runs=runs, fpp_line=line, fpp_pct=None if fpp is None else 100 * fpp, fpp_line_pct=100 * line)
    words = dict(values, quick_failed=plain_list(q_fail), quick_unmeasured=plain_list(q_unm),
                 deep_failed=plain_list(d_fail), deep_unmeasured=plain_list(d_unm))
    return values, words


# --- the small language of `when` -------------------------------------------------------------------------------
_OPS = {ast.Lt: lambda a, b: a < b, ast.LtE: lambda a, b: a <= b, ast.Gt: lambda a, b: a > b,
        ast.GtE: lambda a, b: a >= b, ast.Eq: lambda a, b: a == b, ast.NotEq: lambda a, b: a != b}


def _compile(when, where):
    if isinstance(when, bool):
        return ast.Constant(when)
    if isinstance(when, (int, float)):
        return ast.Constant(bool(when))
    text = re.sub(r'\btrue\b', 'True', re.sub(r'\bfalse\b', 'False', str(when).strip()))
    try:
        tree = ast.parse(text, mode='eval').body
    except SyntaxError:
        raise RulesError(f'{where}: cannot read when: {when!r}') from None
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id not in NAMES:
            raise RulesError(f'{where}: unknown measurement {node.id!r} (known: {", ".join(NAMES)})')
        if not isinstance(node, (ast.BoolOp, ast.And, ast.Or, ast.UnaryOp, ast.Not, ast.Compare, ast.Name, ast.Load,
                                 ast.Constant, ast.USub) + tuple(_OPS)):
            raise RulesError(f'{where}: when may only use measurements, numbers, and/or/not and comparisons: {when!r}')
    return tree


def _true(node, v):
    return bool(_eval(node, v))


def _eval(node, v):
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        return v[node.id]
    if isinstance(node, ast.UnaryOp):
        x = _eval(node.operand, v)
        return (not x) if isinstance(node.op, ast.Not) else (None if x is None else -x)
    if isinstance(node, ast.BoolOp):
        vals = (_eval(x, v) for x in node.values)
        return all(vals) if isinstance(node.op, ast.And) else any(vals)
    if isinstance(node, ast.Compare):
        left = _eval(node.left, v)
        for op, right_node in zip(node.ops, node.comparators):
            right = _eval(right_node, v)
            try:
                if not _OPS[type(op)](left, right):
                    return False
            except TypeError:           # a measurement that is missing (None) makes the comparison false
                return False
            left = right
        return True
    raise RulesError('unsupported expression')
