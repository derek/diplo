# Changelog

Written automatically by release-please from the commit messages (`feat:`, `fix:`, `docs:`, ...) when Derek merges
its release pull request. Entries for 0.1.0rc1 and 0.1.0rc2 were written by hand.

0.x versions are test releases for install and packaging problems: **not for real science yet.** Results are
the Transit Trials toolkit's; differences from it are listed in [DRIFT.md](DRIFT.md).

## [0.1.0-rc3](https://github.com/derek/diplo/compare/v0.1.0-rc2...v0.1.0-rc3) (2026-11-29)


### New

* `diplo --check` checks in about 30 seconds that this computer is ready: Python, the compiled parts, the download folders and every archive ([8fdcf99](https://github.com/derek/diplo/commit/8fdcf999d425c7474eb13b8798603428c0065813))
* each finished step stays on screen with its result (passed, failed with the reason, not measured, information only) and the time it took, plus a running "so far" line ([8fdcf99](https://github.com/derek/diplo/commit/8fdcf999d425c7474eb13b8798603428c0065813))
* every report and provenance.json ends with a "How to credit this" line, and CITATION.cff gives GitHub's "Cite this repository" ([8fdcf99](https://github.com/derek/diplo/commit/8fdcf999d425c7474eb13b8798603428c0065813))
* progress inside the long steps (TESS image cut-outs, TRICERATOPS run 3 of 5), a header line naming the star, and colour on terminals (NO_COLOR turns it off) ([8fdcf99](https://github.com/derek/diplo/commit/8fdcf999d425c7474eb13b8798603428c0065813))


### Fixed

* notices from other libraries about their own internals no longer clutter the screen ([8fdcf99](https://github.com/derek/diplo/commit/8fdcf999d425c7474eb13b8798603428c0065813))
* the time left now allows for TRICERATOPS's 20 runs (about 50 minutes) and follows each run as it finishes ([c4942d8](https://github.com/derek/diplo/commit/c4942d80bfff105acf46d048383e911c4d4ba1ad))


### Documentation

* troubleshooting asks pyenv for the Python 3.13 path instead of guessing it ([4f9a070](https://github.com/derek/diplo/commit/4f9a07000b785fe44299e45e782c84bf9a0520b6))
* troubleshooting guide for install and run problems, a changelog, rules for AI helpers, and a bug-report form that asks for `diplo --check` ([8fdcf99](https://github.com/derek/diplo/commit/8fdcf999d425c7474eb13b8798603428c0065813))

## 0.1.0rc2 (29 Nov 2026)
- **Needs Python 3.13 or newer**, TRICERATOPS 1.1 or newer, numpy 2.1+, scipy 1.14+. On Python 3.12 pip
  had quietly installed TRICERATOPS 1.0.x, whose TRILEGAL server fails with SSL errors, and batman was compiled
  against numpy 1 and crashed at the first deep test.
- Intel Macs: numba held below 0.62 (newer versions have no Intel-Mac build).
- A progress bar (step, rough percentage, minutes left); `--quiet` turns it off.
- Star names: `TIC38699429`, `TIC-38699429`, `"TIC 38699429"` or `38699429`.
- LEO-Vetter's divide-by-zero warnings hidden.
- Checks on every push: fresh installs on Linux, Intel Mac and Apple-silicon Mac; Python 3.12 refused. A release
  reaches PyPI only after a real star (TIC 278139343) comes out Ruled out.
- No change to any result.

## 0.1.0rc1 (29 Nov 2026)
- First release candidate: the Transit Trials toolkit as an installable package with the `diplo` command
  (give it a TIC and optionally a period; get an automatic tier, a test table, TRICERATOPS, plots, `case.yaml`
  and a plain report). Frozen cutoff files ship inside the package unchanged.
- Known problems, fixed in rc2: installs on Intel Macs and on Python 3.12 (see above).
