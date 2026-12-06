# Troubleshooting

Start with `diplo check`. In about 30 seconds it checks Python, the compiled parts, the download folders and
every archive DIPLO uses, and says what each failure would mean for a run. A problem it finds is never a result
about a star: the affected tests come out *not measured*, which never counts as a pass.

When asking for help, paste the output of `diplo check` and the exact command you ran.

## Installing

### `ERROR: Package 'diplo' requires a different Python: 3.12.x not in '>=3.13'`
DIPLO needs Python 3.13 or newer. On older Pythons, TRICERATOPS 1.1 needs numpy 1, so pip would quietly install
TRICERATOPS 1.0.x instead, which fails with SSL errors (below). Install 3.13 and make a fresh environment:
```
pyenv install 3.13                        # or python.org / Homebrew
"$(pyenv root)/versions/$(pyenv latest 3.13)/bin/python" -m venv .venv13   # `pyenv versions` lists what is installed
source .venv13/bin/activate
pip install "diplo[leo]" && diplo-setup
```
With pyenv older than 2.4, upgrade it first (`brew upgrade pyenv`): old versions don't know Python 3.13.

### `pyenv install 3.13` fails ("symbol(s) not found for architecture arm64", `_libintl_textdomain`)
pyenv builds Python from source, which breaks when Homebrew's libraries were built for the other kind of Mac.
Skip the build: uv downloads a ready-made Python 3.13 in seconds.
```
curl -LsSf https://astral.sh/uv/install.sh | sh     # then open a new terminal; `uv --version` should work
uv venv --python 3.13 ~/.venv13
source ~/.venv13/bin/activate
uv pip install "diplo[leo]" && diplo-setup
```
If `uv` is "command not found" in the new terminal, run `export PATH="$HOME/.local/bin:$PATH"`. uv ignores
work package-index settings, so the override below is not needed with it.

### `401 Unauthorized` or "no matching distribution" from a company package server
Your pip is set to use a work package index (often through `PIP_INDEX_URL` or `PIP_EXTRA_INDEX_URL` in your
shell). Install from the public index for this one command:
```
env -u PIP_INDEX_URL -u PIP_EXTRA_INDEX_URL PIP_CONFIG_FILE=/dev/null \
  pip install --index-url https://pypi.org/simple "diplo[leo]"
```

### uv says "there is no version of diplo==..." for a version that was just released

uv keeps a copy of the package list it last saw, so a version published after that looks missing. Add
`--refresh` to make it look again: `uv pip install --refresh --default-index https://pypi.org/simple "diplo[leo]==$V"`.
A brand-new version can also take a few minutes to appear after its release, while its install checks run once more.

### `FileNotFoundError: [Errno 2] No such file or directory` for the output folder

The Terminal window is in a folder that was deleted (for example `~/diplo-test` removed from another window).
Run `cd ~` and set the folder up again; close Terminal windows whose folder is gone.

### llvmlite or numba fails to build on an Intel Mac
Newer numba versions publish no Intel-Mac builds, so pip tries to compile them and fails. DIPLO 0.1.0rc2 and
later hold numba below 0.62 on Intel Macs, which has ready-made builds. With an older DIPLO:
`pip install "numba==0.61.2" "llvmlite==0.44.0"`.

### `A module that was compiled using NumPy 1.x cannot be run in NumPy 2.x` (batman)
batman, the dip-shape model, was compiled against numpy 1 (this happened on Python 3.12, where its build
setup picks an old numpy). The search and quick tests work; the run stops at the first deep test. Rebuild it
against the numpy you have:
```
pip install --no-build-isolation --no-cache-dir --force-reinstall --no-deps batman-package
```
Python 3.13 avoids this.

### `diplo-setup` does not say "TRICERATOPS imports: yes"
TRICERATOPS asks for an old part (pytransit 2.2) that does not import under numpy 2; `diplo-setup` edits the
installed copy so it does. Run it again after any reinstall of TRICERATOPS. Without it the false-positive score
is *not measured*.

## Running

### `diplo check` shows a yellow line for VizieR or HEASARC

Those two catalogues feed only information-only tests. When one is slow or down, the check warns in yellow
and still ends with "Ready" (before 0.1.0rc7 it ended "Not ready" and failed). Nothing to fix on your side;
run the check again later if you want it all green.

### `diplo check` says "Not ready" because an archive timed out, but you only want to know your install works
An outside archive (Gaia Heidelberg, the NASA Exoplanet Archive) can be slow or down for a while; that is not
a problem with your computer. `diplo check --local` checks only your computer (Python, the compiled parts,
setup and the download folders) and shows the archives as not checked, never as reachable. DIPLO's own
release checks use it since 0.3 (1 Dec 2026, after two archive timeouts held up a release candidate); the
archives are still checked in a separate job that reports but does not block. Run plain `diplo check` again
later to see whether the archive is back.

