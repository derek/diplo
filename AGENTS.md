# Runbook for AI helpers working in derek/diplo

DIPLO is the Transit Trials toolkit packaged for anyone to install ([README](README.md)). Since 30 Nov 2026
([Transit Trials PR #291](https://github.com/derek/transit-trials/pull/291)) it is the only copy: Transit Trials
no longer holds the toolkit, it pins an exact DIPLO version in its `requirements.lock`. The
[Transit Trials AGENTS.md](https://github.com/derek/transit-trials/blob/main/AGENTS.md) rules also apply here.
The plan for each release is [ROADMAP.md](ROADMAP.md); [DRIFT.md](DRIFT.md) is the closed record of the
switch-over.

## Never
- **Never change how a signal is found, measured or judged without the deep scorecard.** Science changes are
  built here, one per release ([ROADMAP.md](ROADMAP.md)), switched on only through a new frozen cutoff file and
  a new shipped config version, so the older configs give exactly the older results. Before release, the deep
  scorecard is run in Transit Trials against this branch (`python3 tools/scorecard.py --deep`, with the new
  cutoff file), and nothing may get worse. A change that must not move a result (wording, install, speed) is
  checked with Transit Trials' DIPLO upgrade check (workflow `DIPLO case re-runs`: pinned DIPLO vs this
  branch, case by case). Never tune a setting to one star.
- **Never edit a frozen cutoff file** in `calibration/` or a registry row; a change is a new version file,
  registered (`calibration/REGISTRY.csv`) only once its deep scorecard passes, and the same file is added to
  Transit Trials' `calibration/` when it moves its pin.
- **Never count an outage, timeout, empty input or missing value as a pass.** It is *not measured*.
- **Never call a candidate a planet** or anything "validated". Tiers: Strong candidate, Vetted, Weak candidate,
  Unconfirmed signal, Ruled out.
- **Never publish a release, push a tag, or switch on Zenodo** without Derek. Release candidates (x.y.z-rcN)
  release themselves when every check on release-please's pull request passes (Derek, 28 Nov 2026); official
  versions are merged by Derek only, after the "Before 1.0" checklist in docs/STANDALONE.md, which includes
  testing outside CI. Zenodo is switched on for derek/diplo only, just before 1.0.
- Never commit secrets or files over 5 MB; never force-push main.

## Always
- Keep `diplo check`, the install checks (`.github/workflows/tests.yml`) and the real-star check green;
  test install changes on Linux, Intel Mac and Apple-silicon Mac.
- Write commit messages as conventional commits (`feat:`, `fix:`, `docs:`, `deps:`, `ci:`, `chore:`, `test:`),
  in plain words: release-please turns `feat:`, `fix:`, `docs:` and `deps:` lines into CHANGELOG.md. Never edit
  the version (`tools/transit/__init__.py`, `CITATION.cff`, `.release-please-manifest.json`) or the generated
  CHANGELOG sections by hand: release-please's release pull request does that, and merging it is the
  release.
- Add each new install or run problem and its fix to [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).
- Write for someone who is not an astronomer; open replies with the result. Ideas go to GitHub Discussions,
  problems to Issues; no Contributing section.
- Every release pull request runs **Trackway**, the release benchmark ([docs/TRACKWAY.md](docs/TRACKWAY.md)): the
  same frozen stars on the previous release and the new one, science numbers plus seconds per step, saved in
  Strata on the `trackway-results` branch. Report only for now (Derek, 1 Dec 2026). Never edit
  `benchmarks/set_v1.yaml` or a saved result; never design a fix by looking at Trackway's stars.

## Tests
```
pip install . pytest && diplo-setup
cd /tmp && python -m pytest -q /path/to/diplo/tests   # against the installed package
diplo check
```
