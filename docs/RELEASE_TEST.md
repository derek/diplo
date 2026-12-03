# Testing a DIPLO release on your own Mac

DIPLO 1.0 is tried on a real Mac before it is released, outside the automatic checks (0.x versions until 0.5.0
were too; since 2 Dec 2026 they rely on the CI installs on Linux, Intel Mac and Apple-silicon Mac and release
themselves: [RELEASING.md](RELEASING.md)). Anyone can also run it on any version. This page is that test, one step at a time. It takes about 20 minutes plus waiting, needs
no Python knowledge, and doesn't touch anything else on your computer: everything goes in one folder that you
delete at the end.

You can do a **dry run** on a release candidate first (for example `0.1.0rc6`), to make sure your setup works
before the real test. The steps are the same; only the version number changes.

Copy each grey box into the **Terminal** app (Applications > Utilities > Terminal) and press Return.

## 1. Choose the version

Use the exact version you are testing. For a dry run on a release candidate:

```
V=0.1.0rc6
```

For the real test, use the version named on the release pull request, for example `V=0.1.0`. Keep the same
Terminal window open for all the steps, because the later steps use this `V`.

## 2. Get uv (once per computer)

uv is a small installer that fetches a ready-made Python 3.13. DIPLO needs Python 3.13 or newer.

```
uv --version || curl -LsSf https://astral.sh/uv/install.sh | sh
```

If it was just installed, close Terminal, open a new window, and set `V` again (step 1). If `uv` is still
"command not found", run `export PATH="$HOME/.local/bin:$PATH"`.

## 3. A fresh folder with DIPLO in it

```
rm -rf ~/diplo-test && mkdir ~/diplo-test && cd ~/diplo-test
uv venv --python 3.13 .venv && source .venv/bin/activate
uv pip install --default-index https://pypi.org/simple "diplo[leo]==$V"
diplo-setup
```

The install downloads about 1 GB, so allow a few minutes. `--default-index` makes it use the public package
index even though your computer is set up for a work one.

**Check:** `uv pip show diplo | head -2` prints `Version: ` followed by your `V` (for example `0.1.0rc6`).

## 4. Is the computer ready?

```
diplo check
```

**Expected:** every line green, in about 30 seconds. A red line means stop here and send the output (step 8).

## 5. First star: a known planet system (TOI-270)

From 0.2.0 on, DIPLO gives no tier unless its config names a rule file. Get the Transit Trials project's configs
and rules once, so there is one word to compare:

```
curl -LO https://raw.githubusercontent.com/derek/diplo/main/tests/data/tt-quick.yaml -LO https://raw.githubusercontent.com/derek/diplo/main/tests/data/tt-full.yaml -LO https://raw.githubusercontent.com/derek/diplo/main/tests/data/gauntlet.yaml
diplo TIC259377017 --config tt-quick.yaml
```

This takes a few minutes; the first time is slower because it downloads the data.

**Expected:** the last line says `Vetted`, at a period of about **5.66 days** and a size of about 2.5 Earth
radii. Open `diplo-TIC259377017/REPORT.md` (`open diplo-TIC259377017/REPORT.md`) and check that the first
line says the same.

## 6. Second star: no known planet (TIC 229738635)

```
diplo TIC229738635 --config tt-quick.yaml
```

This one takes longer (about 40 sectors of data).

**Expected:** `Ruled out`, with the best signal a faint wobble at about 155 days. That is the normal answer
for a quiet star, not a fault. [GUIDE.md](GUIDE.md) explains both answers.

## 7. The full run, with TRICERATOPS (real test only; optional for a dry run)

```
diplo TIC259377017 --out full-run --config tt-full.yaml
```

Up to an hour. Leave the Mac awake (plugged in, lid open).

**Expected:** `Vetted` again, and the report also gives TRICERATOPS's false-positive score as a mean and
range over 20 runs. That score assumes the dip is real and the star is a typical one.

## 8. Tell the thread

Paste this into the DIPLO thread, filling in what you saw:

> Mac test of DIPLO `<V>`: check all green yes/no; TOI-270 `<tier, period>`; TIC 229738635 `<tier>`; full
> run `<tier, score>` (or skipped).

If anything differed or failed, also attach the output of `diplo check` and the folder of the star that
went wrong (zip it in Finder).

For the **real test**: if everything matched, merge the release pull request on GitHub (the green "Merge
pull request" button). That publishes the version to PyPI. Only official versions wait for you; release
candidates release themselves.

## 9. Clean up

```
deactivate; cd ~ && rm -rf ~/diplo-test
```

The downloaded light curves stay in `~/.cache/lccache` and `~/.cache/diplo`, so a later test runs faster.
Delete those two folders too if you want the space back.

If something goes wrong during install, [TROUBLESHOOTING.md](TROUBLESHOOTING.md) lists the problems seen so far.
