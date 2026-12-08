"""
Renom's video worker: a small job server around pipeline.process.

  GET    /health                      -> {"ok": true, ...}
  POST   /jobs                        {"video_url": "...", "options": {edit, engine, captions_style, trim_pauses, effects[], keywords[], sfx}}
                                      -> 202 {"id": "...", "status": "queued"}
  GET    /jobs/<id>                   -> {"id", "status": queued|processing|done|failed, "stage", "error", "metrics"}
  GET    /jobs/<id>/output            -> the finished video (once done)
  GET    /jobs/<id>/edl               -> the motion-graphics edit decision list (once done)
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


def run_job(jid: str) -> None:
    job = jobs[jid]
    work = job_dir(jid)
    logs: list[str] = job.setdefault("log", [])
    log = lambda line: logs.append(str(line)[:400])
    try:
        update(jid, status="processing", stage="downloading", started_at=time.time())
        src = os.path.join(work, "take.mp4")
        t = time.time()
        download(job["video_url"], src)
        dl = round(time.time() - t, 2)
        opts = pipeline.Options.parse(job.get("options"))
        res = pipeline.process(src, work, opts, log, lambda s: update(jid, stage=s))
        res["metrics"]["steps"]["download"] = dl
        update(jid, status="done", stage="done", output=res["output"], edl=res.get("edl"), metrics=res["metrics"])
        try:
            os.remove(src)
        except OSError:
            pass
    except pipeline.JobError as e:
        update(jid, status="failed", stage="failed", error=str(e))
    except Exception as e:  # keep the worker alive
        log(traceback.format_exc()[-2000:])
        update(jid, status="failed", stage="failed", error=f"Processing failed: {e.__class__.__name__}")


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
        self.wfile.write(data)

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
        m = re.match(r"^/jobs/([^/]+)(/output|/edl)?$", path)
        if not m:
            return self.send(404, {"error": "not found"})
        job = self.job(m.group(1))
        if not job:
            return
        if not m.group(2):
            return self.send(200, public(job))
        if m.group(2) == "/edl":
            # The motion-graphics edit decision list (scene by scene), when that engine made the video.
            if job.get("status") != "done" or not job.get("edl") or not os.path.exists(job["edl"]):
                return self.send(404, {"error": "no edit decision list"})
            return self.send(200, json.load(open(job["edl"])))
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
