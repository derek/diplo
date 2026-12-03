"""`diplo check [--config ...]`: is this computer ready to run DIPLO with that config? About 30 seconds, no tests
run, nothing saved.

It checks that the compiled parts import (the two install bugs of 28 Nov 2026 showed up only mid-run), that what
the config needs is installed (TRICERATOPS after diplo-setup if it runs TRICERATOPS, LEO-Vetter if it runs the deep
tests), that the download folders can be written, and sends one tiny request to each archive a run uses, saying
what a failure would mean for a run. A failure here is not a result about any star.

`preflight(config)` is the fast, local part (no internet, about a second). Every `diplo TIC...` run does it first
and stops before downloading anything if the config needs something that is missing (Derek, 30 Nov 2026).
"""
import concurrent.futures as cf
import importlib.metadata as md
import os
import platform
import shutil
import sys
import time

from .outcome import PASS, FAIL, UNMEASURED
from .progress import SYMBOL, COLOUR

# (name, URL, what a run loses without it). One small request each; any HTTP answer below 500 means "reachable".
# Archives in OPTIONAL feed only "information only" tests: when they are down the check warns (yellow, "not
# measured") but still says the computer is ready, because an outside catalogue outage is not a problem with
# this computer (a VizieR time-out failed an install check, 30 Nov 2026).
ARCHIVES = [
    ('NASA MAST light curves', 'https://archive.stsci.edu/hlsps/tess-spoc/',
     'light curves come from the MAST download API instead (slower)'),
    ('NASA MAST (API, star catalogue)', 'https://mast.stsci.edu/api/v0/',
     'no light curves or star data: every run stops with "not measured"'),
    ('TESS image cut-outs (TESScut)', 'https://mast.stsci.edu/tesscut/api/v0.1/sector?ra=0&dec=0',
     'the pixel test (is the dip on this star?) is not measured'),
    # two copies of the same catalogue: runs use ESA's when Heidelberg does not answer (lccache.GAIA_TAP_COPIES)
    ('Gaia (Heidelberg or ESA copy)', ('https://gaia.ari.uni-heidelberg.de/tap/availability',
                                       'https://gea.esac.esa.int/tap-server/tap/availability'),
     'nearby stars unknown: pixel test, Gaia checks and TRICERATOPS not measured'),
    ('ExoFOP (TOI list)', 'https://exofop.ipac.caltech.edu/tess/',
     '"already known?" is not measured'),
    ('NASA Exoplanet Archive', 'https://exoplanetarchive.ipac.caltech.edu/TAP/sync?query=select+top+1+pl_name+from+ps&format=csv',
     'known planets are not listed in the report'),
    ('VizieR (LAMOST)', 'https://vizier.cfa.harvard.edu/viz-bin/asu-tsv?-source=V/164&-out.max=1',
     'LAMOST star checks are not measured (information only)'),
    ('HEASARC', 'https://heasarc.gsfc.nasa.gov/xamin/vo/tap/availability',
     'a catalogue lookup is not measured (information only)'),
]
OPTIONAL = {'VizieR (LAMOST)', 'HEASARC'}


def _version(dist):
    try:
        return md.version(dist)
    except md.PackageNotFoundError:
        return None


