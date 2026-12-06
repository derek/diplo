# DORA delivery numbers on Strata

**Result:** [Strata](https://derek.github.io/diplo/strata/) now has a "Delivery" section with the four DORA numbers
for DIPLO, drawn from the whole release history. DORA (DevOps Research and Assessment) is the standard way to ask how
well a team ships software. Think of it as Lighthouse, but for the release pipeline instead of a page.

For DIPLO a **deploy** is an **official release reaching PyPI**: every x.y.z, minor (0.7.0) and patch (0.7.1) alike
(Derek, 5 Dec 2026: "from its DORA perspective, there shouldn't be much of a difference between minor and patch").
Release candidates (older 0.x tags such as 0.7.0rc3; none are made below 1.0 since 5 Dec 2026) are counted separately:
they are not deploys, but their release pull requests count as release attempts and their PyPI upload is the first
clock of lead time.
Everything comes from data this repository already has, so no outside service is involved: git history and tags,
GitHub pull requests and workflow runs, and the upload times PyPI records.

| Number | What it is here | Better |
| --- | --- | --- |
| Deployment frequency | Official releases per week; days since the previous official release | higher / lower days |
| Lead time for changes | A change merging to `main` -> that change on PyPI. Two clocks: to the first PyPI upload (a candidate) and to the official release. Science changes (a new cutoff file or a shipped config, the same rule as the release bot) are charted on their own | lower |
| Change failure rate | Release pull requests (candidates and official) where a `tests` or `trackway` run failed before the pull request merged, as a share of all release pull requests, with a 95% range. A patch release is not counted as a failure of the release before it: patches here are planned releases, not hotfixes | lower |
| Time to restore | For a blocked release pull request: first failed run -> that version on PyPI | lower |

Cancelled runs are not failures (a newer push replaced them). Runs of other workflows do not count.

## Left out, on purpose

- **How long a found signal waits for a release before it can be vetted.** No record says which signals were held up
  for a DIPLO fix, so it cannot be measured honestly. If the hourly search ledger gets a field for "waiting for DIPLO
  x.y" with a date, the number can be added.
- **Blocks by the deep scorecard or the Fable review.** These are commit statuses, and GitHub keeps only the newest
  commit's. A release pull request blocked only by them is not counted, so the failure rate can be too low.
- Changes merged before the first PyPI upload (28-29 Nov 2026) are ignored: nothing was waiting for a release then.
- Small numbers: with a few days of history, one incident moves every figure. Read the 95% range.

## How it runs

- [`scripts/dora.py`](../scripts/dora.py) `collect` gathers the events (needs the `gh` CLI, network and full git
  history); `metrics` turns them into the numbers (pure, tested in `tests/test_dora.py`).
- The [`dora` workflow](../.github/workflows/dora.yml) runs after every PyPI upload (the publish workflow starts it),
  nightly, and by hand. It keeps `dora/events.json` and `dora/dora.json` on the `trackway-results` branch, next to the Trackway
  results. GitHub only serves 90 days of workflow runs, so each night's copy is merged into the saved one.
- The [`pages` workflow](../.github/workflows/pages.yml) draws the section from `dora/dora.json` when it rebuilds
  Strata. A new release shows up a few minutes after it reaches PyPI.
