import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pulse


class SnapshotTest(unittest.TestCase):
    def test_active_run_survives_cancelled_followup(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(pulse, "DATA", Path(tmp)), patch.object(pulse, "KEY", "test"):
            (Path(tmp) / "server-runtime.json").write_text('{"origin":"http://127.0.0.1:3773"}')
            (Path(tmp) / "environment-id").write_text("env")
            db = sqlite3.connect(Path(tmp) / "statev2.sqlite")
            db.executescript("""
                CREATE TABLE orchestration_v2_projection_threads(thread_id TEXT,title,project_id,archived_at,deleted_at);
                CREATE TABLE projection_projects(project_id,title);
                CREATE TABLE orchestration_v2_projection_runs(run_id,thread_id TEXT,ordinal,status,requested_at,completed_at,provider);
                CREATE TABLE orchestration_v2_projection_runtime_requests(thread_id TEXT,node_id,status,kind);
                CREATE TABLE orchestration_v2_projection_nodes(node_id,run_id);
                INSERT INTO orchestration_v2_projection_threads VALUES(1,'<script>',1,NULL,NULL);
                INSERT INTO orchestration_v2_projection_runs VALUES(1,1,1,'running','2025-01-01T00:00:00Z',NULL,'test');
                INSERT INTO orchestration_v2_projection_runs VALUES(2,1,2,'cancelled','2025-01-01','2025-01-02','test');
            """)
            row, = pulse.snapshot()
            self.assertEqual(row["mode"], "running")
            self.assertEqual(row["url"], "http://127.0.0.1:3773/env/1")
            db.executescript("""
                INSERT INTO orchestration_v2_projection_nodes VALUES(1,1);
                INSERT INTO orchestration_v2_projection_runtime_requests VALUES(1,1,'pending','user_input');
            """)
            self.assertEqual(pulse.snapshot()[0]["mode"], "waiting")
            db.execute("UPDATE orchestration_v2_projection_threads SET archived_at=1")
            db.commit()
            db.close()
            self.assertEqual(pulse.snapshot(), [])
