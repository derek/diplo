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
# first hunt shows something real. Each was run with the quick config on 5 Dec 2026 before it was listed here
# (Outpost and Goliath were left out: the search does not find Outpost's four dips in the sectors it can read,
# and Goliath has no SPOC light curve). Candidates are Transit Trials cases (https://derek.io/transit-trials/).
STARTERS = (
    ('Warm-up: a known planet', 259377017, 'TOI-270',
     'a small red dwarf with three known planets (published in 2019)',
     'Expect a dip every 5.66 days, 0.35% deep (the planet TOI-270 c) that passes the tests and is '
     'flagged as already known.', ''),
    ('A project candidate', 38699429, 'Ember',
     'a Transit Trials Vetted candidate around a small, cool red dwarf',
     "Expect a deep dip every 11.7 days (2.4%) that passes the tests; NASA's automatic search flagged it "
     'too. The star has years of data, so this hunt takes about 15 minutes.', ''),
    ('An impostor', 278139343, 'Decoy',
     'it looked like a small planet, but the dip comes from a faint pair of stars behind the target',
     'Expect a dip every 6.20 days that fails several tests, including the one that asks which star '
     'the dimming comes from.', '--period 6.2016'),
    ('Nothing there', 229738635, 'a Sun-like star',
     'a star with no known planet',
     'Expect only a weak dip, no stronger than noise, that does not hold up. Most stars look like '
     'this, and that is a real result.', ''),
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
        '  diplo suggest            more starting stars: a project candidate, an impostor, an empty star',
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
