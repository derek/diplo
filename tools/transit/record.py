"""Write results to the shared verdicts table (verdicts.py, docs/verdicts.md). One row per star and test.

    rec = record.Recorder(sample='planets-run4', threshold_version='periodic_gates_v4',
                          model=MODEL_ID, data_kind='real')
    rec.periodic(tic, signal_id, gates_result)          # tools/gates.py Result
    rec.checks(tic, signal_id, [Check, ...])            # sgates / deep tests
    rec.verdict(tic, signal_id, 'fail', 'background EB 23" away')
    rec.flush()

The code version recorded is 'transit@<git sha>[+dirty];model=<id>' (docs/MODELS.md).
"""
import os, subprocess, sys

from .outcome import Check, PASS, FAIL, UNMEASURED, INFO
from . import data as _data  # noqa: F401  (puts the shared folder on sys.path)

PERIODIC_TEST = {
    'G0_stat': 'search.sde', 'G0b_known': 'novelty.known_object', 'G0b_tce': 'novelty.spoc_tce',
    'G1_depth': 'vet.depth_positive', 'G1_snr': 'vet.snr', 'G1_oe': 'vet.odd_even', 'G1_sec': 'vet.secondary',
    'G1_oot': 'vet.oot_chi2', 'G1_rot': 'vet.rotation_alias', 'G1_echo': 'vet.spot_echo', 'G1_single': 'vet.single_event',
    'G1b_consistency': 'vet.consistency', 'G1_seasons': 'vet.season_snr', 'G2_ntr': 'vet.transit_count',
    'G3_size': 'vet.size', 'G4_dur': 'vet.duration'}


def git_version():
    """'transit@<commit>' in the repository; 'transit@<package version>' in an installed copy (no git)."""
    from . import __version__
    from .paths import PACKAGED
    if os.path.isdir(PACKAGED):        # an installed copy: never borrow the commit of a repo it happens to sit in
        return f'transit@{__version__}'
    here = os.path.dirname(os.path.abspath(__file__))
    try:
        sha = subprocess.run(['git', 'rev-parse', '--short', 'HEAD'], cwd=here, capture_output=True, text=True).stdout.strip()
        dirty = subprocess.run(['git', 'status', '--porcelain', '.'], cwd=here, capture_output=True, text=True).stdout.strip()
    except (FileNotFoundError, NotADirectoryError):
        sha, dirty = '', ''
    if not sha:
        return f'transit@{__version__}'
    return f"transit@{sha}{'+dirty' if dirty else ''}"


def _vd():
    """The project's shared verdicts table (same folder rule as transit.data); the snapshot in tools/
    only when that folder is absent (CI, outside contributors), so rows never land inside the repo by
    accident on a machine that has the shared folder."""
    import importlib.util
    from .data import SHARED
    path = os.path.join(SHARED, 'verdicts.py')
    if os.path.isfile(path):
        spec = importlib.util.spec_from_file_location('verdicts', path)
        mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
        return mod
    import verdicts
    return verdicts


class Recorder:
    def __init__(self, sample, threshold_version, model, data_kind='real', source='', vd=None, run_id=None):
        if not model:
            raise ValueError('record the AI model id (or "human"): see docs/MODELS.md')
        self.vd = vd or _vd()
        self.run = self.vd.Run(sample=sample, threshold_version=threshold_version, data_kind=data_kind,
                               code_version=f'{git_version()};model={model}', source=source, run_id=run_id)

    def periodic(self, tic, signal_id, result):
        for gid, o, value, cut in result.outcomes:
            test = PERIODIC_TEST.get(gid)
            if test is None:
                continue
            v = value if isinstance(value, (int, float)) else None
            if o == 'pass' and v is None and cut not in (None, '', 'DISABLED'):
                o = 'info'                   # a pass without a number is not recorded as a pass
            self.run.add(tic, test, o, value=v, threshold=str(cut), signal_id=signal_id,
                         reason='' if o != 'unmeasured' else 'input missing or unavailable')

    def checks(self, tic, signal_id, checks):
        for c in checks:
            test = c.extra.get('test', c.test) if isinstance(c.extra, dict) else c.test
            v = c.value if isinstance(c.value, (int, float)) and not isinstance(c.value, bool) else None
            o = c.outcome
            if o == PASS and v is None and c.cut:
                o = INFO
            self.run.add(tic, test, o, value=v, threshold=c.cut, reason=c.reason, signal_id=signal_id)

    def unmeasured(self, tic, test, reason, signal_id=''):
        self.run.add(tic, test, UNMEASURED, reason=reason, signal_id=signal_id)

    def screened(self, tic, n_signals, best):
        self.run.add(tic, 'search.screened', 'info', value=best, reason=f'{n_signals} signals examined')

    def verdict(self, tic, signal_id, outcome, reason):
        self.run.add(tic, 'verdict', outcome, reason=reason, signal_id=signal_id)

    def null_survivor(self, tic, signal_id, sde=None, mode=''):
        """An upside-down signal that passed every gate other than the search score (pipeline.null_cutoffs returns
        them). Written as a 'verdict' row of the inverted run so the project's false-alarm count is one query
        (tools/tries.py; docs/METHOD_AUDIT.md finding 13). Only for recorders opened with data_kind='inverted'."""
        if self.run.data_kind != 'inverted':
            raise ValueError('null_survivor is for upside-down (inverted) runs only')
        self.run.add(tic, 'verdict', 'pass', value=sde, signal_id=signal_id,
                     reason=f'upside-down signal passes every gate but the search score ({mode} score {sde}): a false alarm of this search')

    def flush(self):
        return self.run.flush()
