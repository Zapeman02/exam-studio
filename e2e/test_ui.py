import csv
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from urllib.request import Request, urlopen

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "BE"))
from tests.fixture import make_course  # noqa: E402

PORT = 8798
BASE = f"http://localhost:{PORT}"
SHOTS = ROOT / "e2e" / "screenshots"


def post(path, body):
    req = Request(BASE + path, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}, method="POST")
    return json.load(urlopen(req))


class UiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        tmp = Path(cls.tmp.name)
        cls.course = make_course(tmp / "course")
        cls.store = tmp / "data"
        fake = tmp / "bin" / "claude"
        fake.parent.mkdir()
        fake.symlink_to(ROOT / "BE" / "tests" / "fake_claude.py")
        env = {**os.environ, "STUDIO_DATA": str(cls.store), "STUDIO_PORT": str(PORT), "PATH": f"{fake.parent}:{os.environ['PATH']}"}
        cls.server = subprocess.Popen([sys.executable, str(ROOT / "BE" / "server.py")], env=env, stdout=subprocess.DEVNULL)
        for _ in range(50):
            try:
                urlopen(f"{BASE}/api/heartbeat")
                break
            except OSError:
                time.sleep(0.1)
        cls.sid = post("/api/sessions", {"path": str(cls.course)})["id"]
        post(f"/api/s/{cls.sid}/import", {})
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch(executable_path=os.environ.get("STUDIO_CHROMIUM") or None)
        SHOTS.mkdir(exist_ok=True)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.server.terminate()
        cls.server.wait()
        cls.tmp.cleanup()

    def setUp(self):
        self.errors = []
        self.page = self.browser.new_page(viewport={"width": 1440, "height": 900})
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))

    def tearDown(self):
        self.page.close()
        self.assertEqual(self.errors, [])

    def go(self, view=""):
        self.page.goto(f"{BASE}/#/{view}")
        self.page.wait_for_load_state("networkidle")

    def start_mock(self):
        self.go(f"s/{self.sid}/practice")
        self.page.fill("#msize", "3")
        self.page.click("#mock")
        self.page.wait_for_selector(".qcard")

    def test_home_lists_the_session(self):
        self.go()
        self.page.click(f'.sessioncard[data-id="{self.sid}"]')
        self.page.wait_for_selector(".continue")
        self.assertIn("TST101 Test Course", self.page.inner_text(".vhead h1"))
        self.assertIn("Predicted", self.page.inner_text(".stat"))
        self.page.screenshot(path=SHOTS / "overview.png", full_page=True)

    def test_mock_with_keyboard_and_wires_then_grade_logs_results(self):
        self.start_mock()
        for _ in range(3):
            if self.page.query_selector(".match"):
                self.page.click('.lt[data-i="0"]')
                self.page.click('.rt[data-j="0"]')
                self.page.keyboard.press("2")
                self.page.keyboard.press("2")
                self.assertEqual(self.page.locator(".wires path").count(), 2)
                self.page.screenshot(path=SHOTS / "matching.png")
            else:
                self.page.keyboard.press("1")
            if self.page.query_selector("#next"):
                self.page.keyboard.press("Enter")
        self.page.click("#grade")
        self.page.wait_for_selector(".gradebadge")
        self.assertIn("XP", self.page.inner_text(".hero"))
        with open(self.store / "sessions" / self.sid / "results" / "exam-results.csv") as f:
            rows = list(csv.DictReader(f, delimiter=";"))
        self.assertEqual(rows[-1]["exam"], "mock-02")
        self.go(f"s/{self.sid}/history")
        self.page.click(".hrow >> nth=0")
        self.page.wait_for_selector(".backlink")
        self.page.click('[data-f="all"]')
        self.assertEqual(self.page.locator("#qlist .lost").count(), 3)
        self.page.screenshot(path=SHOTS / "history.png", full_page=True)

    def test_matching_by_drag_and_unlink(self):
        self.start_mock()
        while not self.page.query_selector(".match"):
            self.page.keyboard.press("Enter")
        dot = self.page.locator('.lt[data-i="1"] .mdot').bounding_box()
        target = self.page.locator('.rt[data-j="2"]').bounding_box()
        self.page.mouse.move(dot["x"] + 10, dot["y"] + 10)
        self.page.mouse.down()
        self.page.mouse.move(target["x"] + 20, target["y"] + 10, steps=8)
        self.page.mouse.up()
        self.assertEqual(self.page.locator(".wires path").count(), 1)
        self.page.click('.lt[data-i="1"]')
        self.page.click('.rt[data-j="2"]')
        self.assertEqual(self.page.locator(".wires path").count(), 0)
        self.page.click("#discard")
        self.page.click('.dialog [data-a="yes"]')
        self.page.wait_for_selector("#mock")

    def test_flashcard_answer_flips_and_gives_xp(self):
        self.go(f"s/{self.sid}/cards")
        self.page.wait_for_selector(".copts .opt")
        self.page.keyboard.press("1")
        self.page.wait_for_selector(".flip.flipped .verdict")
        self.assertIn("XP", self.page.inner_text(".back .gain"))
        self.page.keyboard.press("Enter")
        self.page.wait_for_selector(".flip:not(.flipped)")

    def test_flashcard_filters_combine_lectures_and_counts_update(self):
        self.go(f"s/{self.sid}/cards")
        self.page.wait_for_selector(".copts .opt")
        chips = self.page.locator(".chips [data-k]:not([data-k=all])")
        if chips.count() >= 2:
            chips.nth(0).click()
            self.page.locator(".chips [data-k]:not([data-k=all])").nth(1).click()
            self.assertEqual(self.page.locator(".chips .chipbtn.on").count(), 2)
            self.page.click(".chips [data-k=all]")
            self.assertEqual(self.page.locator(".chips .chipbtn.on").count(), 1)
        self.page.click("[data-n='10']")
        self.assertIn("on", self.page.get_attribute("[data-n='10']", "class"))
        before = int(self.page.inner_text("[data-p=new] .n"))
        self.page.keyboard.press("1")
        self.page.wait_for_selector(".flip.flipped .verdict")
        self.assertEqual(int(self.page.inner_text("[data-p=new] .n")), before - 1)

    def test_notes_autosave_in_app_data(self):
        self.go(f"s/{self.sid}/notes")
        self.page.fill("#notes", "# Notes\n\nTeacher said: focus on L2.\n")
        self.page.wait_for_function("document.querySelector('#state').textContent === 'Saved'")
        self.assertIn("focus on L2", (self.store / "sessions" / self.sid / "notes.md").read_text())

    def test_wizard_for_a_folder_without_exam(self):
        folder = Path(self.tmp.name) / "fresh"
        (folder / "lectures").mkdir(parents=True)
        (folder / "lectures" / "L1-intro.md").write_text("# L1\n")
        self.go()
        self.page.click("#new")
        self.page.fill("#path", str(folder))
        self.page.click("#add")
        self.page.wait_for_selector("#scan")
        self.assertEqual(self.page.locator(".side a[data-v]").count(), 3)
        self.page.click("#scan")
        self.page.wait_for_selector(".qcardsmall[data-m=examDate]", timeout=15000)
        self.assertEqual(self.page.input_value("#title"), "Fake Course")
        self.page.fill('[data-f="examDate"]', "2030-05-05")
        self.page.click('[data-save="examDate"]')
        self.page.wait_for_selector(".qcardsmall", state="detached")
        self.page.screenshot(path=SHOTS / "setup.png", full_page=True)
        self.page.click("#build")
        self.page.wait_for_selector(".continue", timeout=15000)
        self.assertEqual(self.page.locator(".side a[data-v]").count(), 8)
        self.assertFalse((folder / "exam").exists())

    def test_exam_folder_can_be_used_as_starting_info(self):
        folder = make_course(Path(self.tmp.name) / "withexam")
        self.go()
        self.page.click("#new")
        self.page.fill("#path", str(folder))
        self.page.click("#add")
        self.page.wait_for_selector("#import")
        self.page.click("#import")
        self.page.wait_for_selector(".continue")
        self.assertIn("TST101", self.page.inner_text(".vhead h1"))

    def test_delete_session_asks_first(self):
        folder = make_course(Path(self.tmp.name) / "todelete")
        sid = post("/api/sessions", {"path": str(folder)})["id"]
        self.go()
        card = f'.sessioncard[data-id="{sid}"]'
        self.page.click(f"{card} .del")
        self.page.wait_for_selector(".dialog")
        self.page.click('.dialog [data-a="no"]')
        self.assertEqual(self.page.locator(card).count(), 1)
        self.page.click(f"{card} .del")
        self.page.click('.dialog [data-a="yes"]')
        self.page.wait_for_selector(card, state="detached")
        self.assertFalse((self.store / "sessions" / sid).exists())
        self.assertTrue((folder / "exam" / "CLAUDE.md").exists())

    def test_guide_opens_from_home(self):
        self.go()
        self.page.click(".btnlink")
        self.page.wait_for_selector(".tree")
        self.assertIn("lectures/", self.page.inner_text(".tree"))
        self.page.screenshot(path=SHOTS / "guide.png", full_page=True)

    def test_mobile_has_no_horizontal_overflow(self):
        self.page.set_viewport_size({"width": 390, "height": 844})
        for view in ("overview", "practice", "weak", "cards"):
            self.go(f"s/{self.sid}/{view}")
            self.page.wait_for_timeout(200)
            overflow = self.page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
            self.assertLessEqual(overflow, 0, view)


if __name__ == "__main__":
    unittest.main()
