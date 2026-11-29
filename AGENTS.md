# Runbook for AI helpers working in derek/diplo

DIPLO is the Transit Trials toolkit packaged for anyone to install ([README](README.md)). Its results must stay
identical to the toolkit in [derek/transit-trials](https://github.com/derek/transit-trials), whose
[AGENTS.md](https://github.com/derek/transit-trials/blob/main/AGENTS.md) rules also apply here. Read
[DRIFT.md](DRIFT.md) and [docs/STANDALONE.md](docs/STANDALONE.md) before changing anything.

## Never
- **Never change how a signal is found, measured or judged here first.** Science changes are made in Transit
  Trials (testing-flow PR, deep scorecard, nothing worse) and copied here. A change here that touches
  `tools/` or `calibration/` must not change a result; record it in DRIFT.md and bring it into Transit Trials
  through a testing-flow PR with the deep scorecard.
- **Never edit a frozen cutoff file** in `calibration/`; new versions are added in Transit Trials.
- **Never count an outage, timeout, empty input or missing value as a pass.** It is *not measured*.
- **Never call a candidate a planet** or anything "validated". Tiers: Strong candidate, Vetted, Weak candidate,
  Unconfirmed signal, Ruled out.
- **Never publish a release, push a tag, or switch on Zenodo** without Derek. Release candidates (x.y.z-rcN)
  release themselves when every check on release-please's pull request passes (Derek, 28 Nov 2026); official
  versions are merged by Derek only, after the "Before 1.0" checklist in docs/STANDALONE.md, which includes
  testing outside CI. Zenodo is switched on for derek/diplo only, just before 1.0.
- Never commit secrets or files over 5 MB; never force-push main.

## Always
- Add a DRIFT.md row for every difference from the Transit Trials toolkit, in either direction, and run
  `python3 scripts/drift.py <transit-trials folder>`: it must flag nothing unlisted.
- Keep `diplo --check`, the install checks (`.github/workflows/tests.yml`) and the real-star check green;
  test install changes on Linux, Intel Mac and Apple-silicon Mac.
- Write commit messages as conventional commits (`feat:`, `fix:`, `docs:`, `deps:`, `ci:`, `chore:`, `test:`),
  in plain words: release-please turns `feat:`, `fix:`, `docs:` and `deps:` lines into CHANGELOG.md. Never edit
  the version (`tools/transit/__init__.py`, `CITATION.cff`, `.release-please-manifest.json`) or the generated
  CHANGELOG sections by hand: release-please's release pull request does that, and merging it is the
  release.
- Add each new install or run problem and its fix to [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).
- Write for someone who is not an astronomer; open replies with the result. Ideas go to GitHub Discussions,
  problems to Issues; no Contributing section.

## Tests
```
pip install . pytest && diplo-setup
cd /tmp && python -m pytest -q /path/to/diplo/tests   # against the installed package
diplo --check
```
