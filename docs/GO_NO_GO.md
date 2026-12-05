# Release Go/No-Go

**Since 5 Dec 2026** (Derek: "mission control's Go. No Go.") a release is a poll. Each seat in the control room
looks at its own part of the release and answers **Go** or **No-Go** with a one-line reason. The release goes ahead
only when every seat says Go. A seat that cannot tell (a check missing, an outage, not measured) says No-Go: not
measured is never a pass.

Seats are named by job title only. Each seat is an existing check, so a seat adds no new cost unless it says so below.

| Seat | Owns | Its Go/No-Go comes from | Cost |
| --- | --- | --- | --- |
| **Science Officer** | Can the science results quietly get worse? | Claude Fable's review of each science change on its own pull request ([FABLE_REVIEW.md](FABLE_REVIEW.md)), asked once per release on the change's final state | about $0.70 to $1.40 per release |
| **Chief Engineer** | Does it install and run, and is it not slower? | installs on Linux and both Macs, "release checks", Trackway (science numbers and the 20% slower gate) | none |
| **Chief Medical Officer** | Is the pipeline healthy? | the latest nightly run on main, and saved archive data no more than 3 days old (the offline checks replay it) | none |
| **Flight Director** | Is everything in, and nothing worse? | the deep scorecard with nothing worse, no draft or `hold`, and every other seat Go | none |

The poll is one comment on the release pull request, edited in place by the release bot (`scripts/go_no_go.py`). It
reports the checks the bot already waits for, so it does not change what merges. Ideas for more seats (a Quartermaster
for API credit and key expiry, for example) go in a GitHub Discussion.
