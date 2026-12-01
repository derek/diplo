"""Run DIPLO on Modal (https://modal.com): one star per cloud machine, several at once.

This file is not part of the installed package and changes no result: every machine installs the same
released DIPLO from PyPI and runs the ordinary `diplo` command. Guide: docs/CLOUD.md.

From your own computer (Modal's command-line tool):

    modal run cloud/modal_app.py --tics TIC259377017
    modal run cloud/modal_app.py --tics-file stars.txt

As a web address other machines can call (after `modal deploy cloud/modal_app.py`), protected by a Modal
proxy auth token (headers Modal-Key / Modal-Secret):

    POST /jobs                 {"stars": [{"tic": "TIC259377017", "period": null}, ...],
                                "config": "full@1" or a file name in "files", "files": {"name.yaml": "text"}}
                               -> {"job": "<id>"}
    GET  /jobs/<id>            -> how many stars are done, and each one's exit code, time and machine
    GET  /jobs/<id>/<TIC>      -> that star's output folder as a .tar.gz

Downloads are kept between runs in a Modal Volume ("diplo-cache"), so a star is fetched from MAST once.
Finished folders are kept in a second Volume ("diplo-results").
"""
import io
import json
import os
import platform
import re
import subprocess
import tarfile
import time
import uuid

import modal

DIPLO_VERSION = "0.2.0"          # the exact release every machine installs (= Transit Trials' pin on 1 Dec 2026)
MAX_WORKERS = 8                  # machines at once: the MAST and Gaia archives are the real limit
MAX_STARS_PER_JOB = 200          # keeps one request from spending the month's free credit
CACHE, RESULTS = "/cache", "/results"
TIC_RE = re.compile(r"^(?:TIC[ -]?)?(\d{1,10})$", re.I)

image = (
    modal.Image.debian_slim(python_version="3.13")
    .apt_install("build-essential")                         # batman builds a small C extension
    .uv_pip_install(f"diplo[leo]=={DIPLO_VERSION}")
    .run_commands("diplo-setup")                           # the same one-time TRICERATOPS fix as on a laptop
    .env({"LCCACHE_ROOT": f"{CACHE}/shared", "LCCACHE_BULK": f"{CACHE}/lccache",
          "NUMBA_NUM_THREADS": "1"})                        # one star per machine; see PROCESS_GUIDE
)
web_image = modal.Image.debian_slim(python_version="3.13").uv_pip_install("fastapi[standard]")
cache = modal.Volume.from_name("diplo-cache", create_if_missing=True)
results = modal.Volume.from_name("diplo-results", create_if_missing=True)
app = modal.App("diplo")


def _tic(text: str) -> str:
    m = TIC_RE.match(str(text).strip())
    if not m:
        raise ValueError(f"not a TIC number: {text!r}")
    return f"TIC{int(m.group(1))}"


@app.function(image=image, cpu=2.0, memory=4096, timeout=3 * 3600, volumes={CACHE: cache},
              max_containers=MAX_WORKERS, retries=1)
def vet(tic: str, period: float | None = None, config: str | None = None,
        files: dict[str, str] | None = None) -> dict:
    """Run `diplo` on one star and return its output folder as a tar file, plus timing."""
    cache.reload()
    work = f"/tmp/{tic}"
    os.makedirs(work, exist_ok=True)
    for name, text in (files or {}).items():                # config and rule files, written side by side
        with open(os.path.join(work, os.path.basename(name)), "w") as fh:
            fh.write(text)
    out = os.path.join(work, "out")
    cmd = ["diplo", tic, "--out", out, "--quiet"]
    if config:
        cmd += ["--config", os.path.join(work, config) if config in (files or {}) else config]
    if period is not None:
        cmd += ["--period", str(period)]
    t0 = time.time()
    proc = subprocess.run(cmd, capture_output=True, text=True, cwd=work)
    seconds = round(time.time() - t0, 1)
    cache.commit()                                           # keep this star's downloads for next time
    buf = io.BytesIO()
    if os.path.isdir(out):
        with tarfile.open(fileobj=buf, mode="w:gz") as tar:
            tar.add(out, arcname=tic)
    return {"tic": tic, "exit_code": proc.returncode, "seconds": seconds, "diplo": DIPLO_VERSION,
            "machine": f"{platform.machine()} {platform.processor() or ''}".strip(),
            "cpus": os.cpu_count(), "log_tail": (proc.stdout + proc.stderr)[-4000:],
            "folder_tar": buf.getvalue()}


