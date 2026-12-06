"""Claude Fable's review of a science change: a second reader whose job is to find how the change could quietly make
results worse (docs/FABLE_REVIEW.md).

    python3 scripts/fable_review.py --pr 60 --dry-run          # show what would be sent and its size, spend nothing
    python3 scripts/fable_review.py --pr 60 --out review.json  # review, print it, change nothing on GitHub
    python3 scripts/fable_review.py --pr 60 --post --sha SHA   # the release bot's run: comment + "fable review" status

It reads the pull request's description and diff (design note, new cutoff file, tests included), the project rules
(AGENTS.md) and the roadmap entry, and the deep scorecard table if one is already on the pull request. It never
changes code. The key comes from ANTHROPIC_API_KEY (a repository secret) and is never printed.

Status written with --post (never a pass unless a review was actually read):
  success  the review ran and found nothing blocking (serious and minor notes are still posted)
  failure  at least one BLOCKING concern: the pull request waits for a fix or for Derek's `review-answered` label
  error    not measured: no key, API error, refusal, cut-off or unreadable answer. Waits, like any unmeasured check.
"""
import argparse
import json
import os
import subprocess
import sys
import time

REPO = os.environ.get('GITHUB_REPOSITORY', 'derek/diplo')
# Opus since 6 Dec 2026 (Derek: "Opus review instead of Fable, for now"; half Fable's price). To go back, set the
# default below back to claude-fable-5-2 (or set REVIEW_MODEL in the workflow). The status keeps its name "fable review" (the release bot reads it).
PRICES = {'claude-opus-5-5': (4.00, 20.00), 'claude-fable-5-2': (8.00, 40.00)}   # $ per million tokens, standard
MODEL = os.environ.get('REVIEW_MODEL') or 'claude-opus-5-5'
PRICE_IN, PRICE_OUT = PRICES.get(MODEL, PRICES['claude-fable-5-2'])            # unknown model: the dearer price
CONTEXT = 'fable review'
MAX_DIFF_CHARS = 600_000                    # about 150k tokens; a bigger change is reviewed in part and says so
FOOTER = '\n\n---\n_Posted by the release bot\'s science review (docs/FABLE_REVIEW.md)_'

SYSTEM = """You are the second reader of a change to DIPLO, an open-source toolkit that searches public telescope \
data (TESS, Gaia) for planet candidates and vets them. The project lead is a web developer, not an astronomer. A \
person or another Claude wrote the change; an automatic scorecard checks that a fixed set of known answers did not \
get worse. Your job is the part the scorecard cannot do: find ways this change could quietly make real results worse, \
or make a result look better than it is, that the scorecard's fixed answers would not show.

Look hard at these, in this order:
1. Anything that could count an outage, timeout, empty input, missing value or failed calibration as a pass \
(it must be "not measured", and a not-measured gate can never let a candidate through).
2. Real and upside-down (null) data treated differently at any step (clipping, masks, gates, duplicates), which makes \
the false-alarm cutoff meaningless. Real signal leaking into the noise estimate.
3. A threshold, cutoff or test loosened, or tuned after looking at particular stars (look for `motivated_by`, \
star names or ids in code, tests or docs). Frozen files in calibration/ edited instead of a new version added.
4. A new test or gate that was never made to fail on purpose, a sensitivity test that starts at the best fit, a \
hold-out fit started from a fit that saw the held-out data.
5. Claims in the design note that the diff does not do, numbers quoted without a source, fractions from small samples \
without a range, wording like "validated", "confirmed" or "planet" for a candidate.
6. Old configs no longer giving exactly the old results (a new version must be switched on only through a new cutoff \
file and a new shipped config version).
7. Plain bugs in the new code: off-by-one, units, silent exception handling, wrong default, a test that cannot fail.
Also say what the scorecard CANNOT see about this change and what check would see it.

Rules for your answer:
- Open with the verdict. Write for a non-astronomer: plain words, no jargon without a short explanation.
- "blocking" = you can name the concrete mechanism by which results get worse or a failure is counted as a pass, \
and point to file and line in the diff. Do not mark something blocking on a feeling; use "serious" for a real worry \
you cannot prove and "minor" for the rest. An honest "no blocking concerns" is a good answer, never invent findings.
- Judge only what the material below shows. Say what you could not see (for example a truncated diff, or a scorecard \
that had not finished) in `could_not_check`.
- Quote file and line from the diff for every finding. Never invent a file, line, number or test name.
- Never call a candidate a planet and never use the word "validated".
"""

