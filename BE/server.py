import atexit
import hashlib
import json
import os
import re
import shutil
import signal
import sys
import threading
import time
from datetime import date
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import bank
import claude
import grading
from session import ROLES, Course

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("STUDIO_DATA", ROOT / "data"))
PORT = int(os.environ.get("STUDIO_PORT", "8770"))
AUTO_EXIT_SECONDS = float(os.environ.get("STUDIO_AUTO_EXIT", "180"))  # hidden Chromium windows throttle the 15 s heartbeat to ~1/min
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
LECTURE = re.compile(r"^[A-Za-z0-9]{1,12}$")
HIDDEN = ("a", "e", "answer", "rubric")


class HttpError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


class App:
    def __init__(self, data_dir):
        self.data = data_dir
        self.data.mkdir(parents=True, exist_ok=True)
        self.registry_path = data_dir / "sessions.json"
        self.registry = json.loads(self.registry_path.read_text()) if self.registry_path.exists() else {"sessions": [], "last": None}
        self.courses = {}
        self.lock = threading.RLock()
        self.jobs = claude.Jobs(data_dir / "jobs.pid")
        self.last_beat = time.time()

    def beat(self):
        self.last_beat = time.time()
        return {"ok": True}

    # Sessions

    def course(self, sid):
        with self.lock:
            entry = next((s for s in self.registry["sessions"] if s["id"] == sid), None)
            if not entry:
                raise HttpError(404, "Unknown session")
            if sid not in self.courses:
                self.courses[sid] = Course(entry["path"], self.data / "sessions" / sid)
            return self.courses[sid]

    def save_registry(self):
        tmp = self.data / ".sessions.json.tmp"
        tmp.write_text(json.dumps(self.registry, indent=1, ensure_ascii=False))
        tmp.replace(self.registry_path)

    def sessions(self):
        return {"sessions": [self.card(s["id"]) for s in self.registry["sessions"]], "last": self.registry.get("last"),
                "totals": self.totals()}

    def totals(self):
        """Stats over every session for the start screen: XP adds up, study days are joined for the streak."""
        xp, days, quizzes, cards = 0, set(), 0, 0
        for s in self.registry["sessions"]:
            c = self.course(s["id"])
            progress = c.read("progress.json")
            xp += progress["xp"]
            days |= set(progress["days"])
            quizzes += len(c.exam_rows())
            cards += sum(x.get("r", 0) + x.get("w", 0) for x in progress["cards"].values())
        return {"level": grading.level(xp), "streak": grading.day_streak(days, date.today()), "quizzes": quizzes, "cards": cards}

    def card(self, sid):
        c = self.course(sid)
        facts = c.read("session.json")
        if facts["stage"] != "ready":
            return {"id": sid, "path": str(c.root), "title": facts["title"] or c.root.name, "ready": False, "stage": facts["stage"]}
        progress = c.read("progress.json")
        return {"id": sid, "path": str(c.root), "title": facts["title"], "code": facts["code"], "ready": True,
                "examDate": facts["examDate"], "daysLeft": days_left(facts["examDate"]),
                "predicted": grading.predicted(c.exam_rows(), facts["gradeLimits"]),
                "streak": grading.day_streak(progress["days"], date.today()), "level": grading.level(progress["xp"])}

    def add_session(self, body):
        path = Path(str(body.get("path", ""))).expanduser()
        if not path.is_absolute() or not path.is_dir():
            raise HttpError(400, "Choose an existing course folder")
        path = path.resolve()
        sid = hashlib.sha1(str(path).encode()).hexdigest()[:8]
        with self.lock:
            if not any(s["id"] == sid for s in self.registry["sessions"]):
                self.registry["sessions"].append({"id": sid, "path": str(path)})
            self.registry["last"] = sid
            self.save_registry()
        return self.card(sid)

    def remove_session(self, sid):
        """Deletes the session and the app's data for it. The course folder is never touched."""
        self.course(sid)
        job = self.jobs.status()
        if job and job["session"] == sid and job["status"] == "running":
            self.jobs.cancel()
        shutil.rmtree(self.data / "sessions" / sid, ignore_errors=True)
        with self.lock:
            self.registry["sessions"] = [s for s in self.registry["sessions"] if s["id"] != sid]
            self.courses.pop(sid, None)
            if self.registry.get("last") == sid:
                self.registry["last"] = None
            self.save_registry()
        return {"ok": True}

    def open_session(self, sid):
        self.course(sid)
        with self.lock:
            self.registry["last"] = sid
            self.save_registry()
        return {"ok": True}

    def import_exam(self, sid):
        c = self.course(sid)
        if not c.has_exam():
            raise HttpError(400, "This folder has no exam/CLAUDE.md")
        if self.jobs.busy():
            raise HttpError(409, "Wait until the running job is done")
        return c.import_exam()

    def setup(self, sid):
        c = self.course(sid)
        return {"facts": c.read("session.json"), "hasExam": c.has_exam(), "files": c.material(),
                "bank": len(c.read("bank.json")["items"]), "cards": len(c.read("deck.json")["cards"])}

    # Overview

    def overview(self, sid):
        c = self.course(sid)
        facts, progress, items = c.read("session.json"), c.read("progress.json"), c.read("bank.json")["items"]
        rows, exams = c.question_rows(), c.exam_rows()
        weak = grading.weak_topics(rows)
        mastery = grading.mastery(rows)
        lectures = sorted(set(facts.get("lectures", [])) | set(mastery), key=grading.lecture_key)
        status = bank.status(items, progress["q"], facts["mockSize"])
        cards = c.read("deck.json")["cards"]
        wrong_cards = sum(1 for card in cards if progress["cards"].get(card["id"], {}).get("last") == "w")
        return {
            "facts": facts, "daysLeft": days_left(facts["examDate"]),
            "predicted": grading.predicted(exams, facts["gradeLimits"]),
            "trend": [{k: r[k] for k in ("date", "exam", "type", "percent", "grade")} for r in exams],
            "mastery": [{"k": k, "pct": mastery.get(k)} for k in lectures],
            "weak": weak[:5], "weakCount": len(weak),
            "level": grading.level(progress["xp"]), "streak": grading.day_streak(progress["days"], date.today()),
            "bank": status, "coverage": bank.coverage(items, progress["q"])["pct"],
            "current": quiz_summary(progress["current"]),
            "next": next_step(progress["current"], weak, wrong_cards),
            "cards": {"total": len(cards), "wrong": wrong_cards, "unchecked": sum(1 for card in cards if not card.get("ilo"))},
        }

    def settings(self, sid):
        return self.course(sid).read("session.json")

    def save_settings(self, sid, body):
        c = self.course(sid)
        facts = c.read("session.json")
        if "title" in body and str(body["title"]).strip():
            facts["title"] = str(body["title"]).strip()
        if "examDate" in body:
            if body["examDate"] and not DATE.match(str(body["examDate"])):
                raise HttpError(400, "Exam date must be YYYY-MM-DD")
            facts["examDate"] = body["examDate"] or ""
        if "language" in body and str(body["language"]).strip():
            facts["language"] = str(body["language"]).strip()
        if "gradeLimits" in body:
            limits = body["gradeLimits"]
            if not (isinstance(limits, list) and len(limits) == 3 and all(isinstance(x, int) for x in limits) and 0 < limits[0] < limits[1] < limits[2] <= 100):
                raise HttpError(400, "Grade limits must be three rising percentages")
            facts["gradeLimits"] = limits
        if "mockSize" in body:
            if not isinstance(body["mockSize"], int) or not 5 <= body["mockSize"] <= 150:
                raise HttpError(400, "Mock size must be 5–150")
            facts["mockSize"] = body["mockSize"]
        if "weighting" in body:
            w = body["weighting"]
            if not isinstance(w, dict) or not all(isinstance(v, int) and v >= 0 for v in w.values()):
                raise HttpError(400, "Weighting must be whole numbers")
            facts["weighting"] = {k: v for k, v in w.items() if v}
        if "code" in body:
            facts["code"] = str(body["code"]).strip()[:20]
        if "format" in body:
            if body["format"] not in ("mc", "written", "mixed"):
                raise HttpError(400, "Unknown format")
            facts["format"] = body["format"]
        if "oldExamUse" in body:
            if body["oldExamUse"] not in ("benchmark", "source"):
                raise HttpError(400, "Old exams are a benchmark or a source")
            facts["oldExamUse"] = body["oldExamUse"]
        if "ilos" in body:
            if not isinstance(body["ilos"], list) or not all(isinstance(i, str) for i in body["ilos"]):
                raise HttpError(400, "ILOs must be a list of text")
            # An ILO you keep keeps its lectures; a new one applies to every lecture until a scan maps it.
            old = {i["text"]: i["lectures"] for i in facts["ilos"]}
            before = [i["text"] for i in facts["ilos"]]
            facts["ilos"] = [{"text": i.strip(), "lectures": old.get(i.strip(), [])} for i in body["ilos"] if i.strip()]
            if [i["text"] for i in facts["ilos"]] != before:
                # Cards point at ILOs by number, so edited ILOs make every card unchecked until the deck is checked again.
                with c.lock:
                    deck = c.read("deck.json")
                    for card in deck["cards"]:
                        card.pop("ilo", None)
                    c.write("deck.json", deck)
            if facts["ilos"] and not facts["iloSource"]:
                facts["iloSource"] = "typed in"
            if not facts["ilos"]:
                facts["iloSource"] = ""
        if "lectures" in body:
            lectures = body["lectures"]
            if not isinstance(lectures, list) or not all(isinstance(k, str) and LECTURE.match(k) for k in lectures):
                raise HttpError(400, "Lectures are short ids like L1, L2, NSE")
            facts["lectures"] = list(dict.fromkeys(lectures))
        answered = {"examDate": facts["examDate"], "language": facts["language"], "oldExamUse": facts["oldExamUse"],
                    "ilos": bool(facts["ilos"]), "format": "format" in body, "gradeLimits": "gradeLimits" in body}
        facts["missing"] = [m for m in facts["missing"] if not answered.get(m)]
        c.write("session.json", facts)
        return facts

    # Quiz (mock or drill)

    def new_quiz(self, sid, body):
        c = self.course(sid)
        with c.lock:
            facts, progress, items = c.read("session.json"), c.read("progress.json"), c.read("bank.json")["items"]
            kind = "drill" if body.get("kind") == "drill" else "mock"
            size = body.get("size") if isinstance(body.get("size"), int) and 1 <= body["size"] <= 150 else facts["mockSize"]
            lectures = [k for k in body.get("lectures") or [] if isinstance(k, str)]
            weak = {(t["k"], t["s"]) for t in grading.weak_topics(c.question_rows())}
            pool = bank.selection(items, lectures, written=False, weak=weak if body.get("weakOnly") else None)
            if not pool:
                raise HttpError(400, "No questions match that selection")
            picked = bank.draw(pool, progress["q"], size, None if lectures or body.get("weakOnly") else facts.get("weighting"), weak)
            for q in picked:
                progress["q"].setdefault(q["id"], {"drawn": 0, "right": 0, "wrong": 0, "run": 0})["drawn"] += 1
            progress["current"] = {"name": c.next_name(kind), "kind": kind, "ids": [q["id"] for q in picked],
                                   "answers": {}, "created": date.today().isoformat()}
            c.write("progress.json", progress)
        return self.quiz(sid)

    def quiz(self, sid):
        c = self.course(sid)
        current = c.read("progress.json")["current"]
        if not current:
            return {"quiz": None}
        by_id = {q["id"]: q for q in c.read("bank.json")["items"]}
        questions = [public(by_id[i]) for i in current["ids"] if i in by_id]
        return {"quiz": {**current, "questions": questions}}

    def save_answers(self, sid, body):
        c = self.course(sid)
        with c.lock:
            progress = c.read("progress.json")
            if not progress["current"]:
                raise HttpError(409, "No quiz in progress")
            answers = body.get("answers")
            if not isinstance(answers, dict):
                raise HttpError(400, "answers must be an object")
            progress["current"]["answers"] = {k: v for k, v in answers.items() if k in progress["current"]["ids"]}
            c.write("progress.json", progress)
        return {"ok": True}

    def discard(self, sid):
        """Throws away an unfinished quiz. Questions you never answered count as unseen again."""
        c = self.course(sid)
        with c.lock:
            progress = c.read("progress.json")
            current = progress["current"] or {"ids": [], "answers": {}}
            for i in current["ids"]:
                s = progress["q"].get(i)
                if s and i not in current["answers"] and s["drawn"] > 0:
                    s["drawn"] -= 1
            progress["current"] = None
            c.write("progress.json", progress)
        return {"ok": True}

    def grade(self, sid):
        c = self.course(sid)
        with c.lock:
            facts, progress = c.read("session.json"), c.read("progress.json")
            current = progress["current"]
            if not current:
                raise HttpError(409, "No quiz in progress")
            by_id = {q["id"]: q for q in c.read("bank.json")["items"]}
            items = [by_id[i] for i in current["ids"] if i in by_id]
            limits = facts["gradeLimits"]
            before_pred = grading.predicted(c.exam_rows(), limits)
            before_level = grading.level(progress["xp"])["level"]
            results, got, top, pct = grading.grade_quiz(items, current["answers"])
            grade = grading.grade_of(pct, limits)
            today = date.today().isoformat()
            c.log(today, current["name"], current["kind"], results, got, top, pct, grade)
            c.save_history({"name": current["name"], "kind": current["kind"], "date": today,
                            "ids": [q["id"] for q in items], "answers": current["answers"]})
            grading.record(progress["q"], results, today)
            gain = grading.quiz_xp(got)
            progress["xp"] += gain
            progress["days"] = sorted(set(progress["days"]) | {today})
            progress["current"] = None
            c.write("progress.json", progress)
        after_pred = grading.predicted(c.exam_rows(), limits)
        level = grading.level(progress["xp"])
        return {
            **result_view(current["name"], current["kind"], today, items, results, current["answers"], limits),
            "xp": gain, "level": level, "levelUp": level["level"] > before_level,
            "predicted": after_pred, "gradeChanged": bool(before_pred and after_pred and before_pred["grade"] != after_pred["grade"]),
        }

    # History of graded mocks and drills (including results imported from exam/)

    def history(self, sid):
        c = self.course(sid)
        return {"items": [{k: r[k] for k in ("date", "exam", "type", "score", "max", "percent", "grade")} for r in reversed(c.exam_rows())],
                "limits": c.read("session.json")["gradeLimits"]}

    def history_item(self, sid, name, day):
        """One past quiz with every question. App quizzes keep your answers; imported ones only have points per question."""
        c = self.course(sid)
        limits = c.read("session.json")["gradeLimits"]
        by_id = {q["id"]: q for q in c.read("bank.json")["items"]}
        record = next((h for h in c.history() if h["name"] == name and h["date"] == day), None)
        if record:
            items = [by_id[i] for i in record["ids"] if i in by_id]
            results, *_ = grading.grade_quiz(items, record["answers"])
            return result_view(name, record["kind"], day, items, results, record["answers"], limits)
        rows = [r for r in c.question_rows() if r["exam"] == name and r["date"] == day]
        if not rows:
            raise HttpError(404, "No such result")
        results = [{"n": r["question"], "id": f"{name}-{r['question']:02d}", "k": r["lecture"], "s": r["topic"], "p": r["points"], "m": r["max"]} for r in rows]
        items = [by_id.get(r["id"]) for r in results]
        return {**result_view(name, rows[0]["type"], day, items, results, None, limits), "noAnswers": True}

    # Weak spots, coverage, flashcards

    def weak(self, sid):
        c = self.course(sid)
        items = c.read("bank.json")["items"]
        weak = grading.weak_topics(c.question_rows())
        counts = {}
        for q in items:
            counts[(q["k"], q["s"])] = counts.get((q["k"], q["s"]), 0) + 1
        return {"weak": [{**t, "questions": counts.get((t["k"], t["s"]), 0)} for t in weak]}

    def coverage(self, sid):
        c = self.course(sid)
        items, qstate = c.read("bank.json")["items"], c.read("progress.json")["q"]
        return {**bank.coverage(items, qstate), **bank.ilo_coverage(items, qstate, c.read("session.json")["ilos"])}

    def deck(self, sid):
        c = self.course(sid)
        progress = c.read("progress.json")
        return {"cards": c.read("deck.json")["cards"], "state": progress["cards"], "level": grading.level(progress["xp"]),
                "bestRun": progress["bestRun"]}

    def card_answer(self, sid, body):
        c = self.course(sid)
        with c.lock:
            cards = {card["id"]: card for card in c.read("deck.json")["cards"]}
            card = cards.get(body.get("id"))
            if not card:
                raise HttpError(404, "Unknown card")
            progress = c.read("progress.json")
            s = progress["cards"].setdefault(card["id"], {"r": 0, "w": 0})
            if "flag" in body:
                s["flag"] = bool(body["flag"])
                c.write("progress.json", progress)
                return {"state": s}
            ok = body.get("choice") == card["a"]
            run = body.get("run") if isinstance(body.get("run"), int) else 0
            before = grading.level(progress["xp"])["level"]
            gain = grading.card_xp(ok, run, s.get("last") == "w")
            s["r" if ok else "w"] += 1
            s["last"] = "r" if ok else "w"
            progress["xp"] += gain
            progress["bestRun"] = max(progress["bestRun"], run if ok else 0)
            progress["days"] = sorted(set(progress["days"]) | {date.today().isoformat()})
            c.write("progress.json", progress)
        level = grading.level(progress["xp"])
        return {"ok": ok, "a": card["a"], "e": card.get("e", ""), "gain": gain, "state": s, "level": level,
                "levelUp": level["level"] > before, "bestRun": progress["bestRun"]}

    def import_card_progress(self, sid, body):
        """Merges progress saved by an exam-flashcards page ({cards: {id: {r, w, last, flag}}, xp, best}) into this deck."""
        data = body.get("data")
        if isinstance(data, str):
            try:
                data = json.loads(data)
            except json.JSONDecodeError:
                raise HttpError(400, "That is not valid JSON")
        if not isinstance(data, dict) or not isinstance(data.get("cards"), dict):
            raise HttpError(400, "Expected the flashcard progress JSON ({\"cards\": {...}, \"xp\": ...})")
        c = self.course(sid)
        with c.lock:
            progress = c.read("progress.json")
            if progress.get("cardsImported"):
                raise HttpError(409, "Flashcard progress was already imported")
            ids = {card["id"] for card in c.read("deck.json")["cards"]}
            matched = 0
            for card_id, old in data["cards"].items():
                if card_id not in ids or not isinstance(old, dict):
                    continue
                s = progress["cards"].setdefault(card_id, {"r": 0, "w": 0})
                s["r"] += int(old.get("r") or 0)
                s["w"] += int(old.get("w") or 0)
                if old.get("last") in ("r", "w") and not s.get("last"):
                    s["last"] = old["last"]
                s["flag"] = bool(s.get("flag") or old.get("flag"))
                matched += 1
            xp = int(data.get("xp") or 0)
            progress["xp"] += xp
            progress["bestRun"] = max(progress["bestRun"], int(data.get("best") or 0))
            progress["cardsImported"] = True
            c.write("progress.json", progress)
        return {"cards": matched, "xp": xp}

    # Notes, summary, material

    def notes(self, sid):
        return {"text": self.course(sid).notes()}

    def save_notes(self, sid, body):
        if not isinstance(body.get("text"), str):
            raise HttpError(400, "text must be a string")
        self.course(sid).save_notes(body["text"])
        return {"ok": True}

    def summary(self, sid):
        path = self.course(sid).summary_path()
        if not path:
            raise HttpError(404, "No summary yet")
        return path.read_bytes()

    def material(self, sid):
        return {"files": self.course(sid).material(), "roles": ROLES}

    def set_role(self, sid, body):
        if body.get("role") not in ROLES or not isinstance(body.get("path"), str):
            raise HttpError(400, "Unknown role")
        self.course(sid).set_role(body["path"], body["role"])
        return {"ok": True}

    # Claude jobs

    def start_job(self, sid, body):
        c = self.course(sid)
        kind = body.get("kind")
        facts = c.read("session.json")
        lectures = facts["lectures"]
        if kind == "scan":
            work = claude.scan(c)
        elif kind == "infer-ilos":
            if not lectures:
                raise HttpError(400, "Add the lectures first")
            work = claude.infer_ilos(c)
        elif kind == "build":
            if not lectures:
                raise HttpError(400, "Add at least one lecture first")
            if not facts["ilos"]:
                raise HttpError(400, "Add the learning outcomes first. Every question is written to test one of them.")
            work = claude.build(c)
        elif kind in ("bank-more", "deck-more"):
            chosen = [k for k in body.get("lectures") or lectures if k in lectures]
            if not chosen:
                raise HttpError(400, "No lectures to write for")
            work = (claude.bank_more if kind == "bank-more" else claude.deck_more)(c, chosen)
        elif kind == "deck-check":
            if not facts["ilos"]:
                raise HttpError(400, "Add the learning outcomes first. Cards are checked against them.")
            chosen = [k for k in body.get("lectures") or lectures if k in lectures]
            if not chosen:
                raise HttpError(400, "No lectures to check")
            work = claude.deck_check(c, chosen)
        else:
            raise HttpError(400, "Unknown job")
        job = self.jobs.start(kind, sid, work)
        if not job:
            raise HttpError(409, "Another job is running")
        if kind == "build" and facts["stage"] != "ready":
            facts["stage"] = "building"
            c.write("session.json", facts)
        return job

    def job(self):
        return {"job": self.jobs.status()}

    def cancel_job(self):
        self.jobs.cancel()
        return {"ok": True}


