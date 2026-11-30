# `--config` (DIPLO 0.2; agreed with Derek and built, 30 Nov 2026)

One option, `--config <name or file>`, describes a whole run: what runs, how it is judged and how it is reported.
The code is `tools/transit/config.py`, the shipped configs are `tools/transit/configs/`, and the tests are
`tests/test_config.py`. Without `--config`, DIPLO uses `full`.

```
diplo TIC259377017 --config quick.yaml
diplo TIC259377017 --config full.yaml
diplo TIC259377017 --config transit-trials.yaml --period 5.66051
```

The star, `--period`, `--out` and `--quiet` stay on the command line: they say *which* star and *where* the
output goes, not *how* it is tested. There are no other shortcuts for now (`--quick` and `--rules` go away while
this is worked out).

## What a config holds

A config has three parts, kept apart on purpose.

| Part | Keys | Can it change a measurement? |
| --- | --- | --- |
| **What runs** | `steps`, `cutoffs` | It picks which tests run and which frozen cutoff files they use. It never holds a cutoff number. |
| **How it is judged** | `rules` | No. Rules only read the measurements (`tools/transit/ruleset.py`). |
| **How it is reported** | `reporters` | No. |

```yaml
format: 1                 # the config language version (see Versions)
name: full
version: 1
extends: quick@1          # optional: start from another config, at an exact version
description: Every test, including TRICERATOPS (up to an hour per star).

steps: [search, quick_tests, deep_tests, triceratops]
cutoffs:                  # names of frozen files that ship with DIPLO; never numbers
  periodic: periodic_gates_v7
  deep: deep_tests_v6
rules: none               # none = a neutral report; or a rule file, e.g. rules/gauntlet.yaml
reporters: [plain-english, json]
```

### Steps
`search`, `quick_tests`, `deep_tests`, `triceratops`. A step left out is reported as *not run*, never as passed.
`quick` is the same as `full` without `triceratops`.

### Cutoffs
Only frozen files can be named. Settings that change a measurement (the TRICERATOPS run count, the search
score floor and every gate) live in those files or in the code, not in the config. A config that wants different
numbers needs a new frozen file, made the usual way (in Transit Trials, registered, deep scorecard). This is
the guardrail: a config can't quietly loosen a threshold.

### Rules
`none`, or the path of a rule file (as on the 0.2 branch today). The Transit Trials rules stay in Transit
Trials (`rules/gauntlet.yaml`).

### Reporters
Each reporter writes one kind of output from the same results:
- `plain-english`: REPORT.md, the result in the first sentence. It is neutral, or tiered when rules are given.
- `json`: results.json. It is always written, even if not listed, because everything else is rebuilt from it.
- `case-yaml`: the Transit Trials website's case page. Transit Trials' own config asks for it; DIPLO's don't.
- Later, for example `csv` for surveys or `html`.

provenance.json is always written. It is not a reporter.

## Versions

1. **Format version** (`format: 1`): the version of the config language. If a key is renamed or added later,
   DIPLO still reads old files or refuses them with a plain message. It never guesses.
2. **Content version** (`name` + `version`): which recipe this is. Configs that ship with DIPLO are frozen like
   the cutoff files: a released one is never edited. A change becomes version 2 in a new file, and version 1
   stays for re-running old results.
3. **Fingerprint**: the SHA-256 of the exact file, of every config it extends, and of the rule file. It is
   recorded in results.json, REPORT.md and provenance.json. Someone's own config may never bump its version;
   the fingerprint still tells two runs apart.

`extends:` always names an exact version (`quick@1`), so editing a base config can't change the configs built
on it.

## Where the configs live

| Config | Lives in | Changed how |
| --- | --- | --- |
| `quick`, `full` | DIPLO, shipped in the package | a new version file; a new DIPLO release |
| `transit-trials` (its steps, its cutoffs, `rules/gauntlet.yaml`, the `case-yaml` reporter) | Transit Trials | a judging change: frozen-file registration, deep scorecard, never get worse, a line in DECISIONS.md |
| anyone's own | anywhere | their call; the report says it is not a tested config |

## Safeguards (DIPLO's, whatever a config says)
- Something not measured never counts as a pass.
- A step left out is *not run*, not passed.
- A run whose config fingerprint is not one of the configs the scorecard has checked says so in the first lines
  of REPORT.md.
- A config can't name a cutoff file that isn't frozen and shipped.

## Decided (Derek, 30 Nov 2026)
1. Shipped configs by name (`--config full`, or `--config full@1` for an exact version); anything else by path.
2. `--period` stays on the command line: it describes the star, not the recipe.
3. YAML, like the cutoff and rule files.
4. No shortcuts while this is worked out: `--quick` and `--rules` are gone.
5. `diplo check [--config ...]` checks this computer for a config (archives included, about 30 s). Every run first
   does the fast, local part of it (about a second, no internet) and stops before downloading anything if the
   config needs something missing: LEO-Vetter for the deep tests, diplo-setup for TRICERATOPS, a writable folder.
6. Steps stay as the four stages; no list of single tests to skip for now. Which tests run is set by the
   frozen cutoff files the config names, and the stages keep the order the tests depend on.

## What changed from 0.1
`--rules` (briefly on the 0.2 branch) became the `rules:` key. `--quick` became the `quick` config. Neutral-by-default stays (`rules:
none`). The rule-file code (`ruleset.py`) is reused as it is. The Transit Trials configs used by DIPLO's own checks
are copies in `tests/data/` (`tt-quick.yaml`, `tt-full.yaml`, `gauntlet.yaml`); the true copies will live in Transit Trials.
