# Changelog

Written automatically by release-please from the commit messages (`feat:`, `fix:`, `docs:`, ...) when Derek merges
its release pull request. Entries for 0.1.0rc1 and 0.1.0rc2 were written by hand.

0.x versions are test releases for install and packaging problems: **not for real science yet.** Results are
the Transit Trials toolkit's; differences from it are listed in [DRIFT.md](DRIFT.md).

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