SCHEMA = {
    'type': 'object',
    'properties': {
        'verdict': {'type': 'string', 'enum': ['no_blocking_concerns', 'blocking_concerns']},
        'summary': {'type': 'string'},
        'findings': {'type': 'array', 'items': {
            'type': 'object',
            'properties': {
                'severity': {'type': 'string', 'enum': ['blocking', 'serious', 'minor']},
                'title': {'type': 'string'},
                'what_could_go_wrong': {'type': 'string'},
                'where': {'type': 'string'},
                'check_that_would_show_it': {'type': 'string'},
            },
            'required': ['severity', 'title', 'what_could_go_wrong', 'where', 'check_that_would_show_it'],
            'additionalProperties': False}},
        'scorecard_cannot_see': {'type': 'string'},
        'could_not_check': {'type': 'string'},
    },
    'required': ['verdict', 'summary', 'findings', 'scorecard_cannot_see', 'could_not_check'],
    'additionalProperties': False,
}


def gh(path, accept=None):
    cmd = ['gh', 'api', path] + (['-H', f'Accept: {accept}'] if accept else [])
    out = subprocess.run(cmd, capture_output=True, text=True)
    if out.returncode != 0:
        raise RuntimeError(f'gh api {path}: {out.stderr.strip() or out.stdout.strip()}')
    return out.stdout


def reviewed_before(pr, sha):
    """True when another commit of this pull request already has a finished Fable review (success or failure)."""
    try:
        commits = [c['sha'] for c in json.loads(gh(f'repos/{REPO}/pulls/{pr}/commits?per_page=100'))]
        for c in commits:
            if c == sha:
                continue
            for st in json.loads(gh(f'repos/{REPO}/commits/{c}/statuses?per_page=100')):
                if st['context'] == 'fable review':
                    if st['state'] in ('success', 'failure'):
                        return True
                    break
    except Exception as e:                                 # unsure: treat as a first review (the stronger one)
        print(f'could not look for an earlier review: {e}')
    return False


def pick_effort(effort, first):
    """`auto` (the default since 6 Dec 2026, Derek): high for a change's first review, where the real catches were
    found, and medium for a re-review after a fix, which mostly checks that the fix worked."""
    if effort != 'auto':
        return effort
    return 'high' if first else 'medium'


def gather(pr):
    """Everything the reviewer reads, as one text, plus notes about what was cut."""
    meta = json.loads(gh(f'repos/{REPO}/pulls/{pr}'))
    diff = gh(f'repos/{REPO}/pulls/{pr}', accept='application/vnd.github.v3.diff')
    notes = []
    if len(diff) > MAX_DIFF_CHARS:
        notes.append(f'The diff is {len(diff):,} characters; only the first {MAX_DIFF_CHARS:,} are shown.')
        diff = diff[:MAX_DIFF_CHARS]
    comments = json.loads(gh(f'repos/{REPO}/issues/{pr}/comments?per_page=100'))
    card = next((c['body'] for c in reversed(comments) if c['body'].lstrip().startswith('**Deep scorecard')), None)
    rules = open('AGENTS.md').read() if os.path.exists('AGENTS.md') else '(AGENTS.md not found)'
    roadmap = open('ROADMAP.md').read() if os.path.exists('ROADMAP.md') else '(ROADMAP.md not found)'
    if card is None:
        notes.append('No deep scorecard result is on the pull request: it runs after this review. Say what it must '
                     'cover rather than assuming its answer.')
    text = (f'# Pull request #{pr}: {meta["title"]}\n\n{meta.get("body") or "(no description)"}\n\n'
            f'# Project rules (AGENTS.md)\n{rules}\n\n# Roadmap (ROADMAP.md)\n{roadmap}\n\n'
            f'# Deep scorecard result so far\n{card or "(not available yet)"}\n\n'
            f'# The diff\n{diff}\n')
    return meta, text, notes


def cost(usage):
    return (usage['input_tokens'] * PRICE_IN + usage['output_tokens'] * PRICE_OUT) / 1e6


def review(text, effort='medium'):
    """Ask Fable. Returns (answer dict or None, usage dict, problem or None). Never raises on an API failure."""
    key = os.environ.get('ANTHROPIC_API_KEY')
    if not key:
        return None, {}, 'ANTHROPIC_API_KEY is not set (add it as a repository secret)'
    try:
        import anthropic
        client = anthropic.Anthropic(api_key=key, timeout=3000.0)
        with client.messages.stream(
                model=MODEL, max_tokens=32000,
                output_config={'effort': effort, 'format': {'type': 'json_schema', 'schema': SCHEMA}},
                system=SYSTEM, messages=[{'role': 'user', 'content': text}]) as stream:
            msg = stream.get_final_message()
    except Exception as e:                                 # an outage is "not measured", never a pass
        return None, {}, f'API call failed: {type(e).__name__}: {str(e)[:200]}'
    usage = dict(input_tokens=msg.usage.input_tokens, output_tokens=msg.usage.output_tokens)
    if msg.stop_reason != 'end_turn':
        return None, usage, f'the answer ended with stop_reason {msg.stop_reason!r}, not a finished review'
    body = ''.join(b.text for b in msg.content if b.type == 'text')
    try:
        return json.loads(body), usage, None
    except ValueError:
        return None, usage, 'the answer was not readable JSON'


