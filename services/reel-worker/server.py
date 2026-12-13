"""
Renom's video worker: a small job server around pipeline.process.

  GET    /health                      -> {"ok": true, ...}
  POST   /jobs                        {"video_url": "...", "options": {captions_style, trim_pauses, effects[], keywords[], sfx}}
                                      -> 202 {"id": "...", "status": "queued"}
  GET    /jobs/<id>                   -> {"id", "status": queued|processing|done|failed, "stage", "error", "metrics"}
  GET    /jobs/<id>/output            -> the finished _effects.mp4 (once done)
  DELETE /jobs/<id>                   -> removes the job and its files

Every call but /health needs "Authorization: Bearer $WORKER_KEY". Jobs run one
at a time by default (WORKER_CONCURRENCY), so memory stays bounded; the queue
lives in memory and on disk under $DATA_DIR (jobs survive a restart as failed,
so the caller can resubmit).
"""
from __future__ import annotations

import hmac
import json
import os
import queue
import re
import shutil
import socket
import threading
import time
import traceback
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pipeline

KEY = os.environ.get("WORKER_KEY", "").strip()
DATA = os.environ.get("DATA_DIR", "/tmp/reel-worker")
CONCURRENCY = max(1, int(os.environ.get("WORKER_CONCURRENCY", "1")))
MAX_BYTES = int(os.environ.get("MAX_INPUT_MB", "2048")) * 1024 * 1024
KEEP_HOURS = float(os.environ.get("KEEP_HOURS", "24"))
ID_RE = re.compile(r"^[a-f0-9]{24}$")

jobs: dict[str, dict] = {}
lock = threading.Lock()
work_q: "queue.Queue[str]" = queue.Queue()


def job_dir(jid: str) -> str:
    return os.path.join(DATA, jid)


def save(job: dict) -> None:
    os.makedirs(job_dir(job["id"]), exist_ok=True)
    tmp = os.path.join(job_dir(job["id"]), "job.json.tmp")
    with open(tmp, "w") as f:
        json.dump({k: v for k, v in job.items() if k != "log"} | {"log": job.get("log", [])[-60:]}, f)
    os.replace(tmp, os.path.join(job_dir(job["id"]), "job.json"))


def update(jid: str, **kw) -> None:
    with lock:
        jobs[jid].update(kw, updated_at=time.time())
        save(jobs[jid])


def public(job: dict) -> dict:
    out = {k: job.get(k) for k in ("id", "status", "stage", "error", "created_at", "updated_at", "metrics", "options")}
    if job.get("status") == "processing" and job.get("started_at"):
        out["running_sec"] = round(time.time() - job["started_at"])
    if job.get("status") == "done":
        out["output_url"] = f"/jobs/{job['id']}/output"
    return out


def download(url: str, dst: str) -> None:
    if not re.match(r"^https?://", url):
        raise pipeline.JobError("video_url must be an http(s) URL")
    req = urllib.request.Request(url, headers={"User-Agent": "renom-reel-worker"})
    n = 0
    with urllib.request.urlopen(req, timeout=120) as r, open(dst, "wb") as f:
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            n += len(chunk)
            if n > MAX_BYTES:
                raise pipeline.JobError("The video is too large.")
            f.write(chunk)
    if n == 0:
        raise pipeline.JobError("The video was empty.")


def mem_mb() -> int:
    """The container's memory in use now (cgroup), for the step log."""
    for p in ("/sys/fs/cgroup/memory.current", "/sys/fs/cgroup/memory/memory.usage_in_bytes"):
        try:
            return int(open(p).read()) // (1024 * 1024)
        except (OSError, ValueError):
            continue
    return 0


def finish(jid: str, **kw) -> None:
    """Records the outcome unless the watchdog already failed the job."""
    with lock:
        if jobs[jid].get("status") == "failed":
            return
    update(jid, **kw)


