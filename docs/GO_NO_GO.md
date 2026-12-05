# Release Go/No-Go

**Since 5 Dec 2026** (Derek: "mission control's Go. No Go.") a release is a poll. Each seat in the control room
looks at its own part of the release and answers **Go** or **No-Go** with a one-line reason. The release goes ahead
only when every seat says Go. A seat that cannot tell (a check missing, an outage, not measured) says No-Go: not
measured is never a pass.

Seats are named by job title only. Each seat is an existing check, so a seat adds no new cost unless it says so below.

| Seat | Owns | Its Go/No-Go comes from | Cost |
| --- | --- | --- | --- |
| **Science Officer** | Can the science results quietly get worse? | Claude Fable's review, status "fable review" ([FABLE_REVIEW.md](FABLE_REVIEW.md)), asked once per release on the change's final state | about $0.70 to $1.40 per release |

More seats (Chief Engineer, Chief Medical Officer and others) are proposed in the project thread and are added to this
table when Derek agrees to them. Until then the other release checks (installs, deep scorecard, Trackway) run exactly
as in [RELEASING.md](RELEASING.md).
