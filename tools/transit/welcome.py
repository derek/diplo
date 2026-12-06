"""What `diplo` says to someone new: the welcome (`diplo` with nothing after it), the guide for AI helpers
(`diplo guide`, the AGENTS.md shipped in this package) and the starting stars (`diplo suggest`).

Display only, and fast: nothing here imports numpy or touches the network, so the welcome appears at once.
Derek, 5 Dec 2026: "anyone in the world with Claude, or in the future any LLM, can planet hunt. We need to make
this a great user experience for astronomy novices": load very quickly, say what the tool is, then ask what to
look for or recommend a start.
"""
import os

from . import __version__

GUIDE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'AGENTS.md')

# (group, TIC, name, what it is, what to expect, extra arguments). Every star here has a known answer, so a
# first hunt shows something real. Candidates are Transit Trials cases (https://derek.io/transit-trials/).
STARTERS = (
    ('Warm-up: a known planet', 259377017, 'TOI-270',
     'a small red dwarf with three known planets (published in 2019)',
     'Expect a dip every 5.66 days, 0.35% deep (the planet TOI-270 c) that passes the tests and is '
     'flagged as already known.', ''),
    ('A project candidate', 402710280, 'Outpost',
     "a Transit Trials Strong candidate: a small dip on a 36-day orbit, so TESS has caught only four of its dips",
     'With only four dips the search may miss it on its own, so this tests the known period.', '--period 36.34'),
    ('A project candidate', 38699429, 'Ember',
     'a Transit Trials Vetted candidate around a small, cool red dwarf',
     'Expect a dip every 11.7 days.', ''),
    ('A project candidate', 93622019, 'Goliath',
     'a Transit Trials Vetted candidate: a deep dip, Jupiter-sized or a little bigger if it is a planet',
     'Expect a dip every 2.12 days.', ''),
    ('An impostor', 278139343, 'Decoy',
     'it looked like a small planet, but the dip comes from a faint pair of stars behind the target',
     'Expect a dip every 6.20 days that fails a test about where the dimming comes from.', '--period 6.2016'),
    ('Nothing there', 229738635, 'a Sun-like star',
     'a star with no known planet',
     'Expect no signal that passes. Most stars look like this, and that is a real result.', ''),
)


def welcome():
    lines = [
        f'DIPLO {__version__}: planet hunting in NASA TESS data',
        '',
        'When a planet passes in front of its star, the star dims a tiny bit, the same amount every orbit.',
        "DIPLO reads a star's brightness measured by NASA's TESS space telescope, looks for a small dip that",
        'repeats, and runs tests to rule out the usual impostors (two stars eclipsing each other, another star',
        'in the same pixels, starspots). What survives is a candidate, not yet a planet.',
        '',
        'Where to start (a hunt takes a few minutes):',
        '  diplo TIC259377017       warm-up: TOI-270, a star with known planets, so you can see a real signal',
        '  diplo suggest            more starting stars: project candidates, an impostor, an empty star',
        '  diplo TIC<number>        any star TESS has watched (its TIC number, e.g. from ExoFOP or SIMBAD)',
        '  diplo check              is this computer ready?',
        '',
        'Using an AI assistant? Ask it to run "diplo guide" first: it explains how to help you hunt.',
    ]
    print('\n'.join(lines))
    return 0


def guide():
    with open(GUIDE, encoding='utf-8') as fh:
        print(fh.read())
    return 0


def suggest():
    print('Starting stars. Each has a known answer, so you can see what DIPLO finds and how the tests work.\n')
    group = None
    for g, tic, name, what, expect, extra in STARTERS:
        if g != group:
            print(g)
            group = g
        cmd = f'diplo TIC{tic}' + (f' {extra}' if extra else '')
        print(f'  {cmd}')
        print(f'      {name}: {what}.')
        print(f'      {expect}')
    print('\nFor a real hunt, pick a star with no known planet: most show nothing, and a dip that survives every '
          'test is worth a closer look.')
    return 0