def run_job(jid: str) -> None:
    job = jobs[jid]
    work = job_dir(jid)
    logs: list[str] = job.setdefault("log", [])
    t_job = time.time()
    clock = {"stage": "downloading", "at": t_job}

    def log(line) -> None:
        line = str(line)[:400]
        logs.append(line)
        # Step lines go to the service log too, so a stuck job shows where it stopped.
        if line.startswith(("step ", "Motion graphics", "No ", "Skipping")):
            print(f"[job {jid[:8]}] {line}", flush=True)

    def stage(name: str) -> None:
        now = time.time()
        if name != clock["stage"]:
            print(f"[job {jid[:8]}] {clock['stage']} done in {now - clock['at']:.0f}s; now {name} (memory {mem_mb()} MB)", flush=True)
            clock.update(stage=name, at=now)
        update(jid, stage=name)

    with lock:
        job["thread"] = threading.get_ident()
    try:
        update(jid, status="processing", stage="downloading", started_at=time.time())
        print(f"[job {jid[:8]}] started (memory {mem_mb()} MB, time limit {pipeline.JOB_LIMIT_SEC / 60:.0f} min)", flush=True)
        src = os.path.join(work, "take.mp4")
        t = time.time()
        download(job["video_url"], src)
        dl = round(time.time() - t, 2)
        opts = pipeline.Options.parse(job.get("options"))
        res = pipeline.process(src, work, opts, log, stage)
        if os.environ.get("MOTION_PACK_ENABLED", "").strip().lower() in ("1", "true", "yes", "on"):
            import motion_pack  # optional extra graphics; off by default, never fails the job
            res = motion_pack.maybe_apply(res, job.get("options"), work, log)
        res["metrics"]["steps"]["download"] = dl
        finish(jid, status="done", stage="done", output=res["output"], metrics=res["metrics"])
        print(f"[job {jid[:8]}] done in {time.time() - t_job:.0f}s (engine {res['metrics'].get('engine', 'effects')}, peak {res['metrics'].get('peak_mb')} MB)", flush=True)
        try:
            os.remove(src)
        except OSError:
            pass
    except pipeline.JobError as e:
        print(f"[job {jid[:8]}] failed in {clock['stage']} after {time.time() - t_job:.0f}s: {e}", flush=True)
        finish(jid, status="failed", stage="failed", error=str(e))
    except Exception as e:  # keep the worker alive
        log(traceback.format_exc()[-2000:])
        print(f"[job {jid[:8]}] crashed in {clock['stage']} after {time.time() - t_job:.0f}s: {e.__class__.__name__}: {str(e)[:300]}", flush=True)
        finish(jid, status="failed", stage="failed", error=f"Processing failed: {e.__class__.__name__}")


def watchdog() -> None:
    """A backstop for a job stuck outside any step's own limit (e.g. a call that never returns):
    past its deadline plus a grace period it's failed, so the app shows an error, and its step is killed."""
    grace = 180
    while True:
        time.sleep(30)
        now = time.time()
        for jid, job in list(jobs.items()):
            started = job.get("started_at")
            if job.get("status") != "processing" or not started or now - started < pipeline.JOB_LIMIT_SEC + grace:
                continue
            print(f"[job {jid[:8]}] watchdog: still {job.get('stage')} after {(now - started) / 60:.0f} min; stopping it", flush=True)
            if job.get("thread"):
                pipeline.stop_thread(job["thread"])
            update(jid, status="failed", stage="failed", error=f"The video took too long to finish (over {pipeline.JOB_LIMIT_SEC / 60:.0f} minutes) and was stopped.")


def worker() -> None:
    while True:
        jid = work_q.get()
        try:
            if jid in jobs and jobs[jid]["status"] == "queued":
                run_job(jid)
        finally:
            work_q.task_done()


def janitor() -> None:
    while True:
        time.sleep(600)
        cutoff = time.time() - KEEP_HOURS * 3600
        for jid, job in list(jobs.items()):
            if job.get("status") in ("done", "failed") and job.get("updated_at", 0) < cutoff:
                with lock:
                    jobs.pop(jid, None)
                shutil.rmtree(job_dir(jid), ignore_errors=True)


def restore() -> None:
    os.makedirs(DATA, exist_ok=True)
    for jid in os.listdir(DATA):
        p = os.path.join(DATA, jid, "job.json")
        if not ID_RE.match(jid) or not os.path.exists(p):
            continue
        try:
            job = json.load(open(p))
        except Exception:
            continue
        if job.get("status") in ("queued", "processing"):
            job.update(status="failed", stage="failed", error="The worker restarted. Please try again.")
        jobs[jid] = job
        save(job)


