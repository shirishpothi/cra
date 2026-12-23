"""Read only local T3 v2 run metadata. Never read prompts or messages."""
import datetime
import hashlib
import hmac
import html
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
WHERE t.archived_at IS NULL AND t.deleted_at IS NULL
ORDER BY r.requested_at DESC
"""


def epoch(value):
    return int(datetime.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp())


def snapshot(target=None):
    now = int(time.time())
    result = []
    with closing(sqlite3.connect((DATA / "statev2.sqlite").as_uri() + "?mode=ro", uri=True)) as db:
        for tid, title, project, status, start, end, provider, pending in db.execute(QUERY):
            if not target and end and now - epoch(end) > (3600 if status == "failed" else 600):
                continue
            mode = status
            if not end and pending:
                mode, status = "waiting", "input needed"
            elif status in ("starting", "preparing"):
                mode = "queued"
            if not target and mode not in ("waiting", "running", "queued", "failed", "completed"):
                continue
            token = hmac.new(KEY.encode(), tid.encode(), hashlib.sha256).hexdigest()
            if target and token != target:
                continue
            row = dict(id=token, title=title, project=project, status=status.capitalize(),
                       mode=mode, start=epoch(start), end=epoch(end) if end else None,
                       seconds=max(0, now - epoch(end or start)), provider=provider)
            if target:
                return detail(row)
            result.append(row)
    return None if target else sorted(result, key=lambda r: ["waiting", "running", "queued", "failed", "completed"].index(r["mode"]))


def detail(row):
    color = {"waiting": "#ffbd54", "running": "#54edb1", "failed": "#ff7585"}.get(row["mode"], "#99afff")
    project, title, status, provider = (html.escape(row[k]) for k in ("project", "title", "status", "provider"))
    start = datetime.datetime.fromtimestamp(row["start"]).strftime("%d %b · %H:%M")
    elapsed = datetime.timedelta(seconds=(row["end"] or int(time.time())) - row["start"])
    refresh = '' if row["end"] else '<meta http-equiv="refresh" content="10">'
    return f"""<!doctype html><meta charset=utf-8>{refresh}<title>{title} · T3 Pulse</title>
<style>body{{background:#101118;color:#fafafa;font:16px system-ui;margin:12vh auto;padding:5vw;max-width:670px}}
small{{letter-spacing:.18em;color:#adb1c7}}h1{{font-size:clamp(26px,5vw,48px);letter-spacing:-.04em;overflow-wrap:anywhere}}
b{{color:{color}}}section{{border-top:1px solid #373944;padding-top:24px;line-height:2;color:#bcbfd1}}
</style><small>T3 PULSE &nbsp; / &nbsp; {project}</small><h1>{title}</h1>
<section><b>● &nbsp;{status}</b> &nbsp; · &nbsp; {provider}<br>Started {start} &nbsp; · &nbsp; Duration {elapsed}</section>"""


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
            elif self.path.startswith("/thread/"):
                body = snapshot(self.path[8:]) if len(self.path) == 72 else None
            elif self.path == "/":
                body = "T3 Pulse is online. Refresh your live folder in Cra."
            else:
                body = None
        except (sqlite3.Error, ValueError, OSError):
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
