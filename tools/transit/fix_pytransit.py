"""Make the installed pytransit (which TRICERATOPS needs) import under numpy 2 and scipy 1.14+.

In plain words: TRICERATOPS asks for an old version of one of its parts (pytransit 2.2) that was written for
an older numpy. This edits only that installed package so it imports again: `int` is dropped from
`from numpy import ...` lines (numpy 2 removed np.int), and `trapz` is taken under its new name (`trapezoid`).
It is the same fix the project's own runs use (searches/TTS-0057/scripts/patch_pytransit.py). Safe to run again.

    diplo-setup          # after pip install, once
"""
import importlib.util, os, re, sys


def patch(root=None, write=True):
    """Patch pytransit in place; returns (number of files changed, folder). Raises ImportError if it is absent.
    write=False only counts the files that still need the edit (0 means diplo-setup has been run)."""
    if root is None:
        spec = importlib.util.find_spec('pytransit')
        if spec is None or not spec.origin:
            raise ImportError('pytransit is not installed (pip install triceratops)')
        root = os.path.dirname(spec.origin)
    n = 0
    for d, _, files in os.walk(root):
        for fn in files:
            if not fn.endswith('.py'):
                continue
            p = os.path.join(d, fn)
            s = o = open(p).read()
            def drop_int(m):                 # one `from numpy import ...` statement, with or without parentheses
                names = [x.strip() for x in m.group(2).replace('\\', ' ').split(',')]
                keep = [x for x in names if x and x != 'int']
                return m.group(1) + ('(' + ', '.join(keep) + ')' if m.group(0).count('(') else ', '.join(keep))
            s = re.sub(r'^(from numpy import\s*)\(([^)]*)\)', drop_int, s, flags=re.M)
            s = re.sub(r'^(from numpy import\s*)((?:[^\n\\]|\\\n)*)$', lambda m: drop_int(m) if re.search(r'\bint\b', m.group(2)) else m.group(0), s, flags=re.M)
            s = s.replace('from scipy.integrate import trapz', 'from scipy.integrate import trapezoid as trapz')
            s = re.sub(r'^(from numpy import[^\n]*?)(?<!as )\btrapz\b(?! as)', r'\1trapezoid as trapz', s, flags=re.M)   # numpy 2 renamed it
            while 'trapezoid as trapezoid as' in s:       # undo a double edit by older diplo-setup runs
                s = s.replace('trapezoid as trapezoid as', 'trapezoid as')
            if s != o:
                if write:
                    open(p, 'w').write(s)
                n += 1
    return n, root


def triceratops_ok():
    """True if TRICERATOPS imports; its test is 'not measured' otherwise, never a pass."""
    import contextlib, io
    try:
        with contextlib.redirect_stdout(io.StringIO()):      # astroquery prints the Gaia archive's status page
            import triceratops.triceratops  # noqa: F401
        return True
    except Exception:
        return False


def main(argv=None):
    from .progress import hide_library_notices
    hide_library_notices()
    n, root = patch()
    print(f'patched {n} files in {root}')
    print('checking that TRICERATOPS imports (the first time can take a few minutes: '
          'Python compiles its parts and builds a font list)...', flush=True)
    ok = triceratops_ok()
    print('TRICERATOPS imports: ' + ('yes' if ok else 'NO (its false-positive test will be "not measured")'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
