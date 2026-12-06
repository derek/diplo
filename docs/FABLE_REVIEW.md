# Claude Fable reviews every science change

**Since 4 Dec 2026** (Derek: "Yes"), a change that switches on new science gets a second reader before it merges: Claude
Fable (`claude-fable-5-2`, Anthropic's most capable model). The deep scorecard checks that a fixed set of known answers did
not get worse. The reviewer looks for what that set cannot show: a failure counted as a pass, real and upside-down data
treated differently, a cutoff tuned to particular stars, a claim in the design note the code does not carry out.

## When it runs
- A pull request that adds a cutoff file in `calibration/` or changes a shipped config in `tools/transit/configs/` (the
  bot's definition of a science change). Speed-only, install, docs and website changes skip it (they cannot move a
  result, and the deep scorecard or the DIPLO case re-runs already cover them). Release pull requests skip it too: the
  science change they carry was reviewed on its own pull request.
- The release bot starts it (`.github/workflows/fable-review.yml`) **once the tests have passed** on the commit, and
  **before the deep scorecard**: the scorecard starts only on a commit whose review found nothing blocking (or that a
  person marked `review-answered`). Since 6 Dec 2026 (Derek: "Absolutely fixed the ordering"). Before that the review
  came after the scorecard, so when Fable asked for a fix (0.8.0, #117) the hour-long scorecard ran twice; now a fix
  costs a second review (minutes, about $1) instead. It is still asked once per final state, not once per push
  (Derek, 5 Dec 2026: "do it once per release"): a push that fails the tests costs nothing, a push after a review is
  a new final state and is reviewed again, and a change waiting behind another science change (one per release) is
  not reviewed until its turn.
- **A push that changes no science file is not reviewed again** (Derek, 6 Dec 2026, to cut Platform spend): if an
  earlier commit of the same pull request has a review answer (`success` or `failure`) and nothing under `tools/`,
  `calibration/` or `pyproject.toml` changed since, the release bot copies that answer to the new commit ("same
  science as abc1234: its review stands"). A carried-over `failure` still needs a fix in the science files (which is
  reviewed again) or `review-answered`. An `error` is never carried over. When the comparison cannot be made, it
  reviews again. Overnight 5-6 Dec, 2 of 7 reviews were of commits whose science files had not changed.
- Fable is the release's **Science Officer** in the Go/No-Go poll ([GO_NO_GO.md](GO_NO_GO.md)): `success` is Go,
  `failure` or `error` is No-Go.
- It reads the description, the diff (design note, cutoff file and tests included), `AGENTS.md`, `ROADMAP.md` and the
  deep scorecard table if one is already on the pull request (usually there is none yet: the scorecard runs after the
  review, so the review says what the scorecard must cover). It changes no code.

## What it says
A comment on the pull request and a status called **fable review**:
- `success`: nothing blocking (serious and minor notes are still posted).
- `failure`: at least one **blocking** concern, meaning it can name the concrete way results get worse or a failure is
  counted as a pass, with file and line. The pull request waits.
- `error`: not measured (no key, API outage, refusal, cut-off answer). Waits, like every unmeasured check.

To go ahead past a blocking review, a person reads it and adds the label **`review-answered`** (Derek, or a fix is
pushed and the review runs again). The label lifts only this review, never the scorecard.

## Cost and time
**Model: Claude Opus 5.5 since 6 Dec 2026** (Derek: "Opus review instead of Fable, for now"). Opus costs half of
Fable 5.2 per token ($4 / $20 against $8 / $40 per million). Everything else is unchanged, including the status name
`fable review`. To go back, set `MODEL` in `scripts/fable_review.py` to `claude-fable-5-2`. Fable found the
dust-fix problems on #131; whether Opus catches the same kind of thing is not measured yet.

Since 6 Dec 2026 (Derek) a change's **first review runs at high effort** and a **re-review after a fix at medium**
(`--effort auto` in `scripts/fable_review.py`; before, every review ran at high). At high effort, the
six reviews of 5-6 Dec cost $0.69 to $1.71 each (16,000 to 27,000 tokens written, about three quarters of the cost),
about 70% of all Platform credit spent in that time. Most real catches came from first reviews; re-reviews mostly check a fix. Check the
re-reviews' cost line and whether they still catch a fix that did not work.

Measured by replaying 0.6's mirror-test pull request (#60, 975 added lines, 27,000 tokens in): **4.1 minutes and
$1.35** (49,235 tokens read incl. thinking, 23,962 written, at $8 / $40 per million). Expect about 2 to 10 minutes
and $1 to $5 per science change; a very large diff is cut at 600,000 characters and the review says so. One run is not
a distribution. The replay output is at `/mnt/project-files/fable-review/replay-pr60-mirror-test.md` in the project files.

## Setup and stopping it
- **Needs the repository secret `ANTHROPIC_API_KEY`** (Settings > Secrets and variables > Actions > Secrets), the Platform
  credit key, which expires about 2 Jan 2027. Without it the status is `error` and science changes wait.
- Stop asking for it: repository variable `FABLE_REVIEW` = `off`. Then science changes need only the scorecard, as before.
- Rules the code enforces: the answer must be a finished, readable review; anything else is `error`, never `success`.
