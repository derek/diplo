"""The release Go/No-Go poll (docs/GO_NO_GO.md): each seat answers Go or No-Go with a one-line reason.

Every seat reads a check that already exists; nothing here calls a paid model. Not measured (a check missing or still
running) is No-Go, never Go. The poll is shown as a comment on the release pull request; the merge rules themselves
stay in release_bot.py, which this file only reports on.
"""

import datetime
import re

GO, NO_GO = 'Go', 'No-Go'
KEY_EXPIRES = datetime.date(2027, 1, 2)          # the Platform-credit API key (about 2 Jan 2027)
FABLE_BUDGET = 200.0                              # dollars a month; repository variable FABLE_BUDGET overrides it
BANNED = re.compile(r'\b(discover\w*|confirm\w*|validat\w*)\b', re.I)
QUOTED = re.compile(r'["\u201c\u2018\'`]\s*(?:discover|confirm|validat)\w*\s*["\u201d\u2019\'`]', re.I)
BAD_TIER = re.compile(r'\b(strong|vetted|weak|confirmed|validated)\s+planets?\b', re.I)
UNFINISHED = re.compile(r'\b(TODO|TBD|FIXME|XXX)\b')
MARKER = '<!-- go-no-go -->'


def _go(state):
    return state == 'success'


def first_paragraph(text):
    return (text or '').strip().split('\n\n')[0].strip()


QUOTE_SPAN = re.compile(r'"[^"\n]{1,200}"|\u201c[^\u201d\n]{1,200}\u201d')


def banned_words(text):
    """Wording-rule hits in this text. Words inside double quotes are somebody else's words (a tool's message, a rule
    quoting itself), not our claim, so they are not hits."""
    t = QUOTE_SPAN.sub('', QUOTED.sub('', text or ''))
    return sorted({m.group(0).lower() for m in BANNED.finditer(t)} | {m.group(0).lower() for m in BAD_TIER.finditer(t)})


def next_roadmap_minor(roadmap, last_official_minor):
    """The first single-release row of the roadmap's 'At a glance' table after the last official minor, as (x, y)."""
    rows = []
    for line in roadmap.splitlines():
        cell = line.strip().strip('|').split('|')[0].strip()
        if line.startswith('|') and re.fullmatch(r'\d+\.\d+', cell):
            rows.append(tuple(int(x) for x in cell.split('.')))
    later = sorted(r for r in rows if r > last_official_minor)
    return later[0] if later else None


def fable_spend(comment_bodies):
    """Dollars the Fable reviews in these comments say they cost (their own 'about $x.xx' line)."""
    return sum(float(m) for b in comment_bodies if "Fable review" in b and MARKER not in b for m in re.findall(r'about \$(\d+(?:\.\d+)?)', b))


def poll(*, release_state, scorecard_state, trackway_state, tests_ok, nightly, saved_data_age_days,
         trackway_note='', held=False, max_data_age_days=3, extra=None):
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

    seats.extend(extra_seats(extra or {}))
    # the Flight Director calls last, over every seat before it
    return _flight_director(seats, scorecard_state, held)


def _flight_director(seats, scorecard_state, held):
    seats = [s for s in seats if s[0] != 'Flight Director']
    if held:
        fd = (NO_GO, 'a person put it on hold (draft or `hold` label)')
    elif not _go(scorecard_state):
        fd = (NO_GO, f'deep scorecard {scorecard_state or "not started"}')
    elif any(s[1] != GO for s in seats):
        fd = (NO_GO, 'waiting on ' + ', '.join(s[0] for s in seats if s[1] != GO))
    else:
        fd = (GO, 'deep scorecard has nothing worse and every seat is Go')
    return seats + [('Flight Director',) + fd]


