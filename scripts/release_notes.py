"""Full notes for an official DIPLO release.

release-please writes the GitHub release for an official version from the commits since its release candidate,
which is nearly empty ("release 0.6.0"): the real changes sit in the candidates' notes. This script writes the
whole story of an official version instead, from what is already on GitHub:

  - a plain-language summary (the version's section in ROADMAP.md),
  - the science change and the deep scorecard result (the release pull request's scorecard comment),
  - every change since the previous official release, grouped, with pull request links,
  - speed (the Trackway comment on the release pull request),
  - what is next (the roadmap table), and the release candidates.

Use:
    python3 scripts/release_notes.py v0.6.0                 # print the notes
    python3 scripts/release_notes.py v0.6.0 --apply         # and replace the GitHub release's text
    python3 scripts/release_notes.py --backfill --apply     # every official release that has thin notes

The release-please workflow runs it with --apply right after it publishes an official version
(docs/RELEASING.md). Release candidates keep release-please's own short notes. Evidence is linked, never copied
from memory: a number comes from the scorecard or Trackway comment, and when a piece is missing the notes say so
instead of leaving it out. Wording rule (Derek): never "discovered", "confirmed" or "validated".
"""
import argparse
import json
import os
import re
import subprocess
import sys

REPO = os.environ.get('GITHUB_REPOSITORY', 'derek/diplo')
BANNED = re.compile(r'\b(discover\w*|confirm\w*|validat\w*)\b', re.I)
THIN = 600                      # a release body shorter than this is "thin"

GROUPS = [('feat', 'New'), ('fix', 'Fixed'), ('perf', 'Faster'), ('docs', 'Documentation'),
          ('deps', 'Behind the scenes'), ('ci', 'Behind the scenes'), ('test', 'Behind the scenes'),
          ('refactor', 'Behind the scenes'), ('build', 'Behind the scenes')]


# ---------------------------------------------------------------- versions

def parse_version(v):
    m = re.fullmatch(r'v?(\d+)\.(\d+)\.(\d+)(?:-?rc(\d+))?', v.strip())
    if not m:
        return None
    a, b, c, rc = m.groups()
    return int(a), int(b), int(c), (int(rc) if rc else float('inf'))


def is_official(tag):
    p = parse_version(tag)
    return bool(p) and p[3] == float('inf')


def previous_official(tag, tags):
    me = parse_version(tag)
    older = [t for t in tags if is_official(t) and parse_version(t) < me]
    return max(older, key=parse_version) if older else None


def candidates_of(tag, tags):
    me = parse_version(tag)[:3]
    rcs = [t for t in tags if parse_version(t) and not is_official(t) and parse_version(t)[:3] == me]
    return sorted(rcs, key=parse_version)


# ---------------------------------------------------------------- pieces (pure, tested offline)

def classify(subject):
    """'feat(x): the thing (#59)' -> ('New', 'the thing', 59), or None for commits that are not changes
    (release-please bookkeeping, the release bot's chore commits)."""
    m = re.match(r'(\w+)(?:\([^)]*\))?(!)?:\s*(.+)', subject.strip())
    if not m:
        return None
    kind, _, text = m.groups()
    if kind == 'chore':
        return None
    pr = re.search(r'\(#(\d+)\)\s*$', text)
    text = re.sub(r'\s*\(#\d+\)\s*$', '', text).strip()
    for k, title in GROUPS:
        if kind == k:
            return title, text[:1].upper() + text[1:], int(pr.group(1)) if pr else None
    return 'Other', text[:1].upper() + text[1:], int(pr.group(1)) if pr else None


def changes_section(subjects, repo=REPO):
    by = {}
    for s in subjects:
        c = classify(s)
        if c:
            by.setdefault(c[0], []).append(c)
    order = [t for t in ['New', 'Fixed', 'Faster', 'Documentation', 'Behind the scenes', 'Other'] if t in by]
    lines = []
    for title in order:
        lines.append(f'### {title}\n')
        for _, text, pr in by[title]:
            link = f' ([#{pr}](https://github.com/{repo}/pull/{pr}))' if pr else ''
            lines.append(f'- {text}{link}')
        lines.append('')
    return '\n'.join(lines).strip(), bool(by)


def roadmap_section(roadmap, minor):
    """The ROADMAP.md text for '0.6' (the paragraphs under its '### 0.6: ...' heading): (title, body) or None."""
    m = re.search(rf'^### {re.escape(minor)}(?::| )\s*(.*?)\s*$', roadmap, re.M)
    if not m:
        return None
    rest = roadmap[m.end():]
    end = re.search(r'^#{2,3} ', rest, re.M)
    body = (rest[:end.start()] if end else rest).strip()
    title = re.sub(r'\s*\((?:new|was)[^)]*\)\s*$', '', m.group(1)).strip()
    return title, body


