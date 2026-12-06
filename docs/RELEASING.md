# How DIPLO releases itself

**Since 2 Dec 2026, a change that passes its checks merges and releases without anyone clicking merge.** A person
is needed only when a science number gets worse, for 1.0, or when someone marks a pull request draft or `hold`
(Derek, 2 Dec 2026: "Yes, all of it"). The work is done by the release bot,
[`scripts/release_bot.py`](../scripts/release_bot.py), run by
[`.github/workflows/release-bot.yml`](../.github/workflows/release-bot.yml). It runs when the checks finish, and once
an hour in case it missed one.

Think of Lighthouse CI with a performance budget. A build that stays inside the budget ships by itself. A build that
breaks the budget waits for a person. DIPLO's budget is the Transit Trials **deep scorecard**: known planets kept,
fake planets found, false alarms on upside-down light curves, and the settled-TOI answer key. Under the
never-get-worse rule, no number may drop.

## What each change needs before it merges

| Change | Needs | Then |
| --- | --- | --- |
| Docs, website, workflows, tests only | the tests workflow's installs on Linux and both Macs, and the Python 3.12 refusal (a push that changes only `.md` files under `docs/` or top-level docs skips the install steps and finishes green in seconds; any other file runs everything) | merges |
| Code, cutoffs or dependencies (`tools/`, `calibration/`, `pyproject.toml`) | the above, then the **deep scorecard** with nothing worse (about 1 hour, split over 8 parallel runners since 3 Dec 2026; the bot starts it once the tests pass) | merges |
| **Science change**: a new cutoff file in `calibration/` or a change to a shipped config (`tools/transit/configs/`) | the above, **Claude Fable's review** with no blocking concern ([FABLE_REVIEW.md](FABLE_REVIEW.md); status "fable review", run first: the deep scorecard starts only after it passes), and no other science change merged since the last official release (status "one science change per release") | merges; a second one waits for the next release |
| Release candidate (`release x.y.z-rcN`; 1.0 and later only since 5 Dec 2026) | the "release checks" (installs, test suite, the ruled-out real star) and the latest nightly run on main not failed | merges, tags, publishes to PyPI |
| Official release (`release x.y.z`, below 1.0) | no release candidate since 5 Dec 2026 (Derek); the full "release checks" (also TOI-270 c with 20 TRICERATOPS runs and the fifteen known answers), Trackway, and the deep scorecard on the release commit; all of these start together, as soon as the release pull request exists | merges, tags, publishes to PyPI |
| 1.0 and later, a pull request from a fork, any draft, anything labelled `hold` | a person | waits |

Not measured is never a pass. A check that is missing or still running, or a scorecard that an archive outage left
incomplete, all mean "wait". The scorecard tries an incomplete run once more after 10 minutes. A scorecard that would run past GitHub's 6-hour job limit (a slow archive, 3 Dec 2026) stops itself, keeps what it finished and continues in a new run, up to three runs; still unfinished after that, it is red ("could not be measured"). The release checks run with the network switched off (Derek, 3 Dec 2026: "Can we not have dependencies on external services in CI?"). The real star, Ember and the ten known answers replay the archive data (catalogue answers and light curves) that the latest nightly run on main saved, so an archive outage on release day does not hold a release. Only the nightly run and the report-only `archives` job talk to the archives. (From 4 Dec 2026 until 0.8.1, TRICERATOPS in the Ember check was allowed online, because it made its own catalogue, image and star-list calls; since 0.7.1 those come from the star setup the nightly run saves, so the Ember check is offline too. It can still reach GitHub, which starts the TRICERATOPS helper machines and keeps the saved runs.) If no saved data is found, the check fails ("not measured") rather than going online; run the nightly workflow on main to save fresh data. The bot merges only
the exact commit that was checked (squash merge, as release-please needs).

The release is also a **Go/No-Go poll**, as in mission control: each seat reports Go or No-Go with a one-line reason and
the release goes ahead only on all Go ([GO_NO_GO.md](GO_NO_GO.md)). The seats are the Science Officer (Claude Fable), Chief Engineer, Chief Medical Officer and Flight Director; the poll is one comment on the release pull request.

## The release train

