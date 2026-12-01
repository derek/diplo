# Report cache: a spec (proposed 1 Dec 2026, nothing built)

**The idea:** like Lighthouse CI's upload server, DIPLO can look up whether a star has already been analysed
with exactly the same inputs, and download that report instead of running again. Finished reports can be
uploaded so the next person (or the next run) gets them. Off by default.

Nothing here changes how a signal is found, measured or judged. No public service exists yet, and none is
switched on without Derek's go-ahead. Budget: Cloudflare free tier; Modal's monthly credit plus at most $15 a month (Derek, 1 Dec 2026).

## Pieces

| Piece | Where | Job |
| --- | --- | --- |
| Cache server | A Cloudflare Worker on `diplodic.us`, in front of an R2 bucket | `HEAD`/`GET /reports/<key>` to look up and fetch; `PUT /reports/<key>` to upload, signed |
| Runner | Transit Trials' Modal runner (`cloud/modal/` in derek/transit-trials), which installs the pinned DIPLO from PyPI; not part of DIPLO | Runs the stars the cache does not have, then uploads them |
| Client | `diplo TIC... --report-to https://diplodic.us` (opt-in flag) | Checks the cache first; runs locally on a miss; uploads only if asked |

## The key: a cached report is reused only when every input is the same

`<catalogue id>/<diplo version>/<config fingerprint>/<data fingerprint>/<rule file fingerprint or "neutral">`

- **Catalogue id:** `TIC259377017`; with `--period`, the period is part of the key.
- **DIPLO version:** the exact released version (`0.2.0`). A development build never reads or writes the cache.
- **Config fingerprint:** the sha256 `provenance.json` already records for the config, which names every frozen
  cutoff file.
- **Data fingerprint:** a sha256 over the TESS sectors and light-curve files used. New sectors mean a new key,
  so a report is never reused after the star gets new data.
- **Rule file:** the tier comes from a rule file; a neutral report has none.

## Rules the cache keeps

- **Not measured stays not measured.** A report with an outage is stored as it is, marked partial, and is never
  served as a cache hit; the next request runs the star again.
- **TRICERATOPS:** the cached report keeps every repeated run and their spread, not a single draw.
- **Trust:** only reports signed by the project's runner key count as hits. Reports uploaded by anyone else go to
  a separate unverified area, are labelled that way, and are never served as hits.
- **Nothing is overwritten.** A new upload under an existing key is refused; a fix is a new DIPLO version and
  so a new key.
- **Privacy:** uploads are opt-in. A report holds the star, its measurements and provenance, never who ran it.
- **Wording:** cached reports say what DIPLO's reports say: candidates, never planets.

## Opening it to the public: a front door (proposed 1 Dec 2026, nothing built)

Like PageSpeed Insights in front of Lighthouse: the public only ever talks to the Worker on `diplodic.us`, and
the Worker decides what reaches the paid machines. The Modal runner stays private behind its key, and only the
Worker holds that key (as a Cloudflare secret).

- **Reading is open.** Anyone can look up a star and get a cached, signed report. Reads cost almost nothing
  (Cloudflare free tier).
- **Running is rationed.** On a miss, "request a star" puts the star in a queue; it does not start a run. The
  Worker checks the request is from a person (Cloudflare Turnstile) and enforces a daily cap (for example
  20 new stars a day), so a stranger or a bot cannot spend the month's budget. Once the cap is reached, the request
  waits for the next day.
- **The budget is a hard stop.** Modal's usage and spend limits ($15 a month beyond the free credit, Derek,
  1 Dec 2026) stop all compute past that; the queue then waits for the next month instead of failing.
- **Wording on every public report:** "candidate, not a planet", and a note that DIPLO's results are not yet
  professionally reviewed.
- **When:** only after Derek's go-ahead; whether it waits for 1.0 is his call.

## Steps

1. A Modal runner, kept outside DIPLO (Derek, 1 Dec 2026: DIPLO runs on Modal; Modal is not part of DIPLO). Done: `cloud/modal/` in derek/transit-trials.
2. A data fingerprint in `provenance.json` (no science change; checked with the Transit Trials upgrade check).
3. The Worker + R2 bucket, private first (a token only the project holds), on the free tier.
4. `--report-to` in the client: look up, then upload.
5. Public read access and the rationed "request a star" queue (the front door above), after Derek decides.
