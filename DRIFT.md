# DRIFT: where DIPLO and the Transit Trials toolkit differed (closed 30 Nov 2026)

**Closed.** On 30 Nov 2026 Transit Trials switched to DIPLO 0.1.0
([PR #291](https://github.com/derek/transit-trials/pull/291)) and removed its own copy of the toolkit, so there is
nothing left to drift from. This file is kept as the record of how the two were joined. From now on Transit
Trials moves its pin to a newer DIPLO through a testing-flow pull request there (deep scorecard, nothing worse),
after its DIPLO upgrade check (workflow `DIPLO case re-runs`) shows, case by case, what the new version changes.
The rows still under "Open: in DIPLO" below are the 0.2 changes; they reach Transit Trials with that pin move.

DIPLO is a copy of the Transit Trials toolkit (`tools/transit`, `tools/gates.py`, `tools/vetting_gates.py`,
`tools/lccache.py`, `calibration/`). While the 0.x release candidates are tested, both sides change:
DIPLO gets install and packaging fixes, Transit Trials keeps improving its toolkit. This file lists every
difference, so that nothing is lost when the two are joined again.

**The rule:** Transit Trials switches to DIPLO only when this file's "Open" sections are empty, `python3
scripts/drift.py <transit-trials folder>` prints "identical", and the deep scorecard on DIPLO matches star
for star (see [docs/STANDALONE.md](docs/STANDALONE.md)). A DIPLO change that touches the toolkit folder
reaches Transit Trials through a testing-flow PR there (deep scorecard first).

`scripts/drift.py` compares the two repositories file by file and flags any difference this file does not name.

Last common point: DIPLO 0.1.0rc1 (`6e8ba18`) = Transit Trials branch `claude/project-thread-i0bm64` at `863575e`
(+ pyproject numba marker), in Transit Trials PR #188.

## Open: in DIPLO, still to bring into Transit Trials

| Since | File | Change | Changes results? | Into TT by |
| --- | --- | --- | --- | --- |
| 0.2.0 (branch next-0.2) | `tools/transit/cli.py`, `tools/transit/progress.py`, `tests/test_neutral_report.py`, docs | `diplo` reports are neutral by default (measurements and cutoffs, no tier); `--rules <file>` gives a tier from a rule file (`tools/transit/ruleset.py`); the tier code moves out of `cli.py` into Transit Trials' own rule file `rules/gauntlet.yaml` (DIPLO keeps a copy for its tests, `tests/data/gauntlet.yaml`; `tests/test_rules.py` shows it gives exactly the old tier and reason on 20,000 planted cases). The running "so far" line counts results instead of naming a tier | no: wording only, every measurement, outcome and (with gauntlet.yaml) tier the same | after the switch, through the pin. Transit Trials adds `rules/gauntlet.yaml` as a frozen file (registered with `tools/frozen.py`; any edit is a judging change with the deep scorecard), and its runs and case re-runs pass `--rules rules/gauntlet.yaml` |
| 0.2.0 (branch next-0.2) | `tools/transit/vetters.py`, `tests/test_quiet_triceratops.py` | the Gaia archive's status page (a whole HTML page during maintenance) no longer reaches the terminal in the TRICERATOPS step | no: display only; an outage is still read from the tool's log and makes the score not measured | after the switch, through the pin |
| 0.2.0 (branch next-0.2) | `tools/transit/config.py`, `tools/transit/configs/quick_v1.yaml`, `full_v1.yaml`, `cli.py`, `tests/test_config.py`, docs | `--config` describes a run (steps, frozen cutoff files by name, rules, reporters; docs/CONFIG.md); `--quick` and `--rules` are gone (`--config quick`; `rules:` in a config). `diplo --check` became `diplo check [--config ...]` (`selftest.py`, `fix_pytransit.py` can count without writing), and every run first runs its fast local part (`tests/test_preflight.py`). The shipped configs name the same cutoff files as 0.1 (periodic_gates_v7, deep_tests_v8) | no: `quick` and `full` run exactly what `--quick` and the default run did | after the switch, through the pin. Transit Trials keeps its own configs (copies: `tests/data/tt-quick.yaml`, `tt-full.yaml`), and its runs pass `--config` |
| 0.1.0rc1 | `tools/transit/__init__.py` | the version line (DIPLO's release-please number; TT's copy still says 0.1.0rc1) | no | at the switch-over (TT pins DIPLO's version) |

## Open: in Transit Trials, still to bring into DIPLO

| Since | File | Change | Into DIPLO by |
| --- | --- | --- | --- |
| | | (none: TT main as of 29 Nov 2026 23:35 UTC (bb6319a) is copied in 0.1.0rc6; add a row whenever a Transit Trials PR changes `tools/transit`, `tools/gates.py`, `tools/vetting_gates.py`, `tools/lccache.py` or `calibration/`) | |

## DIPLO only, on purpose (never goes into Transit Trials)

- `.github/workflows/tests.yml`: fresh installs on Linux, Intel Mac and Apple-silicon Mac; a real star before each PyPI upload.
- `.github/workflows/workflow.yml`: PyPI publishing.
- `.github/workflows/nightly.yml`: the slow Ember run and the known answers, nightly on main (since 30 Nov 2026).
- `tests/test_gaia_dr4_lookup.py`, `tests/test_triceratops_pixel_exclusion.py` and `tests/test_one_lccache.py` read the installed package's `lccache` and frozen files (DIPLO runs its tests against the installed package; Transit Trials' copies read the repo folders).
- `scripts/drift.py`, this file, `assets/`, `README.md`, `CITATION.cff`, `CHANGELOG.md`, `AGENTS.md`, `CLAUDE.md`, `docs/TROUBLESHOOTING.md`, `.github/ISSUE_TEMPLATE/`.

## Done (joined in both)

| Change | DIPLO | Transit Trials |
| --- | --- | --- |
| `transit.data.SHARED` is back as a folder name, so `transit.record.Recorder` without `vd=` no longer crashes (`tools/transit/data.py`, `tests/test_record_verdicts_folder.py`) | 0.1.0rc10 | PR #278 |
| dip-shape test v8: density judged from the fit's own profile, oval-orbit allowance written but not switched on, fit walkers start inside the allowed range (fixes the Shadow crash) (`calibration/deep_tests_v8.yaml`, `calibration/REGISTRY.csv`, `tools/transit/star.py`, `tools/transit/fit.py`, `tools/transit/cli.py` now uses deep_tests_v8; test `test_density_eccentric.py`, which reads the installed package's cutoff files) pi Men c's known answer (`tests/data/known_answers.csv`) changed from Ruled out to Weak candidate as a result: it now passes the shape test, and "Dip is on this star" is not measured (a very bright star: the planted control dip is not recovered). Transit Trials main after PR #279 gives the same tier, reason and test table (checked 30 Nov 2026, 08:58 UTC). | 0.1.0rc10 | PR #279 (deep scorecard in that PR) |
| single-dip test v4: cutoff sized by the number of stars searched, quiet-star test relaxed, replay of stored measurements for the scorecard (`calibration/single_transit_gates_v3.yaml`, `calibration/single_transit_gates_v4.yaml`, `calibration/REGISTRY.csv`, `tools/transit/sgates.py`, `tools/transit/sreplay.py`; tests `test_single_dip_sized.py` and `test_toolkit_single_gates.py` with `tests/data/single_dip/`; DIPLO's copy of the test reads the replay data from the checkout) | 0.1.0rc10 | PR #269 (deep scorecard in that PR) |
| one copy of the download module: the toolkit always loads the `lccache.py` next to it, and no module keeps its own fallback (`data.py`, `gaia_checks.py`, `kepler.py`, `lamost.py`, `pma.py`, `selftest.py`, `tests/test_one_lccache.py`; plan step 4) | 0.1.0rc8 | PR #259 (deep scorecard same on all 26 lines) |
| `diplo --check` warns instead of failing when VizieR or HEASARC are down (`selftest.py`, `tests/test_check_optional_archive.py`) | 0.1.0rc7 | PR #259 |
| flatness test fix (periodic_gates_v7: `G1_oot` passes when red-noise chi2 < 3 and the leftovers are under 3% of the dip) and notch cleaning for strongly variable stars (`gates.py`, `periodic.py`, `cli.py` uses v7, `calibration/periodic_gates_v7.yaml`, `tests/test_flatness_v7.py`) | 0.1.0rc6 | PR #250 (deep scorecard in that PR) |
| the shape fit's sampler is seeded, so the same star gives the same numbers every run (`fit.py`) | 0.1.0rc5 | PR #244 (deep scorecard identical on every line) |
| `diplo` examples: TOI-270 (TIC 259377017) and a Sun-like star with no known planet (TIC 229738635), not Transit Trials finds (`cli.py`) | 0.1.0rc5 | PR #244 |
| shared-cache tidying: one tidier at a time (lease file), and copies left by a race are merged (housekeeping; no result change) | 0.1.0rc5 | PR #238 |
| numba < 0.62 on Intel Macs (no wheels) | 0.1.0rc2 | branch of PR #188 |
| rc2-rc4: result lines and progress bar, `diplo --check`, credit line, TIC name forms, hidden library notices, `diplo-setup` safe to run twice (`progress.py`, `selftest.py`, `cli.py`, `pipeline.py`, `pixels.py`, `vetters.py`, `fix_pytransit.py`, tests) | 0.1.0rc2-rc4 | PR #212 (29 Nov 2026; deep scorecard 23/23 same) |
| TRICERATOPS leaves out neighbours the pixel test excluded (`calibration/deep_tests_v7.yaml`, `calibration/REGISTRY.csv`, `vetters.py`, `pipeline.py`, `pixels.py` star positions); the `diplo` command still uses `deep_tests_v6.yaml` | 0.1.0rc5 | PR #155 (28-29 Nov 2026) |
| Gaia DR4 lookup by TIC (`lccache.gaia_dr4_for_tic`) | 0.1.0rc5 | PR #164 |