1. A change merges, and release-please proposes the next version. **Only a change worth releasing starts a release**
   (5 Dec 2026): a `feat:`, `fix:`, `perf:`, `deps:` or `revert:` commit, a breaking change or a `Release-As:` footer.
   If main has only `docs:`, `ci:`, `chore:` or `test:` commits since the newest release, release-please's pull
   request sits idle: no checks start, nothing is frozen, and those commits ride along with the next real release
   (`release_bot.py releasable`). Before this, a roadmap edit (#111) could start a whole release.
2. (1.0 and later.) If that version has had no release candidate yet, the bot pushes the "start the release candidates" commit
   (`Release-As: x.y.z-rc1`). This is the commit a person used to open by hand (#38, #47). **The bot picks the number
   by the roadmap's rule, not by commit types** (5 Dec 2026): a science change (a new cutoff file or a shipped config)
   merged since the last official release makes the next minor version (0.8.0); anything else (speed, tooling, fixes,
   docs) makes a patch (0.7.1). release-please alone counts any `feat:` commit as a minor version, which is how 0.7.1
   was first proposed as 0.8.0 and had to be cut back by hand (#110). The bot never goes backwards: if a tag at or past
   its number already exists, release-please's number stands (`planned_version` in the bot).
   **Below 1.0 there are no release candidates** (Derek, 5 Dec 2026: "Do we actually need rc releases for patch
   releases?", "Yes", then the same for minor versions: "Could all those be lumped together?"). The official release
   pull request runs every check (installs, the full star, the known answers, Trackway, the deep scorecard, which is reused in
   minutes when the science is unchanged), and nothing installs a candidate, so a candidate only added a second full
   cycle (about 1 to 1.5 hours). release-please's pull request goes ahead as the official release; the bot pushes
   `Release-As: x.y.z` only when the roadmap rule disagrees with release-please's number. Steps 3 and 4 apply to 1.0
   and later, and to a candidate already in flight when the rule changed (0.7.1-rc1).
3. The candidate's checks pass, so it merges and goes to PyPI. Further fixes become rc2, rc3 and so on.
4. The candidate becomes official once nothing new is waiting. It does not wait for the upload to PyPI to finish (Derek, 5 Dec 2026). The bot then pushes the "official
   release" commit (`Release-As: x.y.z`, as in #48). Since 5 Dec 2026 it does not wait for a nightly run (Derek: "Let's
   absolutely get rid of" the overnight wait, "the science is being held back"): the official release pull request
   runs every check itself. The publish workflow runs beside the next step: the bot assumes it will pass. It runs the
   install tests again only when it must (5 Dec 2026): if the tagged commit has exactly the files of the release pull
   request commit whose "release checks" passed, they are not run a second time (about 35 minutes saved per release);
   a release made by hand, different files, or a check that is not green runs them all. If it fails, nothing is uploaded, an issue is opened, and the bot starts
   no further release until a person has looked. The freeze below lifts when the official version is tagged, not when
   it is uploaded.
5. The official release pull request runs everything, including the deep scorecard. The release checks, Trackway and
   the deep scorecard run side by side (they used to run one after the other, so a release waited for the sum of
   their times, not the longest). That scorecard run is the
   version's record. It merges, tags and publishes.
   Right after, the release-please workflow replaces the GitHub release's text with the full notes
   (`scripts/release_notes.py`, since 5 Dec 2026): a plain-language summary from the version's ROADMAP.md section,
   whether any result moved (the deep scorecard comment on the release pull request, or on the change's own pull
   request), every change since the previous official release with pull request links, speed (the Trackway
   comment), what is next, and the release candidates. A missing piece is stated, never skipped. Candidates keep
   release-please's short notes. Older thin notes: run the "release notes" workflow (or `scripts/release_notes.py --backfill --apply` with a token that may edit releases). Keep a
   version's ROADMAP.md section written in plain words before its release: it is the summary. The Astrobot release
   post reads these notes.
6. Within a day, Transit Trials' own bot opens the **pin bump** (`.github/workflows/diplo-pin-bump.yml` there). It
   uses that same scorecard record and does not run a second 3-hour scorecard. It merges like any other Transit
   Trials pull request.

## Speed: a scorecard is not run again for the same science

A deep scorecard takes about an hour in 16 parallel slices, and used to start again from zero on every push to a pull
request (the release pull request is rebuilt each time main moves; 0.7.1 lost 3 hours that way on 5 Dec 2026). Now the
first job of `scorecard.yml` ("reuse") takes a **science fingerprint** of the commit (`scripts/science_fingerprint.py`):
a hash of everything that can move a number, and the bot never has to know which stars a change touches.

- In the fingerprint: every file in `tools/`, `calibration/`, `tests/data/single_dip/`, `pyproject.toml`; and from
  Transit Trials the scorecard itself, its baseline, its star lists and its pinned packages (not the diplo pin).
  Left out: the version number line, the changelog, docs, workflows, scripts, other tests.
- Same fingerprint as an earlier scorecard that **passed**: its record is copied to this commit (status and pull
  request comment say "reused" and from which commit; the `deep-scorecard` record is saved again for the pin bump).
  About 2 minutes.
- Same fingerprint as a scorecard still **running**: the new run waits for it (up to 5.5 hours) and takes its result.
  A newer push no longer cancels the older run; it cancels runs only for commits that no open pull request has as its
  head any more, and only when it is not waiting for one of them.
- Anything else, anything that cannot be read, or an earlier run that failed, was cancelled, could not be measured or
  whose record expired: the whole scorecard runs. Nothing is mapped to single stars: when in doubt, everything runs.
- The fingerprint is written in the status text as `[fp ...]` and in `meta.json` (`science_fingerprint`; `reused_from`
  when reused).
- **Settle first** (Derek, 6 Dec 2026): the run waits until its commit is 20 minutes old (`SETTLE_MINUTES`). If a newer
  push replaces the commit on its branch meanwhile, the run marks it "not run: a newer commit replaced this one" and
  cancels itself before any slice starts. Commits are usually 11-16 minutes old when the scorecard starts (tests, then
  the science review), so this adds at most a few minutes. Before this, quick re-pushes cancelled five part-run
  scorecards (about 1,400 runner minutes) in 18 hours.

## The merge freeze

From the moment the bot starts a release's candidates (or release-please proposes a patch) until the official version
is tagged, **other pull requests wait** (Derek, 5 Dec 2026: "yes"). Before this, every merge rebuilt the release pull request and restarted its checks
(0.7 reached rc4 that way). A waiting pull request still gets its tests and deep scorecard, so it merges the moment
the release is out (the release wakes the bot). **Every pull request that is ready then merges in the same sweep**, and
release-please runs once after them (5 Dec 2026). Until then the bot merged one per sweep: the first merge started the
next release, which froze the others behind it, and a merge by hand in between rebuilt the release pull request and
restarted its checks.

Every open pull request shows a **"merge freeze"** status: yellow ("waits: ...") while a release is in flight, green
otherwise. The bot does not need it (it reads the freeze itself); it is there so that anyone about to merge by hand
sees that the merge would restart the release checks. On 5 Dec 2026 two merges by hand during the 0.7.1-rc1 checks
(#111, #112) restarted them twice. Making the status a required check in the repository's branch settings would turn
the freeze into a rule for everyone; that is Derek's call. Ways through:

- A pull request that fixes the release itself carries the label `release-fix` and merges normally.
- A draft or `hold` on the release pull request (a person has taken over) lifts the freeze, so a stuck release cannot
  lock the repository.
- The repository variable `RELEASE_FREEZE` set to `off` lifts it for everyone.

## Release threads

Every DIPLO release gets its **own thread**: each release candidate, each official release and each patch (for
example "Diplo 0.7.1-rc1", then "Diplo 0.7.1"). Derek, 5 Dec 2026, replacing the 3 Dec rule of keeping at least two
threads open. When a release ships, the project's coordinator opens the thread for the next one in the same turn, so
the next change is always being built. The release rules still apply to each: one science change per minor release,
and a release built on an unreleased one waits for it (for example 0.7 waits for 0.6).

## Stopping it

- **One pull request:** mark it draft or add the label `hold`.
- **Everything:** set the repository variable `RELEASE_BOT` to `off` (Settings > Secrets and variables > Actions >
  Variables). Merging by hand still works as before.
- **A release that should not have gone out:** revert its merge. The revert becomes the next release.
  PyPI keeps the old version, but Transit Trials pins an exact version, so it moves only through its own pin bump.

## What stays with Derek

- 1.0 and every later version. 1.0 waits for professional review ([BEFORE_1_0.md](BEFORE_1_0.md#before-10)).
- Zenodo.
- Any trade-off: a change where a number gets worse. It waits with a red "deep scorecard" status, and Derek decides.
- The test on his own Mac ([RELEASE_TEST.md](RELEASE_TEST.md)), now only before 1.0. The CI installs on Linux,
  Intel Mac and Apple-silicon Mac run on every release.
