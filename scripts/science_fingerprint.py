#!/usr/bin/env python3
"""The science fingerprint of a deep scorecard: a short hash of everything that can move its numbers.

Two commits with the same fingerprint give the same scorecard, so the second one reuses the first one's finished
result instead of running again (scorecard_reuse.py; docs/RELEASING.md). Written 5 Dec 2026 because every push to
main restarted the release candidate's scorecard from zero, though most of those commits (docs, workflows, tests,
the release pull request's changelog and version line) cannot change a single number.

Rule: when in doubt, the fingerprint changes and the whole scorecard runs again. Nothing is mapped to single stars.

What goes in (a byte of difference anywhere here means a new fingerprint):
  DIPLO:  every file under tools/ (code, configs, data), calibration/, tests/data/single_dip/ (the single-dip replay
          table the scorecard reads from this commit), and pyproject.toml.
          The one line left out is the version number (`__version__ = ...` in tools/transit/__init__.py): the
          release pull request changes it and it reaches no scorecard number.
  Transit Trials: the scorecard itself (tools/scorecard.py, tools/gates.py), the baseline it is judged against
          (tests/scorecard_baseline.json), every list of stars it reads (searches/TTS-0013/data, TTS-0053/data,
          TTS-0055/data, tests/data), calibration/, and requirements.lock without the diplo entry (the other
          pinned packages run the search; the diplo pin moves with every release and is replaced by the commit
          under test).
Anything that cannot be read changes the fingerprint (it never matches another).

    python3 scripts/science_fingerprint.py --diplo DIR [--tt DIR]      prints the fingerprint (and the parts)
"""
import argparse
import hashlib
import json
import os
import re
import sys

DIPLO_PATHS = ('tools', 'calibration', 'tests/data/single_dip', 'pyproject.toml')
TT_PATHS = ('tools/scorecard.py', 'tools/gates.py', 'tests/scorecard_baseline.json', 'tests/data', 'calibration',
            'searches/TTS-0013/data', 'searches/TTS-0053/data', 'searches/TTS-0055/data', 'requirements.lock')
VERSION_LINE = re.compile(rb'^__version__\s*=.*$', re.M)
SKIP_DIRS = ('__pycache__', '.git', '.pytest_cache')
SKIP_SUFFIX = ('.pyc', '.pyo')


def _files(root, rel):
    """Every file at root/rel (a file or a folder), as sorted relative paths. A missing path is listed as a
    marker, so a deleted file changes the fingerprint."""
    full = os.path.join(root, rel)
    if os.path.isfile(full):
        return [rel]
    if not os.path.isdir(full):
        return [rel + ' (missing)']
    out = []
    for d, dirs, names in os.walk(full):
        dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS and not x.endswith('.egg-info'))
        for n in sorted(names):
            if not n.endswith(SKIP_SUFFIX):
                out.append(os.path.relpath(os.path.join(d, n), root))
    return out


def _normalise(rel, data):
    if rel == 'tools/transit/__init__.py':
        return VERSION_LINE.sub(b'__version__ = <left out>', data)
    if rel == 'requirements.lock':                       # the diplo entry and every comment out; the rest stays
        text = data.decode('utf-8', 'replace')
        entries, cur = [], []
        for line in text.splitlines():
            if line.startswith('#'):
                continue
            if line and not line[0].isspace() and cur:
                entries.append(cur); cur = []
            if line.strip():
                cur.append(line.rstrip())
        if cur:
            entries.append(cur)
        keep = [e for e in entries if not re.match(r'diplo\b', e[0], re.I)]
        return '\n'.join('\n'.join(e) for e in keep).encode()
    return data


def part(root, paths):
    """sha256 over (path, normalised bytes) of every file under the paths."""
    h = hashlib.sha256()
    n = 0
    for rel in paths:
        for f in _files(root, rel):
            h.update(f.encode() + b'\0')
            if f.endswith(' (missing)'):
                continue
            try:
                h.update(hashlib.sha256(_normalise(f, open(os.path.join(root, f), 'rb').read())).digest())
            except OSError as e:                         # unreadable: never equal to anything
                h.update(os.urandom(16)); print(f'cannot read {f}: {e}', file=sys.stderr)
            n += 1
    return h.hexdigest(), n


def fingerprint(diplo_dir, tt_dir=None):
    """(short fingerprint, parts). Without a Transit Trials folder the fingerprint covers DIPLO only and says so."""
    d, nd = part(diplo_dir, DIPLO_PATHS)
    t, nt = part(tt_dir, TT_PATHS) if tt_dir else ('none', 0)
    fp = hashlib.sha256(f'{d}|{t}'.encode()).hexdigest()[:16]
    return fp, dict(diplo=d[:12], diplo_files=nd, transit_trials=t[:12], transit_trials_files=nt)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--diplo', required=True, help='a checkout of derek/diplo at the commit to score')
    ap.add_argument('--tt', help='a checkout of derek/transit-trials')
    a = ap.parse_args(argv)
    fp, parts = fingerprint(a.diplo, a.tt)
    print(fp)
    print(json.dumps(parts), file=sys.stderr)


if __name__ == '__main__':
    main()