def whats_next(roadmap, minor, how_many=3):
    """The next rows of the roadmap's 'At a glance' table after this version: [(release, what, state)]."""
    rows = []
    for line in roadmap.splitlines():
        cells = [c.strip() for c in line.strip().strip('|').split('|')]
        if line.startswith('|') and len(cells) >= 3 and re.match(r'\d+\.\d+', cells[0]) and cells[0] != '1.0':
            rows.append(cells[:3])
    keys = [tuple(int(x) for x in r[0].split(' ')[0].split('.')[:2]) for r in rows]
    me = tuple(int(x) for x in minor.split('.')[:2])
    return [r for r, k in zip(rows, keys) if k > me][:how_many]


def scorecard_summary(comment):
    """(headline, lines_same, lines_total, table) from the release bot's deep scorecard comment, or None."""
    if not comment or 'Deep scorecard' not in comment:
        return None
    head = re.search(r'\*\*Deep scorecard:.*', comment)
    rows = [l for l in comment.splitlines() if l.startswith('| `')]
    same = sum(1 for l in rows if l.rstrip('| ').endswith('same'))
    table = '\n'.join(l for l in comment.splitlines() if l.startswith('|'))
    return head.group(0), same, len(rows), table


def trackway_summary(comment):
    """The speed lines of a Trackway comment: dict(median_before, median_after, change, flags) or None."""
    if not comment or 'Release benchmark' not in comment:
        return None
    out = {'title': re.search(r'### Release benchmark: (.*)', comment).group(1).strip()}
    m = re.search(r'\| median seconds per star[^|]*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*([+-]?\d+%)', comment)
    if m:
        out['median'] = m.groups()
    m = re.search(r'\| change star by star[^|]*\|[^|]*\|[^|]*\|\s*([+-]?\d+%)', comment)
    if m:
        out['same_machine'] = m.group(1)
    out['flags'] = [l[2:].strip() for l in comment.splitlines()
                    if l.startswith('- ') and ('speed:' in l or 'not measured' in l)]
    out['science'] = '\n'.join(l for l in comment.splitlines() if l.startswith('|') and
                               not l.startswith('| Seconds') and 'seconds' not in l and not l.startswith('|---')
                               and not re.match(r'\|\s*(vetting|pixels|search|download|report|leo|aperture|quick|holdout|'
                                                r'star_fit|kepler|gaia_flags|ffi_tce)', l))
    return out


def build(info):
    """info: tag, repo, prev, rcs, subjects, roadmap, scorecard_comment, trackway_comment, scorecard_url, release_pr.
    Returns the Markdown. Every section says what it is based on, or that nothing was found."""
    repo = info.get('repo', REPO)
    tag, prev = info['tag'], info.get('prev')
    version = tag.lstrip('v')
    minor = '.'.join(version.split('.')[:2])
    out = []

    sec = roadmap_section(info.get('roadmap', ''), minor)
    if sec:
        title, body = sec
        first = body.split('\n\n')[0].strip()
        first = re.sub(r'\s*(Built|Graded)[^.]*\b(running|pull request)\b[^.]*\.', '', first)    # status of a plan, not of a release
        first = re.sub(r'\]\((?!https?:|#)([^)]+)\)', rf'](https://github.com/{repo}/blob/main/\1)', first)   # relative links
        out.append(f'## DIPLO {version}: {title}\n\n{first}\n\nMore in the [roadmap](https://github.com/{repo}/blob/main/ROADMAP.md).')
    else:
        out.append(f'## DIPLO {version}\n\nNo roadmap entry was found for {minor}; the changes are listed below.')

    sc = scorecard_summary(info.get('scorecard_comment'))
    pr = info.get('release_pr')
    if not sc and info.get('change_scorecards'):                  # the science change's own pull request ran it
        pr, comment = info['change_scorecards'][-1]
        sc = scorecard_summary(comment)
    prlink = f' ([pull request #{pr}](https://github.com/{repo}/pull/{pr}))' if pr else ''
    if sc:
        head, same, total, table = sc
        head = head.replace('**', '')
        out.append(f'## Did any result move?\n\n{head}{prlink}\n\n'
                   f'{same} of {total} scorecard lines are exactly the same as before. DIPLO may never get worse on '
                   f'this scorecard (known planets kept, planted fake planets found, false alarms on upside-down light '
                   f'curves, the settled-answer key).\n\n<details><summary>Every scorecard line</summary>\n\n{table}\n\n</details>')
    else:
        out.append(f'## Did any result move?\n\nThe deep scorecard comment was not found on the release pull request or on the change pull requests{prlink}, '
                   'so this release does not state a scorecard result here. Not measured is never a pass.')

    text, any_change = changes_section(info.get('subjects', []), repo)
    rcs = info.get('rcs', [])
    since = f'since [{prev}](https://github.com/{repo}/releases/tag/{prev})' if prev else 'since the start'
    out.append(f'## What changed {since}\n\n' + (text if any_change else 'No code or documentation changes were found.'))

    tw = trackway_summary(info.get('trackway_comment'))
    if tw:
        lines = [f'## Speed\n']
        if 'median' in tw:
            b, a, ch = tw['median']
            lines.append(f'Median time per star on the Trackway benchmark: {b} s before, {a} s now ({ch}); star by star on '
                         f'the same machine {tw.get("same_machine", "not given")}. Trackway runs the same fixed stars on '
                         f'the old and the new version taking turns ([how it works](https://github.com/{repo}/blob/main/docs/TRACKWAY.md)).')
        for f in tw['flags']:
            lines.append(f'- Flag (report only): {f}')
        lines.append(f'\n<details><summary>Trackway science numbers, {tw["title"]}</summary>\n\n{tw["science"]}\n\n</details>')
        out.append('\n'.join(lines))
    else:
        out.append('## Speed\n\nNo Trackway comment was found for this release, so no speed numbers are given.')

    nxt = whats_next(info.get('roadmap', ''), minor)
    if nxt:
        rows = '\n'.join(f'- **{r[0]}**: {r[1]} ({r[2]})' for r in nxt)
        out.append(f'## What is next\n\n{rows}\n\nThe full plan is the [roadmap](https://github.com/{repo}/blob/main/ROADMAP.md).')

    if rcs:
        links = ', '.join(f'[{t}](https://github.com/{repo}/releases/tag/{t})' for t in rcs)
        out.append(f'## Release candidates\n\nThis version was tested as {links} first. Their notes are folded into the list above.')
    if prev:
        out.append(f'**Full change list:** https://github.com/{repo}/compare/{prev}...{tag}')
    body = '\n\n'.join(out) + '\n'
    # the quoted evidence inside <details> (scorecard line names, e.g. "confirmed planets") is the tools' own text
    bad = BANNED.search(re.sub(r'<details>.*?</details>', '', body, flags=re.S))
    if bad:
        raise ValueError(f'the notes use a word the project does not use ("{bad.group(0)}"): reword the source pull request title')
    return body


