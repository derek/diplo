"""Run DIPLO on Modal (https://modal.com): one star per cloud machine, many at once.

This file is not part of the installed package and changes no result: every machine installs the same
released DIPLO from PyPI and runs the ordinary `diplo` command. Guide: docs/CLOUD.md.

    pip install modal && modal setup          # once, on your own computer
    modal run cloud/modal_app.py --tics TIC259377017
    modal run cloud/modal_app.py --tics-file stars.txt --workers 8

Each star's folder comes back to ./diplo-cloud/<TIC>/, with the time it took and the machine it ran on.
Downloads are kept between runs in a Modal Volume ("diplo-cache"), so a star is fetched from MAST once.
"""
import io
import os
import platform
import subprocess
import tarfile
import time

import modal

DIPLO_VERSION = "0.2.0"          # the exact release every machine installs; change only on purpose
MAX_WORKERS = 8                  # machines at once: the MAST and Gaia archives are the real limit
CACHE = "/cache"

image = (
    modal.Image.debian_slim(python_version="3.13")
    .apt_install("build-essential")                         # batman builds a small C extension
    .uv_pip_install(f"diplo[leo]=={DIPLO_VERSION}")
    .run_commands("diplo-setup")                           # the same one-time TRICERATOPS fix as on a laptop
    .env({"LCCACHE_ROOT": f"{CACHE}/shared", "LCCACHE_BULK": f"{CACHE}/lccache",
          "NUMBA_NUM_THREADS": "1"})                        # one star per machine; see PROCESS_GUIDE
)
cache = modal.Volume.from_name("diplo-cache", create_if_missing=True)
app = modal.App("diplo", image=image)


@app.function(cpu=2.0, memory=4096, timeout=3 * 3600, volumes={CACHE: cache},
              max_containers=MAX_WORKERS, retries=1)
def vet(tic: str, period: float | None = None, extra: tuple[str, ...] = ()) -> dict:
    """Run `diplo` on one star and return its output folder as a tar file, plus timing."""
    cache.reload()
    out = f"/tmp/{tic}"
    cmd = ["diplo", tic, "--out", out, "--quiet", *extra]
    if period is not None:
        cmd += ["--period", str(period)]
    t0 = time.time()
    proc = subprocess.run(cmd, capture_output=True, text=True)
    seconds = round(time.time() - t0, 1)
    cache.commit()                                           # keep this star's downloads for next time
    buf = io.BytesIO()
    if os.path.isdir(out):
        with tarfile.open(fileobj=buf, mode="w:gz") as tar:
            tar.add(out, arcname=tic)
    return {"tic": tic, "exit_code": proc.returncode, "seconds": seconds,
            "machine": f"{platform.machine()} {platform.processor() or ''}".strip(),
            "cpus": os.cpu_count(), "log_tail": (proc.stdout + proc.stderr)[-4000:],
            "folder_tar": buf.getvalue()}


@app.local_entrypoint()
def main(tics: str = "", tics_file: str = "", period: float = 0.0, out: str = "diplo-cloud"):
    names = [t for t in tics.replace(",", " ").split() if t]
    if tics_file:
        names += [ln.split("#")[0].strip() for ln in open(tics_file) if ln.split("#")[0].strip()]
    if not names:
        raise SystemExit("give --tics TIC... or --tics-file stars.txt")
    os.makedirs(out, exist_ok=True)
    args = [(t, period or None) for t in names]
    t0 = time.time()
    for r in vet.starmap(args, return_exceptions=True):
        if isinstance(r, Exception):                         # a lost machine is reported, never counted
            print(f"FAILED to run: {r}")
            continue
        if r["folder_tar"]:
            with tarfile.open(fileobj=io.BytesIO(r["folder_tar"]), mode="r:gz") as tar:
                tar.extractall(out, filter="data")
        with open(os.path.join(out, f"{r['tic']}.cloud.txt"), "w") as f:
            f.write(f"exit_code {r['exit_code']}\nseconds {r['seconds']}\nmachine {r['machine']}\n"
                    f"cpus {r['cpus']}\ndiplo {DIPLO_VERSION}\n\n{r['log_tail']}")
        state = "done" if r["exit_code"] == 0 else f"exit code {r['exit_code']} (see {r['tic']}.cloud.txt)"
        print(f"{r['tic']}: {state}, {r['seconds']} s")
    print(f"{len(names)} star(s) in {round(time.time() - t0)} s; results in {out}/")