def days_left(exam_date):
    if not exam_date:
        return None
    try:
        return (date.fromisoformat(exam_date) - date.today()).days
    except ValueError:
        return None


def result_view(name, kind, day, items, results, answers, limits):
    """Everything a result screen shows: totals, per lecture, and every question with its points."""
    got = sum(r["p"] for r in results)
    top = sum(r["m"] for r in results)
    pct = 100 * got / top if top else 0
    by_lecture = {}
    for r in results:
        p, m = by_lecture.get(r["k"], (0, 0))
        by_lecture[r["k"]] = (p + r["p"], m + r["m"])
    questions = [{**r, "q": q, "answer": (answers or {}).get(r["id"])} for r, q in zip(results, items)]
    return {
        "name": name, "kind": kind, "date": day, "got": got, "max": top, "pct": round(pct, 1), "grade": grading.grade_of(pct, limits),
        "limits": limits,
        "byLecture": [{"k": k, "p": p, "m": m} for k, (p, m) in sorted(by_lecture.items(), key=lambda kv: grading.lecture_key(kv[0]))],
        "questions": questions,
        "lost": [x for x in questions if x["p"] < x["m"]],
    }


def public(q):
    """A question without its answer. Multiple response keeps the number to pick, like the exam does."""
    out = {k: v for k, v in q.items() if k not in HIDDEN}
    if q["t"] == "m":
        out["pick"] = len(q["a"])
    return out


