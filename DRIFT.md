# DRIFT: where DIPLO and the Transit Trials toolkit differ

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
| 0.1.0rc2 | `tools/transit/progress.py` | new: progress bar (step names, rough %, minutes left) | no (display only) | testing-flow PR after #188 |
| 0.1.0rc2 | `tools/transit/pipeline.py` | `deep_periodic(progress=...)`: optional callback after each step | no (display only) | same PR |
| 0.1.0rc2 | `tools/transit/cli.py` | progress bar on by default, `--quiet`; accepts TIC38699429 / TIC-38699429 / bare number; hides LEO-Vetter's divide-by-zero warnings | no | same PR |
| 0.1.0rc2 | `tools/transit/__init__.py` | version 0.1.0rc2 | no | same PR (TT copy follows DIPLO's version) |
| 0.1.0rc2 | `pyproject.toml` | Python >= 3.13, numpy >= 2.1, scipy >= 1.14, TRICERATOPS >= 1.1 (1.0.x uses TRILEGAL, whose certificate fails; on 3.12 pip fell back to it) | no for TT (its runs already use 3.13 and TRICERATOPS 1.1.0) | same PR |
| 0.1.0rc3 | `tools/transit/progress.py` | result lines per step (✓ ✗ ? ·) with times, running "so far" tier, header line, colour, `note()` for progress inside a step | no (display only) | same PR |
| 0.1.0rc3 | `tools/transit/pipeline.py` | progress callback also gets the checks each step added; `checks += [host, cen]` moved above `lap('pixels')` (list order unchanged) | no | same PR |
| 0.1.0rc3 | `tools/transit/pixels.py`, `tools/transit/vetters.py` | `note()` calls: cut-out download, Gaia lookup, TRICERATOPS run k of n | no (display only) | same PR |
| 0.1.0rc3 | `tools/transit/cli.py` (credit) | "How to credit this" section in every REPORT.md, `cite` in provenance.json | no | same PR |
| 0.1.0rc3 | `tools/transit/selftest.py`, `tools/transit/cli.py` | `diplo --check`: imports, folders, each archive reachable; result lines wired into the command; library notices hidden | no | same PR |
| 0.1.0rc4 | `tools/transit/progress.py`, `tools/transit/vetters.py` | `note(step=)` so a skipped step no longer holds the bar (it sat at 61% through TRICERATOPS); Gaia status page printed by astroquery on import hidden (not added to the outage log, so the outage rule is unchanged); `hide_library_notices()` (SyntaxWarnings from first compile, pkg_resources) used by `diplo` and `diplo-setup`; `diplo-setup` says it is checking TRICERATOPS | no (display only) | same PR |
| 0.1.0rc4 | `tools/transit/fix_pytransit.py` | `diplo-setup` safe to run twice: the `trapz` edit no longer applies again to an already-edited line (it wrote `trapezoid as trapezoid as trapz`, so TRICERATOPS stopped importing and its test came out *not measured*), and repairs that line; the same bug is in Transit Trials | no (install only; bring into TT) | same PR |
| 0.1.0rc2 | `tests/test_progress.py`, `tests/test_install.py`, `tests/test_diplo_cli.py` | progress and install tests; CLI test takes the new name forms | n/a | same PR |
| 0.1.0rc2 | `README.md`, `docs/STANDALONE.md` | Python 3.13 install, `--pre`, TIC38699429 examples | n/a | same PR (STANDALONE.md) |

## Open: in Transit Trials, still to bring into DIPLO

| Since | File | Change | Into DIPLO by |
| --- | --- | --- | --- |
| | | (none yet: add a row whenever a Transit Trials PR changes `tools/transit`, `tools/gates.py`, `tools/vetting_gates.py`, `tools/lccache.py` or `calibration/`) | |

## DIPLO only, on purpose (never goes into Transit Trials)

- `.github/workflows/tests.yml`: fresh installs on Linux, Intel Mac and Apple-silicon Mac; a real star before each PyPI upload.
- `.github/workflows/workflow.yml`: PyPI publishing.
- `scripts/drift.py`, this file, `assets/`, `README.md`, `CITATION.cff`, `CHANGELOG.md`, `AGENTS.md`, `CLAUDE.md`, `docs/TROUBLESHOOTING.md`, `.github/ISSUE_TEMPLATE/`.

## Done (joined in both)

| Change | DIPLO | Transit Trials |
| --- | --- | --- |
| numba < 0.62 on Intel Macs (no wheels) | 0.1.0rc2 | branch of PR #188 |
