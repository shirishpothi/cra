"""Read only local T3 v2 run metadata. Never read prompts or messages."""
import datetime
import hashlib
import hmac
import threading
from urllib.parse import quote, urlsplit
import json
import sqlite3
import time
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HOME = Path(__file__).resolve().parent
DATA = Path.home() / ".t3/userdata"
KEY = None
HOST = "127.0.0.1:47381"

QUERY = """
SELECT t.thread_id, t.title, coalesce(p.title, 'T3'), r.status,
       r.requested_at, r.completed_at, r.provider,
       EXISTS (SELECT 1 FROM orchestration_v2_projection_runtime_requests q
               JOIN orchestration_v2_projection_nodes n ON n.node_id=q.node_id
               WHERE q.thread_id=t.thread_id AND n.run_id=r.run_id
                 AND q.status='pending' AND q.kind != 'dynamic_tool_call')
FROM orchestration_v2_projection_threads t
JOIN orchestration_v2_projection_runs r ON r.run_id=(
    SELECT run_id FROM orchestration_v2_projection_runs
    WHERE thread_id=t.thread_id ORDER BY (completed_at IS NULL) DESC, ordinal DESC LIMIT 1)
LEFT JOIN projection_projects p ON t.project_id=p.project_id
WHERE t.thread_id IN (SELECT value FROM json_each(?)) AND t.archived_at IS NULL AND t.deleted_at IS NULL
ORDER BY r.requested_at DESC
"""


def epoch(value):
    return int(datetime.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp())


# The partial recovery index covers active jobs. Check historical runs only
# occasionally, retaining previously active IDs to catch transitions immediately.
lock = threading.Lock()
candidates = set()
next_scan = 0.0


def snapshot():
    global candidates, next_scan
    runtime = json.loads((DATA / "server-runtime.json").read_text())
    origin = urlsplit(runtime["origin"])
    if origin.scheme != "http" or origin.hostname not in ("localhost", "127.0.0.1", "::1") or not origin.port:
        raise ValueError("Expected a local T3 server")
    base = f"http://{origin.netloc}/" + quote((DATA / "environment-id").read_text().strip(), safe="")
    now = int(time.time())
    result = []
    with lock, closing(sqlite3.connect((DATA / "statev2.sqlite").as_uri() + "?mode=ro", uri=True)) as db:
        if time.monotonic() >= next_scan:
            cutoff = datetime.datetime.fromtimestamp(now - 3600, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
            candidates = {r[0] for r in db.execute("""
                SELECT thread_id FROM orchestration_v2_projection_runs
                WHERE status IN ('failed','completed') AND completed_at >= ?
            """, (cutoff,))}
            next_scan = time.monotonic() + 120
        candidates.update(r[0] for r in db.execute("""
            SELECT thread_id FROM orchestration_v2_projection_runs
            WHERE status IN ('queued', 'preparing', 'starting', 'running', 'waiting')
        """))
        for tid, title, project, status, start, end, provider, pending in db.execute(QUERY, (json.dumps(list(candidates)),)):
            if end and now - epoch(end) > (3600 if status == "failed" else 600):
                continue
            mode = status
            if not end and pending:
                mode, status = "waiting", "input needed"
            elif status in ("starting", "preparing"):
                mode = "queued"
            if mode not in ("waiting", "running", "queued", "failed", "completed"):
                continue
            token = hmac.new(KEY.encode(), tid.encode(), hashlib.sha256).hexdigest()
            result.append(dict(id=token, url=base + "/" + quote(tid, safe=""),
                               title=title, project=project, status=status.capitalize(),
                               mode=mode, start=epoch(start), end=epoch(end) if end else None))
    return sorted(result, key=lambda r: ["waiting", "running", "queued", "failed", "completed"].index(r["mode"]))


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # URLs contain private capabilities.

    def do_GET(self):
        if self.headers.get("Host") != HOST:
            return self.send_error(403)
        try:
            mime = "text/html"
            if self.path == "/feed/" + KEY:
                mime = "application/json"
                body = json.dumps(snapshot())
            elif self.path == "/":
                body = "T3 Pulse is online. Refresh your live folder in Cra."
            else:
                body = None
        except (sqlite3.Error, ValueError, OSError, KeyError, TypeError):
            return self.send_error(503)
        if not body:
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body.encode())


if __name__ == "__main__":
    KEY = (HOME / "key").read_text().strip()
    if len(KEY) != 64:
        raise ValueError("Invalid local feed key")
    ThreadingHTTPServer(("127.0.0.1", 47381), Handler).serve_forever()