def quiz_summary(current):
    if not current:
        return None
    return {"name": current["name"], "kind": current["kind"], "total": len(current["ids"]), "answered": len(current["answers"])}


def next_step(current, weak, wrong_cards):
    """The most useful next thing to do, for the big Continue button."""
    if current:
        return {"action": "resume", "label": f"Resume {current['name']}", "detail": f"{len(current['answers'])} of {len(current['ids'])} answered"}
    if weak:
        return {"action": "weak-drill", "label": "Weak-spot drill", "detail": f"{len(weak)} topics still cost points"}
    if wrong_cards:
        return {"action": "cards", "label": "Flashcards", "detail": f"{wrong_cards} cards in the wrong pile"}
    return {"action": "mock", "label": "New mock", "detail": "Full exam size, weighted per lecture"}


ROUTES = [
    ("GET", r"heartbeat", lambda app, m, b: app.beat()),
    ("GET", r"sessions", lambda app, m, b: app.sessions()),
    ("POST", r"sessions", lambda app, m, b: app.add_session(b)),
    ("DELETE", r"s/(\w+)", lambda app, m, b: app.remove_session(m[1])),
    ("POST", r"s/(\w+)/open", lambda app, m, b: app.open_session(m[1])),
    ("POST", r"s/(\w+)/import", lambda app, m, b: app.import_exam(m[1])),
    ("GET", r"s/(\w+)/setup", lambda app, m, b: app.setup(m[1])),
    ("GET", r"s/(\w+)/overview", lambda app, m, b: app.overview(m[1])),
    ("GET", r"s/(\w+)/settings", lambda app, m, b: app.settings(m[1])),
    ("PUT", r"s/(\w+)/settings", lambda app, m, b: app.save_settings(m[1], b)),
    ("GET", r"s/(\w+)/quiz", lambda app, m, b: app.quiz(m[1])),
    ("POST", r"s/(\w+)/quiz", lambda app, m, b: app.new_quiz(m[1], b)),
    ("PUT", r"s/(\w+)/quiz/answers", lambda app, m, b: app.save_answers(m[1], b)),
    ("POST", r"s/(\w+)/quiz/grade", lambda app, m, b: app.grade(m[1])),
    ("DELETE", r"s/(\w+)/quiz", lambda app, m, b: app.discard(m[1])),
    ("GET", r"s/(\w+)/history", lambda app, m, b: app.history(m[1])),
    ("GET", r"s/(\w+)/history/([\w-]+)/(\d{4}-\d{2}-\d{2})", lambda app, m, b: app.history_item(m[1], m[2], m[3])),
    ("GET", r"s/(\w+)/weak", lambda app, m, b: app.weak(m[1])),
    ("GET", r"s/(\w+)/coverage", lambda app, m, b: app.coverage(m[1])),
    ("GET", r"s/(\w+)/deck", lambda app, m, b: app.deck(m[1])),
    ("POST", r"s/(\w+)/card", lambda app, m, b: app.card_answer(m[1], b)),
    ("POST", r"s/(\w+)/cards/import", lambda app, m, b: app.import_card_progress(m[1], b)),
    ("GET", r"s/(\w+)/notes", lambda app, m, b: app.notes(m[1])),
    ("PUT", r"s/(\w+)/notes", lambda app, m, b: app.save_notes(m[1], b)),
    ("GET", r"s/(\w+)/summary", lambda app, m, b: app.summary(m[1])),
    ("GET", r"s/(\w+)/material", lambda app, m, b: app.material(m[1])),
    ("PUT", r"s/(\w+)/material", lambda app, m, b: app.set_role(m[1], b)),
    ("POST", r"s/(\w+)/jobs", lambda app, m, b: app.start_job(m[1], b)),
    ("GET", r"job", lambda app, m, b: app.job()),
    ("POST", r"job/cancel", lambda app, m, b: app.cancel_job()),
]