def _imports(config=None):
    """[(outcome, text)] for Python and the compiled parts. With a config, what it does not use can't fail."""
    out = []
    py = sys.version_info
    mach = platform.machine()
    kind = {'x86_64': 'Intel', 'arm64': 'Apple silicon'}.get(mach, mach) if sys.platform == 'darwin' else mach
    out.append((PASS if py >= (3, 13) else FAIL,
                f'Python {platform.python_version()} on {platform.system()} {kind}' + ('' if py >= (3, 13) else ': DIPLO needs 3.13 or newer')))
    try:
        import numpy
        major = int(numpy.__version__.split('.')[0])
        out.append((PASS if major >= 2 else FAIL, f'numpy {numpy.__version__}' + ('' if major >= 2 else ': needs 2 or newer')))
    except Exception as e:
        out.append((FAIL, f'numpy does not import: {e}'))
    for mod, dist, why in (('numba', 'numba', 'the search'), ('batman', 'batman-package', 'the dip-shape fit')):
        try:
            __import__(mod)
            out.append((PASS, f'{mod} {_version(dist)} imports'))
        except Exception as e:
            hint = (' (rebuild it: pip install --no-build-isolation --force-reinstall --no-deps batman-package)'
                    if mod == 'batman' and 'numpy' in str(e).lower() else '')
            out.append((FAIL, f'{mod} does not import, so {why} cannot run: {type(e).__name__}: {str(e)[:80]}{hint}'))
    tv = _version('triceratops')
    if config is not None and not config.triceratops:
        out.append((PASS, f'TRICERATOPS {tv or "not installed"}: not needed by the {config.label()} config'))
    elif tv is None:
        out.append((FAIL, 'TRICERATOPS is not installed: the false-positive score is not measured'))
    else:
        old = tuple(int(x) for x in tv.split('.')[:2]) < (1, 1)
        try:
            import triceratops.triceratops  # noqa: F401
            out.append((FAIL if old else PASS, f'TRICERATOPS {tv} imports' + (
                ': 1.0.x asks the TRILEGAL server, whose certificate fails (SSL errors); install 1.1 or newer' if old else '')))
        except Exception as e:
            out.append((FAIL, f'TRICERATOPS {tv} does not import ({type(e).__name__}): run diplo-setup'))
    out.append(_leo(config))
    return out


def _leo(config):
    lv = _version('leo-vetter') or _version('leo_vetter')
    if lv:
        return PASS, f'LEO-Vetter {lv} installed'
    if config is not None and not config.deep:
        return PASS, f'LEO-Vetter not installed: not needed by the {config.label()} config'
    return FAIL, ('LEO-Vetter not installed, and the deep tests use it: pip install "diplo[leo]" '
                  '(or use a config without deep_tests)')


def _setup_done(config):
    """TRICERATOPS needs pytransit patched by diplo-setup; checked by reading the files, not importing (fast)."""
    if config is not None and not config.triceratops:
        return None
    import importlib.util
    from .fix_pytransit import patch
    if importlib.util.find_spec('triceratops') is None:
        return FAIL, 'TRICERATOPS is not installed, and the config runs it: pip install "diplo[leo]"'
    try:
        n, _ = patch(write=False)
    except ImportError:
        return FAIL, 'pytransit (part of TRICERATOPS) is not installed: pip install --force-reinstall triceratops'
    return (PASS, 'diplo-setup has been run (TRICERATOPS\'s pytransit is patched)') if n == 0 else \
        (FAIL, f'diplo-setup has not been run ({n} pytransit files still need it): run diplo-setup once')


def _config_line(config):
    rec = config.record()
    rules = rec['rules']
    return PASS, (f"config {config.label()} ({'ships with DIPLO' if config.shipped else 'your own'}; steps "
                  f"{', '.join(config.steps)}; cutoffs {', '.join(config.cutoff_files.values())}; "
                  + (f"rules {rules['name']} v{rules['version']}" if rules else 'no rules: neutral report') + ')')


def preflight(config):
    """The fast, local checks a run needs, for this config: [(outcome, text)]. No internet, no slow imports."""
    import importlib.util
    out = []
    py = sys.version_info
    if py < (3, 13):
        out.append((FAIL, f'Python {platform.python_version()}: DIPLO needs 3.13 or newer'))
    for mod, dist in (('numpy', 'numpy'), ('numba', 'numba'), ('wotan', 'wotan'), ('batman', 'batman-package')):
        if importlib.util.find_spec(mod) is None:
            out.append((FAIL, f'{dist} is not installed: pip install --force-reinstall diplo'))
    if config.deep:
        out.append(_leo(config))
    s = _setup_done(config)
    if s:
        out.append(s)
    out += _folders(min_free_gb=0.5)
    out.append(_config_line(config))
    return out