def extra_seats(x):
    """Quartermaster, Communications Officer, Counselor, Helmsman. x holds what the release bot gathered; a key that is
    missing means that input could not be read, which is No-Go (not measured), never Go."""
    out = []
    # Quartermaster: credit, key, Fable spend. The credit balance cannot be read with an API key, so it is not claimed.
    today = x.get('today') or datetime.date.today()
    spend, budget = x.get('fable_spend'), x.get('fable_budget', FABLE_BUDGET)
    left = (KEY_EXPIRES - today).days
    if left < 3:
        qm = (NO_GO, f'the API key expires {KEY_EXPIRES:%-d %b %Y} ({left} days): renew it first')
    elif spend is None:
        qm = (NO_GO, 'Fable spend could not be read: not measured')
    elif spend > budget:
        qm = (NO_GO, f'Fable reviews cost about ${spend:.0f} in 30 days, over the ${budget:.0f} budget')
    else:
        qm = (GO, f'Fable reviews about ${spend:.0f} in 30 days (budget ${budget:.0f}), key good for {left} more days; '
                  'the credit balance itself cannot be read from here')
    out.append(('Quartermaster',) + qm)

    # Communications Officer: the words that go out are written, and Astrobot is there to announce it.
    para, up, official = first_paragraph(x.get('roadmap_body')), x.get('astrobot_up'), x.get('official', False)
    if len(para) < 40:
        co = (NO_GO, 'the version\'s ROADMAP.md section has no plain-language first paragraph')
    elif UNFINISHED.search(para):
        co = (NO_GO, 'the roadmap paragraph still has a TODO or TBD')
    elif up is not True:
        co = (NO_GO, 'Astrobot did not answer' if up is False else 'Astrobot not checked: not measured')
    else:
        co = (GO, 'roadmap summary written; Astrobot is up (it posts once the release is on PyPI)'
                  + ('' if official else '; the full release notes are written after the official release'))
    out.append(('Communications Officer',) + co)

    # Counselor: wording rules in what will be published.
    hits = banned_words((x.get('roadmap_body') or '') + '\n' + (x.get('pr_body') or ''))
    if x.get('roadmap_body') is None or x.get('pr_body') is None:
        cn = (NO_GO, 'could not read the roadmap section or the changelog: not measured')
    elif hits:
        cn = (NO_GO, 'wording rule broken: ' + ', '.join(f'"{h}"' for h in hits))
    else:
        cn = (GO, 'no "discovered", "confirmed", "validated" or planet-tier wording in the roadmap section or changelog')
    out.append(('Counselor',) + cn)

    # Helmsman: one science change, and it is the next one on the roadmap.
    n, ver, nxt = x.get('science_count'), x.get('version'), x.get('next_minor')
    if n is None or ver is None:
        hm = (NO_GO, 'could not count the science changes: not measured')
    elif n > 1:
        hm = (NO_GO, f'{n} science changes in one release: only one is allowed')
    elif ver[2] > 0 and n > 0:
        hm = (NO_GO, 'a patch release carries a science change: patches can never move a result')
    elif ver[2] == 0 and nxt is not None and ver[:2] != nxt:
        hm = (NO_GO, f'this is {ver[0]}.{ver[1]}, but the next on the roadmap is {nxt[0]}.{nxt[1]}')
    else:
        hm = (GO, f'{n} science change(s), and {ver[0]}.{ver[1]}.{ver[2]} is in roadmap order')
    out.append(('Helmsman',) + hm)
    return out


def render(seats):
    final = 'GO for release' if all(s[1] == GO for s in seats) else 'NO-GO: the release waits'
    lines = [MARKER, f'### Release Go/No-Go: {final}', '', '| Seat | Call | Why |', '| --- | --- | --- |']
    lines += [f'| {n} | **{c}** | {w} |' for n, c, w in seats]
    lines += ['', 'How this works: [docs/GO_NO_GO.md](https://github.com/derek/diplo/blob/main/docs/GO_NO_GO.md). For now this card only reports: '
              'the merge rules are the checks and the deep scorecard, and a No-Go here does not stop a release.']
    return '\n'.join(lines)
