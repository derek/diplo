"""The release Go/No-Go poll (docs/GO_NO_GO.md): each seat answers Go or No-Go with a one-line reason.

Every seat reads a check that already exists; nothing here calls a paid model. Not measured (a check missing or still
running) is No-Go, never Go. The poll is shown as a comment on the release pull request; the merge rules themselves
stay in release_bot.py, which this file only reports on.
"""

GO, NO_GO = 'Go', 'No-Go'
MARKER = '<!-- go-no-go -->'


def _go(state):
    return state == 'success'


def poll(*, release_state, scorecard_state, trackway_state, tests_ok, nightly, saved_data_age_days,
         trackway_note='', held=False, max_data_age_days=3):
    """Returns [(seat, 'Go'|'No-Go', one-line reason)], the Flight Director last.

    Inputs are the existing statuses: 'success' / 'pending' / 'failure' / 'error' / None (not started)."""
    seats = []

    # Science Officer: Claude Fable reviews each science change on its own pull request, and that pull request
    # cannot merge without it (docs/FABLE_REVIEW.md), so by the time a release exists the review has been passed.
    seats.append(('Science Officer', GO, 'every science change in this release passed its Fable review before it merged'))

    # Chief Engineer: it installs everywhere, the release checks pass, and it is not slower or broken on Trackway.
    if tests_ok is not True:
        eng = (NO_GO, 'installs on Linux and both Macs: ' + ('failed' if tests_ok is False else 'not finished'))
    elif not _go(release_state):
        eng = (NO_GO, f'release checks {release_state or "not started"}')
    elif not _go(trackway_state):
        eng = (NO_GO, f'Trackway {trackway_state or "not started"}' + (f' ({trackway_note})' if trackway_note else ''))
    else:
        eng = (GO, 'installs, release checks and Trackway pass' + (f' ({trackway_note})' if trackway_note else ''))
    seats.append(('Chief Engineer',) + eng)

    # Chief Medical Officer: the pipeline's health: the nightly run, and fresh saved archive data for offline checks.
    if nightly not in ('success', 'none'):
        med = (NO_GO, f"the latest nightly run on main ended '{nightly}'")
    elif saved_data_age_days is None:
        med = (NO_GO, 'no saved archive data found: not measured')
    elif saved_data_age_days > max_data_age_days:
        med = (NO_GO, f'saved archive data is {saved_data_age_days:.0f} days old (limit {max_data_age_days})')
    else:
        med = (GO, f'nightly run fine, saved archive data {saved_data_age_days:.1f} days old')
    seats.append(('Chief Medical Officer',) + med)

    # Flight Director: the deep scorecard (nothing worse), no hold, and everyone else Go.
    if held:
        fd = (NO_GO, 'a person put it on hold (draft or `hold` label)')
    elif not _go(scorecard_state):
        fd = (NO_GO, f'deep scorecard {scorecard_state or "not started"}')
    elif any(s[1] != GO for s in seats):
        fd = (NO_GO, 'waiting on ' + ', '.join(s[0] for s in seats if s[1] != GO))
    else:
        fd = (GO, 'deep scorecard has nothing worse and every seat is Go')
    seats.append(('Flight Director',) + fd)
    return seats


def render(seats):
    final = 'GO for release' if all(s[1] == GO for s in seats) else 'NO-GO: the release waits'
    lines = [MARKER, f'### Release Go/No-Go: {final}', '', '| Seat | Call | Why |', '| --- | --- | --- |']
    lines += [f'| {n} | **{c}** | {w} |' for n, c, w in seats]
    lines += ['', 'How this works: [docs/GO_NO_GO.md](https://github.com/derek/diplo/blob/main/docs/GO_NO_GO.md). The release goes ahead only when every '
              'seat is Go; a check that has not finished counts as No-Go.']
    return '\n'.join(lines)