class Handler(SimpleHTTPRequestHandler):
    app = None

    def log_message(self, *args):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def route(self, method):
        path = urlparse(self.path).path
        if not path.startswith("/api/"):
            return super().do_GET() if method == "GET" else self.send_json(404, {"error": "Not found"})
        name = path[len("/api/"):]
        for verb, pattern, fn in ROUTES:
            match = re.fullmatch(pattern, name)
            if verb == method and match:
                try:
                    length = int(self.headers.get("Content-Length") or 0)
                    body = json.loads(self.rfile.read(length) or b"{}") if length else {}
                    result = fn(self.app, match, body if isinstance(body, dict) else {})
                except HttpError as e:
                    return self.send_json(e.status, {"error": str(e)})
                except json.JSONDecodeError:
                    return self.send_json(400, {"error": "Invalid JSON"})
                if isinstance(result, bytes):
                    return self.send_raw(200, result, "text/html; charset=utf-8")
                return self.send_json(200, result)
        self.send_json(404, {"error": "Not found"})

    def send_json(self, status, data):
        self.send_raw(status, json.dumps(data, ensure_ascii=False).encode(), "application/json")

    def send_raw(self, status, payload, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        self.route("GET")

    def do_POST(self):
        self.route("POST")

    def do_PUT(self):
        self.route("PUT")

    def do_DELETE(self):
        self.route("DELETE")


def watch_heartbeat(app, server):
    while True:
        time.sleep(min(5, AUTO_EXIT_SECONDS / 2))
        if time.time() - app.last_beat > AUTO_EXIT_SECONDS:
            server.shutdown()
            return


def main():
    app = App(DATA)
    claude.kill_orphans(app.jobs.pid_file)
    atexit.register(app.jobs.kill_all)
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sig, lambda *_: sys.exit(0))
    Handler.app = app
    try:
        server = ThreadingHTTPServer(("127.0.0.1", PORT), partial(Handler, directory=str(ROOT / "FE")))
    except OSError:
        sys.exit(f"Port {PORT} is busy: Exam Studio is probably already running")
    server.daemon_threads = True
    threading.Thread(target=watch_heartbeat, args=(app, server), daemon=True).start()
    print(f"Exam Studio on http://localhost:{PORT}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