# ---------------------------------------------------------------- GitHub

def gh(path, *args):
    r = subprocess.run(['gh', 'api', path, *args], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f'gh api {path}: {r.stderr.strip()}')
    return json.loads(r.stdout) if r.stdout.strip() else None


def gather(tag, repo=REPO):
    releases = gh(f'repos/{repo}/releases?per_page=100')
    tags = [r['tag_name'] for r in releases]
    prev = previous_official(tag, tags)
    sha = gh(f'repos/{repo}/commits/{tag}')['sha']
    subjects = []
    if prev:
        cmp = gh(f'repos/{repo}/compare/{prev}...{tag}?per_page=100')
        subjects = [c['commit']['message'].split('\n')[0] for c in cmp['commits']]
    roadmap_raw = gh(f'repos/{repo}/contents/ROADMAP.md?ref=main')
    import base64
    roadmap = base64.b64decode(roadmap_raw['content']).decode()
    pr = next((p for p in gh(f'repos/{repo}/commits/{sha}/pulls')
               if p['title'].startswith('chore(main): release') or 'release' in p['title']), None)
    score = track = None
    change_scores = []
    for n in sorted({int(m.group(1)) for sub in subjects for m in [re.search(r'\(#(\d+)\)\s*$', sub)] if m}):
        for c in gh(f'repos/{repo}/issues/{n}/comments?per_page=100'):
            if 'Deep scorecard' in c['body']:
                change_scores = [x for x in change_scores if x[0] != n] + [(n, c['body'])]
    if pr:
        for c in gh(f'repos/{repo}/issues/{pr["number"]}/comments?per_page=100'):
            if 'Deep scorecard' in c['body']:
                score = c['body']
            if 'Release benchmark' in c['body']:
                track = c['body']
    return dict(tag=tag, repo=repo, prev=prev, rcs=candidates_of(tag, tags), subjects=subjects, roadmap=roadmap,
                scorecard_comment=score, change_scorecards=change_scores, trackway_comment=track, release_pr=pr['number'] if pr else None)


def apply(tag, body, repo=REPO):
    rel = gh(f'repos/{repo}/releases/tags/{tag}')
    gh(f'repos/{repo}/releases/{rel["id"]}', '-X', 'PATCH', '-f', f'body={body}')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('tag', nargs='?')
    ap.add_argument('--apply', action='store_true', help='replace the GitHub release text')
    ap.add_argument('--backfill', action='store_true', help='every official release with a thin body')
    a = ap.parse_args(argv)
    if a.backfill:
        tags = [r for r in gh(f'repos/{REPO}/releases?per_page=100')
                if is_official(r['tag_name']) and len(r['body'] or '') < THIN]
        todo = [r['tag_name'] for r in tags]
    elif a.tag and is_official(a.tag):
        todo = [a.tag]
    else:
        ap.error('give an official tag (v0.6.0); release candidates keep their short notes')
    for t in todo:
        body = build(gather(t))
        print(f'===== {t}\n{body}' if not a.apply else f'{t}: {len(body)} characters')
        if a.apply:
            apply(t, body)
    return 0


if __name__ == '__main__':
    sys.exit(main())
