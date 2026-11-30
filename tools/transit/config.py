"""Run configs: one file says what a run does, how it is judged and how it is reported (diplo TIC... --config full).

Design: docs/CONFIG.md. A config picks which steps run, which frozen cutoff files they use (by name, never numbers),
the rules that turn measurements into a tier (none, or a rule file: transit/ruleset.py) and the reporters that write
the output. The configs that ship with DIPLO (transit/configs/<name>_v<N>.yaml) are frozen: a change is a new version
file. Every result records the config's name, version and fingerprint (SHA-256 over the config, every config it
extends and its rule file), so two runs made with different files can never be mixed up.

DIPLO's own safeguards hold whatever a config says: something not measured never counts as a pass, a step left out
is "not run" (never passed), and a cutoff file must be one of the frozen, registered files that ship with DIPLO.
"""
import csv
import hashlib
import os
import re

import yaml

from .paths import CAL_DIR

FORMAT = 1                   # the config language this DIPLO reads
SHIPPED = os.path.abspath(os.path.join(os.path.dirname(__file__), 'configs'))
DEFAULT = 'full'
KEYS = {'format', 'name', 'version', 'extends', 'description', 'steps', 'cutoffs', 'rules', 'reporters'}
STEPS = ('search', 'quick_tests', 'deep_tests', 'triceratops')
REQUIRED_STEPS = ('search', 'quick_tests')         # every run searches and runs the quick tests (for now)
CUTOFF_FAMILIES = {'periodic': 'periodic_gates', 'deep': 'deep_tests'}
REPORTERS = ('plain-english', 'json', 'case-yaml')
ALWAYS = ('json',)           # results.json is always written: every other output is rebuilt from it


class ConfigError(ValueError):
    """A config that can't be used, with a plain reason."""


def shipped():
    """{name: [versions]} of the configs that ship with DIPLO."""
    out = {}
    for f in sorted(os.listdir(SHIPPED)):
        m = re.fullmatch(r'(.+)_v(\d+)\.yaml', f)
        if m:
            out.setdefault(m.group(1), []).append(int(m.group(2)))
    return {k: sorted(v) for k, v in out.items()}


def _resolve(ref, base_dir=None):
    """A config reference -> (path, shipped?). 'full' = the newest shipped full; 'full@1' = that version exactly;
    anything else is a path (relative to base_dir when given, e.g. the config that extends it)."""
    m = re.fullmatch(r'([A-Za-z0-9_-]+)(?:@(\d+))?', str(ref))
    if m and m.group(1) in shipped():
        versions = shipped()[m.group(1)]
        v = int(m.group(2)) if m.group(2) else versions[-1]
        if v not in versions:
            raise ConfigError(f'no version {v} of the {m.group(1)} config (shipped: '
                              + ', '.join(f'{m.group(1)}@{x}' for x in versions) + ')')
        return os.path.join(SHIPPED, f'{m.group(1)}_v{v}.yaml'), True
    path = ref if os.path.isabs(str(ref)) or base_dir is None else os.path.join(base_dir, str(ref))
    if not os.path.isfile(path):
        raise ConfigError(f'no config called {ref!r}: give a shipped name ({", ".join(shipped())}) or the path of a '
                          '.yaml config file')
    return os.path.abspath(path), False


def _sha(path):
    with open(path, 'rb') as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def _registry():
    """{file name: sha256} of the frozen cutoff files (REGISTRY.csv next to them)."""
    path = os.path.join(CAL_DIR, 'REGISTRY.csv')
    with open(path, newline='') as fh:
        return {os.path.basename(r['file']): r['sha256'] for r in csv.DictReader(fh)}


def load(ref=DEFAULT, _seen=None, _base=None):
    """A Config from a shipped name ('quick', 'full', 'full@1') or a path to a .yaml config file."""
    path, is_shipped = _resolve(ref, _base)
    _seen = list(_seen or [])
    if path in _seen:
        raise ConfigError(f'{path}: extends itself (through {" -> ".join(_seen)})')
    try:
        with open(path) as fh:
            d = yaml.safe_load(fh)
    except yaml.YAMLError as ex:
        raise ConfigError(f'{path} is not valid YAML: {ex}') from None
    if not isinstance(d, dict):
        raise ConfigError(f'{path}: a config is a YAML mapping (format, name, version, steps, ...)')
    unknown = set(d) - KEYS
    if unknown:
        raise ConfigError(f'{path}: unknown key(s) {", ".join(sorted(unknown))} (known: {", ".join(sorted(KEYS))})')
    if d.get('format') != FORMAT:
        raise ConfigError(f'{path}: format {d.get("format")!r} is not one this DIPLO reads (it reads format {FORMAT}); '
                          'add "format: 1" or update DIPLO')
    for key in ('name', 'version'):
        if key not in d:
            raise ConfigError(f'{path}: missing {key!r}')
    parent = None
    if d.get('extends'):
        ext = str(d['extends'])
        if not re.fullmatch(r'[A-Za-z0-9_-]+@\d+', ext) and not ext.endswith('.yaml'):
            raise ConfigError(f'{path}: extends must name an exact version, e.g. "quick@1" (or a .yaml path), '
                              f'so a change to the base can never change this config: {ext!r}')
        parent = load(ext, _seen + [path], os.path.dirname(path))
    merged = dict(parent.settings) if parent else {}
    merged.update({k: v for k, v in d.items() if k in ('steps', 'cutoffs', 'rules', 'reporters')})
    if parent and isinstance(d.get('cutoffs'), dict):       # cutoffs merge key by key
        merged['cutoffs'] = dict(parent.settings.get('cutoffs') or {}, **d['cutoffs'])
    return Config(d, merged, path, is_shipped, parent)


