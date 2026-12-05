# Release Go/No-Go

**Since 5 Dec 2026** (Derek: "mission control's Go. No Go.") a release is a poll. Each seat in the control room
looks at its own part of the release and answers **Go** or **No-Go** with a one-line reason. This poll is report-only for now: the release bot
merges on the checks and the deep scorecard, and a No-Go here does not stop it. Meant rule: the release goes ahead
only when every seat says Go. A seat that cannot tell (a check missing, an outage, not measured) says No-Go: not
measured is never a pass.

Seats are named by job title only. Each seat is an existing check, so a seat adds no new cost unless it says so below.

| Seat | Owns | Its Go/No-Go comes from | Cost |
| --- | --- | --- | --- |
| **Science Officer** | Can the science results quietly get worse? | Claude Fable's review of each science change on its own pull request ([FABLE_REVIEW.md](FABLE_REVIEW.md)), asked once per release on the change's final state | about $0.70 to $1.40 per release |
| **Chief Engineer** | Does it install and run, and is it not slower? | installs on Linux and both Macs, "release checks", Trackway (science numbers and the 20% slower gate) | none |
| **Chief Medical Officer** | Is the pipeline healthy? | the latest nightly run on main, and saved archive data no more than 3 days old (the offline checks replay it) | none |
| **Flight Director** | Is everything in, and nothing worse? | the deep scorecard with nothing worse, no draft or `hold`, and every other seat Go | none |
| **Quartermaster** | Can we afford and keep running this release? | the API key's expiry (about 2 Jan 2027: No-Go within 3 days) and what Fable reviews cost in the last 30 days, read from their own comments, against a $200 monthly budget (repository variable `FABLE_BUDGET`). The credit balance itself cannot be read with an API key, so this seat does not claim it | none |
| **Communications Officer** | Is what goes out written? | the version's ROADMAP.md section has a plain first paragraph (it becomes the release summary), no TODO or TBD, and Astrobot answers (it posts only once the release is on PyPI). The full release notes are written after the official release | none |
| **Counselor** | Does the wording follow our rules? | the roadmap section and the changelog say none of "discovered", "confirmed" or "validated" and never a "strong planet" style tier. Words inside double quotes are someone else's (a tool's message) and are skipped | none |
| **Helmsman** | Is it the right release? | at most one science change since the last official release, none in a patch, and the version is the next one in the roadmap's "At a glance" table | none |

The poll is one comment on the release pull request, edited in place by the release bot (`scripts/go_no_go.py`). It
reports the checks the bot already waits for, so it does not change what merges. Ideas for more seats go in a GitHub Discussion (a Security Chief for dependency scans was left out for now).