def render(ans, usage, secs, notes, sha, run_url):
    blocking = [f for f in ans['findings'] if f['severity'] == 'blocking']
    head = (f'**{"Fable" if "fable" in MODEL else "Opus"} review: {"BLOCKING concerns" if blocking else "no blocking concerns"}**'
            + (f' (commit {sha[:7]}, [run]({run_url}))' if run_url else f' (commit {sha[:7]})'))
    out = [head, '', ans['summary'], '']
    for sev in ('blocking', 'serious', 'minor'):
        for f in (x for x in ans['findings'] if x['severity'] == sev):
            out += [f'- **{sev.upper()}: {f["title"]}** ({f["where"]})', f'  {f["what_could_go_wrong"]}',
                    f'  _Check that would show it:_ {f["check_that_would_show_it"]}']
    if not ans['findings']:
        out.append('_No findings._')
    out += ['', f'**What the scorecard cannot see:** {ans["scorecard_cannot_see"]}',
            f'**What this review could not check:** {ans["could_not_check"]}']
    for n in notes:
        out.append(f'_Note: {n}_')
    if blocking:
        out += ['', 'To go ahead anyway, a person reads this and adds the label `review-answered`; or push a fix '
                    '(the review runs again on the new commit).']
    out += ['', f'_{MODEL}, {usage["input_tokens"]:,} tokens in, {usage["output_tokens"]:,} out, '
                f'about ${cost(usage):.2f}, {secs / 60:.1f} min_']
    return '\n'.join(out) + FOOTER


def set_status(sha, state, text, url=None):
    cmd = ['gh', 'api', f'repos/{REPO}/statuses/{sha}', '-f', f'state={state}', '-f', f'context={CONTEXT}',
           '-f', f'description={text[:139]}'] + (['-f', f'target_url={url}'] if url else [])
    subprocess.run(cmd, check=True, capture_output=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--pr', type=int, help='pull request number')
    ap.add_argument('--ref', help='its branch (when the number is not known)')
    ap.add_argument('--sha', help='commit to put the status on (default: the pull request head)')
    ap.add_argument('--effort', default='auto', choices=['auto', 'low', 'medium', 'high', 'xhigh', 'max'])
    ap.add_argument('--out', help='write the answer and usage as JSON here')
    ap.add_argument('--post', action='store_true', help='comment on the pull request and set the status')
    ap.add_argument('--dry-run', action='store_true', help='gather and size only; no API call, no spend')
    a = ap.parse_args(argv)
    if not a.pr and a.ref:
        found = json.loads(gh(f'repos/{REPO}/pulls?state=open&head={REPO.split("/")[0]}:{a.ref}'))
        a.pr = found[0]['number'] if found else None
    if not a.pr:
        sys.exit('no pull request: pass --pr, or --ref of an open one')
    meta, text, notes = gather(a.pr)
    sha = a.sha or meta['head']['sha']
    run_url = (f'{os.environ["GITHUB_SERVER_URL"]}/{REPO}/actions/runs/{os.environ["GITHUB_RUN_ID"]}'
               if os.environ.get('GITHUB_RUN_ID') else None)
    print(f'PR #{a.pr} ({sha[:7]}): {len(text):,} characters to read (about {len(text) // 4:,} tokens); notes: {notes or "none"}')
    a.effort = pick_effort(a.effort, not reviewed_before(a.pr, sha))
    print(f'effort: {a.effort}')
    if a.dry_run:
        return 0
    t0 = time.time()
    ans, usage, problem = review(text, a.effort)
    secs = time.time() - t0
    if a.out:
        json.dump(dict(pr=a.pr, sha=sha, model=MODEL, effort=a.effort, seconds=round(secs), usage=usage,
                       dollars=round(cost(usage), 2) if usage else None, problem=problem, answer=ans),
                  open(a.out, 'w'), indent=1)
    if problem:
        print(f'NOT MEASURED: {problem}')
        if a.post:
            set_status(sha, 'error', f'not measured: {problem}', run_url)
        return 1
    body = render(ans, usage, secs, notes, sha, run_url)
    print(body)
    blocking = [f for f in ans['findings'] if f['severity'] == 'blocking']
    if a.post:
        tmp = 'fable_review_comment.md'
        open(tmp, 'w').write(body)
        subprocess.run(['gh', 'api', f'repos/{REPO}/issues/{a.pr}/comments', '-F', f'body=@{tmp}'],
                       check=True, capture_output=True)
        if blocking or ans['verdict'] == 'blocking_concerns':
            set_status(sha, 'failure', f'{max(len(blocking), 1)} blocking concern(s): fix, or a person adds review-answered',
                       run_url)
        else:
            set_status(sha, 'success', f'read; no blocking concerns ({len(ans["findings"])} note(s))', run_url)
    return 0


if __name__ == '__main__':
    sys.exit(main())
