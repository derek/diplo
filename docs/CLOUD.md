# Running DIPLO in the cloud (Modal)

**Status: first version, not yet tested on a real Modal account.** It runs the ordinary released DIPLO on
Modal's machines, one star per machine, several at once. It changes no result: each machine installs the
exact version named at the top of `cloud/modal_app.py` from PyPI and runs `diplo` as you would on a laptop.

## Once, on your own computer

```
uv pip install --default-index https://pypi.org/simple "cbor2<6" modal   # cbor2<6: see TROUBLESHOOTING
modal setup                 # opens a browser to link this computer to your Modal account
```

## Run

```
modal run cloud/modal_app.py --tics TIC259377017                 # one star
modal run cloud/modal_app.py --tics "TIC1 TIC2 TIC3"             # a few
modal run cloud/modal_app.py --tics-file stars.txt               # one TIC per line; # starts a comment
modal run cloud/modal_app.py --tics TIC402710280 --period 36.34  # a known signal
```

Results land in `./diplo-cloud/<TIC>/` (the same folder `diplo` writes locally), plus `<TIC>.cloud.txt` with
the exit code, how long the star took, the machine type and the end of the log.

## What it costs and how fast it is

- Each star gets 2 vCPU and 4 GiB of memory. At Modal's list price (29 Nov 2026) that is about $0.05 to
  $0.10 an hour per machine; a star whose signal survives to TRICERATOPS takes roughly 30 to 60 minutes.
- At most 8 machines run at once (`MAX_WORKERS`), because the MAST and Gaia archives, not the computers, set
  the pace. Raise it slowly and watch for archive errors.
- Downloads are kept in a Modal Volume named `diplo-cache`, so a second run on the same star does not fetch it
  again. Volume storage is free up to Modal's monthly allowance.
- Set a spending limit in your Modal workspace settings before large runs.

## Rules it keeps

- An archive outage or a machine that is lost is reported as *failed to run* or *not measured*, never a pass.
- Nothing leaves your Modal account except the results that come back to your computer.
- Reports are neutral (measurements and cutoffs, no tier), as with the `diplo` command by default. Passing a
  `--rules` file through to the cloud is not built yet.