@app.function(image=web_image, timeout=24 * 3600, volumes={RESULTS: results})
def run_job(job: str, stars: list[dict], config: str | None, files: dict[str, str]) -> None:
    """Run a whole job and file each star's result in the results Volume as soon as it finishes."""
    folder = os.path.join(RESULTS, job)
    args = [(s["tic"], s.get("period"), config, files) for s in stars]
    for tic, r in zip([a[0] for a in args], vet.starmap(args, return_exceptions=True, order_outputs=True)):
        if isinstance(r, Exception):                         # a lost machine is reported, never counted
            r = {"tic": tic, "exit_code": None, "error": f"failed to run: {r}"}
        tar = r.pop("folder_tar", b"")
        if tar:
            with open(os.path.join(folder, f"{tic}.tar.gz"), "wb") as fh:
                fh.write(tar)
        with open(os.path.join(folder, f"{tic}.json"), "w") as fh:
            json.dump(r, fh)
        results.commit()


def _web():
    """The FastAPI app behind the web address (kept separate so it can be tested without Modal)."""
    from fastapi import FastAPI, HTTPException
    from fastapi.responses import FileResponse
    from pydantic import BaseModel

    class Star(BaseModel):
        tic: str
        period: float | None = None

    class Job(BaseModel):
        stars: list[Star]
        config: str | None = None
        files: dict[str, str] = {}

    web = FastAPI(title="DIPLO runner")

    @web.post("/jobs")
    def submit(body: Job):
        if not body.stars or len(body.stars) > MAX_STARS_PER_JOB:
            raise HTTPException(400, f"give 1 to {MAX_STARS_PER_JOB} stars")
        try:
            stars = [{"tic": _tic(s.tic), "period": s.period} for s in body.stars]
        except ValueError as e:
            raise HTTPException(400, str(e))
        job = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:8]
        os.makedirs(os.path.join(RESULTS, job))
        meta = {"job": job, "stars": stars, "config": body.config, "files": sorted(body.files),
                "diplo": DIPLO_VERSION, "submitted_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        with open(os.path.join(RESULTS, job, "job.json"), "w") as fh:
            json.dump(meta, fh)
        results.commit()
        run_job.spawn(job, stars, body.config, body.files)
        return {"job": job, "stars": len(stars), "diplo": DIPLO_VERSION}

    @web.get("/jobs/{job}")
    def status(job: str):
        results.reload()
        folder = os.path.join(RESULTS, os.path.basename(job))
        if not os.path.isfile(os.path.join(folder, "job.json")):
            raise HTTPException(404, "no such job")
        meta = json.load(open(os.path.join(folder, "job.json")))
        done = []
        for s in meta["stars"]:
            p = os.path.join(folder, f"{s['tic']}.json")
            if os.path.isfile(p):
                r = json.load(open(p))
                r.pop("log_tail", None)
                done.append(r)
        return {**meta, "done": len(done), "total": len(meta["stars"]), "results": done}

    @web.get("/jobs/{job}/{tic}")
    def folder(job: str, tic: str):
        results.reload()
        p = os.path.join(RESULTS, os.path.basename(job), f"{_tic(tic)}.tar.gz")
        if not os.path.isfile(p):
            raise HTTPException(404, "not finished, or no output for this star")
        return FileResponse(p, media_type="application/gzip", filename=os.path.basename(p))

    return web


@app.function(image=web_image, volumes={RESULTS: results})
@modal.asgi_app(requires_proxy_auth=True)
def api():
    return _web()


@app.local_entrypoint()
def main(tics: str = "", tics_file: str = "", period: float = 0.0, out: str = "diplo-cloud"):
    names = [t for t in tics.replace(",", " ").split() if t]
    if tics_file:
        names += [ln.split("#")[0].strip() for ln in open(tics_file) if ln.split("#")[0].strip()]
    if not names:
        raise SystemExit("give --tics TIC... or --tics-file stars.txt")
    names = [_tic(n) for n in names]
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