### (For maintainers) A release check says "No saved archive data"
Release checks (the real star, the full star TOI-270 c and the fifteen known answers) run with the network off and replay the archive
data the latest nightly run on main saved as artifacts (`archive-data-real-star`, `archive-data-full-star`,
`archive-data-known-answer-N`, kept 14 days). That error means none of the last ten finished nightly runs saved
it, for example because the nightly failed for two weeks. Run the nightly workflow on main (or `tests` with
"real star", "full star" and "live data" ticked) to save fresh data. A check that fails offline but passes live
means some step asks the network for something the nightly did not save: add it to what the nightly saves rather
than letting the check go online.

### TRICERATOPS fails with `CERTIFICATE_VERIFY_FAILED` / SSL errors
That is TRICERATOPS 1.0.x, which asks the TRILEGAL server (stev.oapd.inaf.it) for background stars; that
server's certificate fails. TRICERATOPS 1.1 uses Gaia instead. `pip show triceratops` should say 1.1 or newer;
DIPLO 0.1.0rc2 and later require it (and Python 3.13).

### Pages of HTML ("Archive down for maintenance") during the TRICERATOPS step
That is ESA's Gaia archive answering with its maintenance page, which a library printed to the screen.
Up to 0.1.x it can appear when ESA's Gaia archive is under maintenance; from 0.2.0 it is hidden. It is only
noise on the screen: the run goes on, and if the archive really was needed the score says *not measured*.

### A test says "not measured: an archive the tool needs was down"
An archive did not answer (ESA's Gaia archive has maintenance windows; NASA's archives are sometimes busy).
DIPLO already falls back by itself: Gaia questions go to ESA's Gaia archive when the Heidelberg copy does not answer (since 3 Dec 2026), and light curves come from NASA's download service when the bulk files do not. Run `diplo check`,
then the same command again later: downloads are kept, so a second run is faster.

### Three Gaia tests "not measured", with HTTP 400 or 503 from Gaia (0.7.2 and earlier)

On 6 Dec 2026 the Heidelberg copy of Gaia began serving only Gaia DR4, and answers every DR3 question with HTTP 400
("Unknown table"). DIPLO then asked ESA's copy, whose quick-answer route was refusing work ("maximum number of
synchronous queued jobs reached", HTTP 503). Together that lost the "which star dims", image-offset and
TRICERATOPS tests. Newer versions send DR3 questions to ESA first, then to ESA's queued route (its own queue), and
remember not to ask Heidelberg for DR3 again. Upgrade (`pip install -U diplo`); if every copy is still down, the
tests stay "not measured" (never a pass): run the star again later.

### "Not found" for a known signal
DIPLO reads TESS-SPOC full-frame light curves only. A star with only 2-minute or QLP light curves comes out
"not measured: no data", and a long period with fewer than two or three dips in the sectors available comes
out "not found". Neither is evidence against the signal; the report lists the sectors it could and could not
read.

### "Not started: this computer is missing something the ... config needs" (0.2.0 and later)
Every run first checks, in about a second and without the internet, that this computer has what its config
needs: LEO-Vetter for the deep tests, `diplo-setup` having been run for TRICERATOPS, a download folder that can
be written. If not, it stops before downloading anything and lists what to fix. `diplo check --config <name>`
gives the full check, archives included.

### `--check` gives "unrecognized arguments" (0.2.0 and later)
It is a command now: `diplo check`, or `diplo check --config quick` to check for that config.

### `--quick` or `--rules` gives "unrecognized arguments" (0.2.0 and later)
Since 0.2.0 one option, `--config`, describes a run ([CONFIG.md](CONFIG.md)). Use `--config quick` instead of
`--quick`. Instead of `--rules my-rules.yaml`, write a small config that names the rule file:

```
format: 1
name: mine
version: 1
extends: quick@1
rules: my-rules.yaml
```

and run `diplo TIC... --config mine.yaml`.

### The report gives no tier (0.2.0 and later)
That is the default: DIPLO reports what it measured against each frozen cutoff and gives no verdict. A tier
comes only from a rule file named in the config (`rules:`).

### The tier is lower than a published or hand-checked result
The tier comes from the rule file the config names (`rules:`). The Transit Trials project's rules (gauntlet.yaml) are
cautious by design: any test it could not measure caps the tier at Weak candidate,
and a signal not clearly stronger than this star's upside-down light curve is at most an Unconfirmed signal.
A hand check can measure things DIPLO cannot yet (for example the dip-shape test on light curves with
2-minute data).

