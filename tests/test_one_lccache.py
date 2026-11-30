"""DIPLO step 4 (29 Nov 2026): the toolkit uses one copy of the download code, the lccache.py next to it,
even when another lccache.py (such as the project's shared-folder copy) comes first on sys.path."""
import os
import subprocess
import sys
import textwrap

import transit                                                    # noqa: E402

# DIPLO runs its tests against the installed package: lccache.py is installed next to the transit folder.
TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(transit.__file__)))


def _run(tmp_path, code):
    fake = tmp_path / 'shared'
    fake.mkdir()
    (fake / 'lccache.py').write_text('ROOT = "fake"\nFAKE = True\n')
    prog = textwrap.dedent(f'''
        import sys, os
        sys.path.insert(0, {str(TOOLS)!r})
        sys.path.insert(0, {str(fake)!r})        # the other copy comes first, as the shared folder does
        {code}
    ''')
    env = dict(os.environ, LCCACHE_DIR=str(fake))
    return subprocess.run([sys.executable, '-c', prog], capture_output=True, text=True, env=env, timeout=300)


def test_toolkit_uses_its_own_lccache(tmp_path):
    r = _run(tmp_path, 'from transit import data; print(os.path.realpath(data.lc.__file__)); '
                       'print(hasattr(data.lc, "FAKE"))')
    assert r.returncode == 0, r.stderr[-2000:]
    path, fake = r.stdout.split()[-2:]
    assert path == os.path.realpath(os.path.join(TOOLS, 'lccache.py'))
    assert fake == 'False'


def test_an_identical_copy_already_imported_is_reused(tmp_path):
    shared = tmp_path / 'same'
    shared.mkdir()
    (shared / 'lccache.py').write_bytes(open(os.path.join(TOOLS, 'lccache.py'), 'rb').read())
    prog = (f'import sys; sys.path.insert(0, {str(TOOLS)!r}); sys.path.insert(0, {str(shared)!r}); '
            'import lccache; from transit import data; print(data.lc is lccache)')
    r = subprocess.run([sys.executable, '-c', prog], capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr[-2000:]
    assert r.stdout.split()[-1] == 'True'