class Config:
    def __init__(self, d, settings, path, is_shipped, parent):
        self.name, self.version = str(d['name']), d['version']
        self.description = d.get('description', '')
        self.path, self.shipped, self.parent = path, is_shipped, parent
        self.settings = settings
        here = os.path.dirname(path)

        steps = settings.get('steps')
        if not isinstance(steps, list) or not steps:
            raise ConfigError(f'{path}: steps must list the steps to run ({", ".join(STEPS)})')
        bad = [s for s in steps if s not in STEPS]
        if bad:
            raise ConfigError(f'{path}: unknown step(s) {", ".join(map(str, bad))} (known: {", ".join(STEPS)})')
        missing = [s for s in REQUIRED_STEPS if s not in steps]
        if missing:
            raise ConfigError(f'{path}: every run needs the steps {", ".join(REQUIRED_STEPS)} (missing: {", ".join(missing)})')
        if 'triceratops' in steps and 'deep_tests' not in steps:
            raise ConfigError(f'{path}: triceratops runs only on signals the deep tests did not rule out, so it needs deep_tests')
        self.steps = tuple(s for s in STEPS if s in steps)

        cut = settings.get('cutoffs')
        if not isinstance(cut, dict) or set(cut) != set(CUTOFF_FAMILIES):
            raise ConfigError(f'{path}: cutoffs must name one frozen file for each of: {", ".join(CUTOFF_FAMILIES)}')
        reg = _registry()
        self.cutoff_files = {}
        for key, family in CUTOFF_FAMILIES.items():
            name = str(cut[key])
            if isinstance(cut[key], (int, float)) or not re.fullmatch(rf'{family}_v\d+', name):
                raise ConfigError(f'{path}: cutoffs.{key} must name a frozen {family} file such as {family}_v7, '
                                  f'never a number: {cut[key]!r}')
            fname = name + '.yaml'
            fpath = os.path.join(CAL_DIR, fname)
            if fname not in reg or not os.path.isfile(fpath):
                raise ConfigError(f'{path}: {fname} is not one of the frozen cutoff files that ship with DIPLO')
            if _sha(fpath) != reg[fname]:
                raise ConfigError(f'{fpath} does not match its registered fingerprint: the frozen file was changed')
            self.cutoff_files[key] = fname

        rules = settings.get('rules', 'none')
        self.rules = None
        self.rules_path = None
        if rules not in (None, 'none'):
            from . import ruleset
            rpath = rules if os.path.isabs(str(rules)) else os.path.join(here if 'rules' in d else
                                                                          self._rules_base(), str(rules))
            try:
                self.rules = ruleset.load(rpath)
            except ruleset.RulesError as ex:
                raise ConfigError(f'{path}: {ex}') from None
            self.rules_path = rpath

        reps = settings.get('reporters') or []
        bad = [r for r in reps if r not in REPORTERS]
        if bad:
            raise ConfigError(f'{path}: unknown reporter(s) {", ".join(map(str, bad))} (known: {", ".join(REPORTERS)})')
        self.reporters = tuple(dict.fromkeys(list(reps) + list(ALWAYS)))
        if 'case-yaml' in self.reporters and self.rules is None:
            raise ConfigError(f'{path}: the case-yaml reporter writes a tier, so it needs rules')

        self.files = self._files()
        h = hashlib.sha256()
        for f in self.files:
            h.update(_sha(f).encode())
        self.sha256 = h.hexdigest()

    def _rules_base(self):
        """The folder a rule path is relative to: that of the config in the chain that set `rules`."""
        c = self
        while c is not None:
            with open(c.path) as fh:
                if 'rules' in (yaml.safe_load(fh) or {}):
                    return os.path.dirname(c.path)
            c = c.parent
        return os.path.dirname(self.path)

    def _files(self):
        chain, c = [], self
        while c is not None:
            chain.append(c.path)
            c = c.parent
        return chain + ([self.rules.path] if self.rules else [])

    @property
    def triceratops(self):
        return 'triceratops' in self.steps

    @property
    def deep(self):
        return 'deep_tests' in self.steps

    @property
    def periodic_cutoffs(self):
        m = re.fullmatch(r'(.+)_v(\d+)\.yaml', self.cutoff_files['periodic'])
        return m.group(1), int(m.group(2))

    @property
    def deep_cutoffs(self):
        return self.cutoff_files['deep']

    def label(self):
        return f'{self.name}@{self.version}'

    def record(self):
        """What results.json, the report and provenance.json say about the config."""
        return dict(name=self.name, version=self.version, sha256=self.sha256, shipped=self.shipped,
                    extends=self.parent.label() if self.parent else None, steps=list(self.steps),
                    cutoffs=dict(self.cutoff_files), rules=self.rules.record() if self.rules else None,
                    reporters=list(self.reporters),
                    files=[('shipped: ' + os.path.basename(f)) if os.path.dirname(f) == os.path.abspath(SHIPPED)
                           else f for f in self.files])
