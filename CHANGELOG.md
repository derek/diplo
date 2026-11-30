# Changelog

Written automatically by release-please from the commit messages (`feat:`, `fix:`, `docs:`, ...) when Derek merges
its release pull request. Entries for 0.1.0rc1 and 0.1.0rc2 were written by hand.

0.x versions are test releases for install and packaging problems: **not for real science yet.** Results are
the Transit Trials toolkit's; differences from it are listed in [DRIFT.md](DRIFT.md).

## [0.1.0-rc6](https://github.com/derek/diplo/compare/v0.1.0-rc5...v0.1.0-rc6) (2026-11-30)


### Fixed

* the flatness test no longer rules out strong real signals (Transit Trials periodic_gates_v7); notch cleaning for strongly variable stars ([ad24dd5](https://github.com/derek/diplo/commit/ad24dd5ddf41cc1c865c606c02a20b4d834ea14b))


### Documentation

* a first-runs guide with two stars whose answers are known (TOI-270 and a Sun-like star with no known planet) ([ad24dd5](https://github.com/derek/diplo/commit/ad24dd5ddf41cc1c865c606c02a20b4d834ea14b))
* list the nightly check among DIPLO's own files ([ad24dd5](https://github.com/derek/diplo/commit/ad24dd5ddf41cc1c865c606c02a20b4d834ea14b))
* version plan: 0.1.0 is the first non-RC release and the switch-over version; 1.0 after review ([ad24dd5](https://github.com/derek/diplo/commit/ad24dd5ddf41cc1c865c606c02a20b4d834ea14b))

## [0.1.0-rc5](https://github.com/derek/diplo/compare/v0.1.0-rc4...v0.1.0-rc5) (2026-11-29)


### Fixed

* the dip-shape fit gives the same numbers every run; catch up with Transit Trials (pixel exclusion, Gaia DR4 lookup); examples use Ember ([4f213e2](https://github.com/derek/diplo/commit/4f213e24f11c6694991c21a6379fa6c7a9f770f5))


### Documentation

* 1.0 waits for professional review, not only for passing checks ([3a3caa9](https://github.com/derek/diplo/commit/3a3caa938d8fbaa68136d4059c62674efd7db5a0))
* examples use TOI-270 (a known planet system) and a Sun-like star with no known planet ([de4a108](https://github.com/derek/diplo/commit/de4a108cdc021fe6c742a7b2f2a104cc2094e99e))
* plan diplo timing and a read-only AAVSO step for older eclipse times ([01a8e57](https://github.com/derek/diplo/commit/01a8e573c86708e5ce44bdcec2779d65d9361bb0))
* restore the opening of the README's first sentence ([bf72c87](https://github.com/derek/diplo/commit/bf72c8768e5619a20f5dbf3df40f17d1a790312f))

## [0.1.0-rc4](https://github.com/derek/diplo/compare/v0.1.0-rc3...v0.1.0-rc4) (2026-11-29)


### Fixed

* diplo-setup is safe to run twice (a second run stopped TRICERATOPS importing) and repairs that ([79c23c2](https://github.com/derek/diplo/commit/79c23c246e0092a712b06c873fd15a80d7edde54))
* diplo-setup says it is checking TRICERATOPS instead of sitting silent for minutes ([0a35be0](https://github.com/derek/diplo/commit/0a35be009c727194c9010020475a38eae6f5caee))
* hide library warnings (invalid escape sequence, pkg_resources) in diplo-setup and diplo --check ([6b458d3](https://github.com/derek/diplo/commit/6b458d38279f75bfd99be7c9f1acb2f781bb6d04))
* progress bar no longer stuck during TRICERATOPS; Gaia maintenance pages hidden from the output ([fbcd8b3](https://github.com/derek/diplo/commit/fbcd8b3e85d3c24558502511b3a8e01f528b4aba))


### Documentation

* install Python 3.13 with uv when pyenv cannot build it ([1ec903f](https://github.com/derek/diplo/commit/1ec903fb164f7a66386c3ceaeb6207cedad99891))
* plan diplo inject, diplo survey and diplo scorecard as steps 6 to 8 ([bcb44fe](https://github.com/derek/diplo/commit/bcb44feced522d925c7ca2ae3931836074d3754c))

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
