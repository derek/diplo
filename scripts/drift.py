"""List every file that differs between DIPLO and the Transit Trials toolkit.

    python3 scripts/drift.py /path/to/transit-trials

Compares what DIPLO ships (tools/transit, tools/gates.py, tools/vetting_gates.py, tools/lccache.py, calibration/) in both repositories, so a
difference can't go unrecorded: every line it prints must have an entry in DRIFT.md, in one direction or the
other. Exit code 1 if anything differs that DRIFT.md does not name.
"""
import filecmp, os, re, sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIRS = ('tools/transit', 'calibration')                      # folders DIPLO ships
MODULES = ('tools/gates.py', 'tools/vetting_gates.py', 'tools/lccache.py')   # single files it ships


def files(root):
    out = set()
    for d in DIRS:
        for base, subdirs, names in os.walk(os.path.join(root, d)):
            subdirs[:] = [s for s in subdirs if s != '__pycache__']
            out |= {os.path.relpath(os.path.join(base, n), root) for n in names if not n.endswith('.pyc')}
    return out | {m for m in MODULES if os.path.exists(os.path.join(root, m))}


def main(tt):
    ours, theirs = files(HERE), files(tt)
    diff = sorted((ours ^ theirs) | {f for f in ours & theirs
                                     if not filecmp.cmp(os.path.join(HERE, f), os.path.join(tt, f), shallow=False)})
    named = set(re.findall(r'`((?:tools|calibration)/[^`]+)`', open(os.path.join(HERE, 'DRIFT.md')).read()))
    missing = []
    for f in diff:
        where = 'DIPLO only' if f not in theirs else 'Transit Trials only' if f not in ours else 'differs'
        flag = '' if f in named else '   <-- not in DRIFT.md'
        missing += [f] if flag else []
        print(f'{where:20s} {f}{flag}')
    if not diff:
        print('identical: DIPLO and the Transit Trials toolkit match')
    return 1 if missing else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else '../transit-trials'))
