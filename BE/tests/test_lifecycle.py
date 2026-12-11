"""The server must never leave processes behind: no heartbeat → exit, and exit kills a running Claude job."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from urllib.request import Request, urlopen

from tests.fixture import make_course

SERVER = Path(__file__).resolve().parent.parent / "server.py"
PORT = 8797
BASE = f"http://localhost:{PORT}"


def post(path, body):
    req = Request(BASE + path, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}, method="POST")
    return json.load(urlopen(req))


def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False


class LifecycleTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        tmp = Path(self.tmp.name)
        fake = tmp / "bin" / "claude"
        fake.parent.mkdir()
        fake.write_text("#!/bin/sh\nexec sleep 300\n")
        fake.chmod(0o755)
        self.env = {**os.environ, "STUDIO_DATA": str(tmp / "data"), "STUDIO_PORT": str(PORT), "STUDIO_AUTO_EXIT": "2",
                    "PATH": f"{fake.parent}:{os.environ['PATH']}"}
        self.course = make_course(tmp / "course")

    def tearDown(self):
        if self.server.poll() is None:
            self.server.kill()
            self.server.wait()
        self.tmp.cleanup()

    def start(self):
        self.server = subprocess.Popen([sys.executable, str(SERVER)], env=self.env, stdout=subprocess.DEVNULL)
        for _ in range(50):
            try:
                urlopen(BASE + "/api/heartbeat")
                return
            except OSError:
                time.sleep(0.1)
        self.fail("server did not start")

    def start_job(self):
        sid = post("/api/sessions", {"path": str(self.course)})["id"]
        post(f"/api/s/{sid}/import", {})
        post(f"/api/s/{sid}/jobs", {"kind": "bank-more", "lectures": ["L1"]})
        pid_file = Path(self.env["STUDIO_DATA"]) / "jobs.pid"
        for _ in range(50):
            if pid_file.exists() and pid_file.read_text():
                return int(pid_file.read_text())
            time.sleep(0.1)
        self.fail("job did not start")

    def test_exits_without_heartbeat_and_kills_the_job(self):
        self.start()
        pid = self.start_job()
        self.assertTrue(alive(pid))
        self.server.wait(timeout=15)
        time.sleep(0.3)
        self.assertFalse(alive(pid))

    def test_sigterm_kills_the_job(self):
        self.start()
        pid = self.start_job()
        self.server.terminate()
        self.server.wait(timeout=5)
        time.sleep(0.3)
        self.assertFalse(alive(pid))


if __name__ == "__main__":
    unittest.main()