### It seems stuck
Some steps are slow: the pixel test downloads TESS image cut-outs for every sector (several minutes the first
time) and TRICERATOPS runs several times. The bar at the bottom shows the step running and how long it has
taken. `--config quick` skips TRICERATOPS.

### Where do downloads go? Can I move them?
`~/.cache/diplo` and `~/.cache/lccache`. Set `LCCACHE_ROOT` and `LCCACHE_BULK` to move them. Deleting them is
safe: DIPLO downloads again when needed.

### Downloads stall for minutes before a write on a network drive
Before each save, DIPLO checks the cache folder is under its size cap. On a slow network drive that count could
take minutes (209 seconds for 1,500 files). It now keeps a small counter file (`.lccache_usage`) in the folder and
only counts the folder again when it is near the cap or the count is a week old. Delete the file to force a recount.

### Can DIPLO read light curves from a shared copy instead of the archive?
Optional, off by default. Set `LCCACHE_REMOTE` to the web address of a folder that holds copies of the saved
light-curve files (`lc/<source>/<bucket>/tic<TIC>.npz`). DIPLO tries it before the archive. If it is missing,
down, or holds a file for the wrong star, DIPLO ignores it and asks the archive as usual, so it can only save time.
It works with any web server or storage service; nothing is specific to one company.

### A light-curve download fails because the archive refuses connections
DIPLO now tries three routes for the TESS-SPOC full-frame and QLP light curves: the archive, then MAST's download
API, then the public AWS Open Data copy (no account needed). They are the same files (57 of 57 tested were
byte-identical), so which route answered never changes a result. The 2-minute SPOC files have no AWS copy. If
every route fails the star is "not measured", never a pass.

### TRICERATOPS uses every core, or runs out of memory
Since 0.7.1 DIPLO runs TRICERATOPS's repeated runs side by side, one per core (about 30% faster on 4 cores; each
run is an independent random draw, so this changes no result). Each run needs about 0.5 GB. To use fewer cores, set
`DIPLO_TRICERATOPS_WORKERS` (for example `1` for one run at a time); `NUMBA_NUM_THREADS` is also respected. If you
score several stars at once, set it so the total stays within your cores.

### TRICERATOPS's star setup is saved; how do I refresh it?
Since 0.7.1 the tool's look-ups for a star (nearby stars from MAST, TESScut images, the Gaia field-star list) are
saved once in the cache under `triceratops/setup/` and replayed, which saves 1 to 5 minutes per star and lets it run
offline. A setup where a look-up failed is never saved. Delete the file to fetch it again, or set
`DIPLO_TRICERATOPS_SETUP_CACHE=0` to always fetch.

### Can TRICERATOPS use more than one machine?
Yes, on GitHub Actions (optional, off by default): set `DIPLO_TRICERATOPS_FANOUT=github`,
`DIPLO_TRICERATOPS_HELPERS` (how many helper machines, default 4) and `GH_TOKEN` (a token that may start workflows in
the repository named by `GITHUB_REPOSITORY`, which needs `triceratops-helpers.yml`). Helpers that fail, are slow (over
`DIPLO_TRICERATOPS_HELPER_WAIT_MIN`, default 30) or set the star up differently are ignored and their runs done
locally.

### A GitHub job running TRICERATOPS was lost ("The runner has received a shutdown signal")

GitHub sometimes takes a runner away in the middle of a long job, and everything on its disk goes with it. Set
`DIPLO_STORE=github` (and `GH_TOKEN`, with `contents: write` for the job): each finished TRICERATOPS run is then
saved on the repository's `diplo-store` branch as well, and a re-run of the job (on a new machine) continues from
the runs already finished. Each saved file is tied to the exact question (star, period, depth, light curve, cadence,
neighbours left out), so it is never reused for another one. Outside GitHub Actions, `DIPLO_TRICERATOPS_CHECKPOINT`
names a local folder instead. The `diplo-store` branch holds only working files and can be deleted at any time.

### TRICERATOPS helpers report "different setup"

The helper built a star setup that differs from the main machine's, so its answer was not used (it costs time, never
a result). With `DIPLO_STORE=github` set on both the starting job and the helpers, helpers read the main machine's
own setup instead (`setups: {"shared": N}` in the record) and this cannot happen.

## TRICERATOPS: "IndexError: list index out of range" (6 Dec 2026)

TRICERATOPS finds each sector's TESS image through MAST's general search service. When that search fails for one
sector (TOI-270, sector 30, every time on 6 Dec 2026), the tool silently drops that sector, and DIPLO then failed with
an IndexError. Since this fix the image is taken straight from MAST's TESScut service instead (the same images), and
the log says so ("cutout taken from MAST TESScut directly"). If no copy can be had, the score is *not measured*, with
the number of sectors that had images.