def _folders(min_free_gb=2):
    from .data import lc as lccache
    out = []
    for label, path in (('download folder', lccache.ROOT), ('light-curve folder', lccache.BULK)):
        try:
            os.makedirs(path, exist_ok=True)
            probe = os.path.join(path, f'.diplo-check-{os.getpid()}')
            with open(probe, 'w') as fh:
                fh.write('ok')
            os.remove(probe)
            free = shutil.disk_usage(path).free / 1e9
            out.append((PASS if free > min_free_gb else FAIL, f'{label} {path} is writable ({free:.0f} GB free)'
                        + ('' if free > min_free_gb else ': a run needs about 1 GB for a star with many sectors')))
        except OSError as e:
            out.append((FAIL, f'{label} {path} cannot be written ({e.strerror}); set LCCACHE_ROOT / LCCACHE_BULK'))
    return out


def _reach(name, url, loss, timeout=15):
    """url may be a tuple of copies of the same data: reachable if any copy answers (first one first)."""
    if isinstance(url, tuple):
        res = [_reach(name, u, loss, timeout) for u in url[:1]]
        for u in url[1:]:
            if res[-1][0] == PASS:
                break
            r = _reach(name, u, loss, timeout)
            res.append((r[0], r[1] + ' (first copy did not answer; ' + u.split('/')[2] + ' did)') if r[0] == PASS else r)
        return next((r for r in res if r[0] == PASS), res[0])
    import requests
    from . import __version__
    t0 = time.time()
    try:
        r = requests.get(url, timeout=timeout, stream=True, headers={'User-Agent': f'diplo/{__version__} (check)'})
        r.close()
        secs = time.time() - t0
        if r.status_code < 500 and r.status_code != 429:
            return PASS, f'{name:<32} {secs:4.1f} s'
        why = f'answered HTTP {r.status_code}'
    except Exception as e:
        kind = 'SSL certificate problem' if 'SSL' in type(e).__name__ or 'CERTIFICATE' in str(e) else type(e).__name__
        why = f'not reachable ({kind})'
    return (UNMEASURED if name in OPTIONAL else FAIL), f'{name:<32} {why}: {loss}'


def run(stream=None, colour=None, config=None, archives=True):
    """Print the check for a config (default: the default config); returns 0 when everything a run with it needs
    works, 1 otherwise. archives=False (`diplo check --local`) checks only this computer: imports, setup and
    folders. Release checks use it, so an outside archive that is down cannot stop a release candidate
    (Derek, 1 Dec 2026); the archives are then shown as not checked, never as reachable."""
    from . import config as _config
    config = config if config is not None else _config.load()
    stream = stream or sys.stdout
    tty = hasattr(stream, 'isatty') and stream.isatty()
    colour = (tty and not os.environ.get('NO_COLOR')) if colour is None else colour
    from . import __version__

    def show(outcome, text):
        line = f'{SYMBOL[outcome]} {text}'
        stream.write((f'\033[{COLOUR[outcome]}m{line}\033[0m' if colour else line) + '\n')
        stream.flush()
        return outcome

    stream.write(f'DIPLO {__version__}: checking this computer for the {config.label()} config '
                 '(about 30 seconds; nothing is run or saved)\n')
    seen = [show(*r) for r in [_config_line(config)] + _imports(config) + [x for x in [_setup_done(config)] if x]
            + _folders()]
    if archives:
        with cf.ThreadPoolExecutor(len(ARCHIVES)) as ex:
            for r in ex.map(lambda a: _reach(*a), ARCHIVES):
                seen.append(show(*r))
    else:
        show(UNMEASURED, f'Outside archives not checked (--local): {len(ARCHIVES)} archives, '
                                     'run "diplo check" to try them')
    bad = seen.count(FAIL)
    if bad:
        show(FAIL, f'Not ready: {bad} problem{"s" if bad > 1 else ""} above. A run would still go, but the affected tests '
                   'come out "not measured" (never a pass).')
        return 1
    show(PASS, ('Ready: everything DIPLO needs works on this computer.' if archives else
                'Ready on this computer (the outside archives were not checked).') +
         (' (Something optional is missing or down: see the yellow lines.)' if UNMEASURED in seen else ''))
    return 0