class Handler(BaseHTTPRequestHandler):
    server_version = "reel-worker"

    def log_message(self, fmt, *args):  # quieter logs, no URLs with tokens
        print(f"{self.command} {self.path.split('?')[0]} {args[1] if len(args) > 1 else ''}", flush=True)

    def send(self, code: int, body: dict) -> None:
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass  # the caller gave up waiting; it asks again

    def authed(self) -> bool:
        got = self.headers.get("Authorization", "").removeprefix("Bearer ").strip()
        if KEY and hmac.compare_digest(got, KEY):
            return True
        self.send(401 if KEY else 503, {"error": "unauthorized" if KEY else "WORKER_KEY is not set on the worker"})
        return False

    def job(self, jid: str) -> dict | None:
        job = jobs.get(jid) if ID_RE.match(jid) else None
        if not job:
            self.send(404, {"error": "not found"})
        return job

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/health":
            return self.send(200, {"ok": True, "queued": work_q.qsize(), "jobs": len(jobs), "concurrency": CONCURRENCY})
        if not self.authed():
            return
        m = re.match(r"^/jobs/([^/]+)(/output)?$", path)
        if not m:
            return self.send(404, {"error": "not found"})
        job = self.job(m.group(1))
        if not job:
            return
        if not m.group(2):
            return self.send(200, public(job))
        if job.get("status") != "done" or not os.path.exists(job.get("output", "")):
            return self.send(409, {"error": "not ready"})
        size = os.path.getsize(job["output"])
        self.send_response(200)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Content-Length", str(size))
        self.end_headers()
        with open(job["output"], "rb") as f:
            shutil.copyfileobj(f, self.wfile, 1 << 20)

    def do_POST(self):
        if not self.authed():
            return
        if self.path.split("?")[0] != "/jobs":
            return self.send(404, {"error": "not found"})
        try:
            n = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(min(n, 1 << 20)) or b"{}")
            url = str(body.get("video_url", ""))
            if not re.match(r"^https?://", url):
                raise pipeline.JobError("video_url must be an http(s) URL")
            pipeline.Options.parse(body.get("options"))  # reject bad options now, not later
        except pipeline.JobError as e:
            return self.send(400, {"error": str(e)})
        except Exception:
            return self.send(400, {"error": "invalid JSON"})
        jid = uuid.uuid4().hex[:24]
        job = {"id": jid, "status": "queued", "stage": "queued", "video_url": url, "options": body.get("options") or {}, "created_at": time.time(), "updated_at": time.time(), "log": []}
        with lock:
            jobs[jid] = job
            save(job)
        work_q.put(jid)
        self.send(202, public(job))

    def do_DELETE(self):
        if not self.authed():
            return
        m = re.match(r"^/jobs/([^/]+)$", self.path.split("?")[0])
        job = self.job(m.group(1)) if m else None
        if not job:
            return
        if job.get("status") == "processing":
            return self.send(409, {"error": "still processing"})
        with lock:
            jobs.pop(job["id"], None)
        shutil.rmtree(job_dir(job["id"]), ignore_errors=True)
        self.send(200, {"ok": True})


def main() -> None:
    restore()
    for _ in range(CONCURRENCY):
        threading.Thread(target=worker, daemon=True).start()
    threading.Thread(target=janitor, daemon=True).start()
    threading.Thread(target=watchdog, daemon=True).start()
    port = int(os.environ.get("PORT", "8080"))
    print(f"reel-worker on :{port} ({'key set' if KEY else 'WORKER_KEY missing: all job calls refused'})", flush=True)
    # IPv6 and IPv4 both (Railway's private network is IPv6).
    class DualStack(ThreadingHTTPServer):
        address_family = socket.AF_INET6

        def server_bind(self):
            self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
            super().server_bind()

    try:
        httpd = DualStack(("::", port), Handler)
    except OSError:  # no IPv6 on this host
        httpd = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    httpd.serve_forever()


if __name__ == "__main__":
    main()
