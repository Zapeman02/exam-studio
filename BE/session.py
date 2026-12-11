"""A study session: a course folder (read-only source material) plus the app's own store in data/sessions/<id>/.

A course folder may have an exam/ folder made by the exam skills. It can be imported as starting info; the app never writes to it.
"""
import csv
import json
import re
import shutil
import threading
from pathlib import Path

import jslit
from grading import lecture_key

EXAM_HEADER = ["date", "exam", "type", "score", "max", "percent", "grade"]
QUESTION_HEADER = ["date", "exam", "type", "question", "lecture", "topic", "points", "max"]
DEFAULT_MOCK_SIZE = 40
NEW_FACTS = {
    "title": "", "code": "", "examDate": "", "gradeLimits": [60, 75, 90], "language": "", "format": "mc",
    "mockSize": DEFAULT_MOCK_SIZE, "lectures": [], "lectureInfo": {}, "slugs": {}, "weighting": {},
    "ilos": [], "sources": [], "conflicts": [], "emphasis": [], "oldExams": [], "oldExamUse": "", "hints": [],
    "iloSource": "", "missing": [], "context": "", "stage": "new",
}
DEFAULTS = {
    "session.json": NEW_FACTS,
    "files.json": {"roles": {}, "suggested": {}, "traps": {}},
    "bank.json": {"items": []},
    "deck.json": {"cards": []},
    "progress.json": {"xp": 0, "days": [], "q": {}, "cards": {}, "bestRun": 0, "current": None},
}
MATERIAL_EXT = {".md", ".pdf", ".docx", ".pptx", ".txt", ".html"}
SKIP_DIRS = {"node_modules", "__pycache__", "generated exams"}
ROLES = ["slides", "reading", "answer-key", "old-exam-benchmark", "old-exam-source", "notes", "study-guide", "ignore"]
MOCK_FILE = re.compile(r"^((?:mock|drill)-\d+)\.html$")
MAX_FILES = 500


class Course:
    def __init__(self, root, store):
        self.root = Path(root)
        self.store = Path(store)
        self.exam = self.root / "exam"
        self.lock = threading.RLock()

    def has_exam(self):
        return (self.exam / "CLAUDE.md").exists()

    def is_ready(self):
        return self.read("session.json").get("stage") == "ready"

    def read(self, name):
        path = self.store / name
        with self.lock:
            data = json.loads(path.read_text()) if path.exists() else {}
            data = {**json.loads(json.dumps(DEFAULTS[name])), **data}
            if name == "session.json" and not data["ilos"] and data["context"]:
                data["ilos"] = parse_ilos(md_section(data["context"], "learning outcomes"), set(data["slugs"]))
                data["iloSource"] = "exam/CLAUDE.md" if data["ilos"] else ""
                data["missing"] = [m for m in data["missing"] if m != "ilos"] if data["ilos"] else sorted(set(data["missing"]) | {"ilos"})
            return data

    def write(self, name, data):
        with self.lock:
            self.store.mkdir(parents=True, exist_ok=True)
            tmp = self.store / f".{name}.tmp"
            tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False))
            tmp.replace(self.store / name)

    def notes(self):
        path = self.store / "notes.md"
        return path.read_text() if path.exists() else ""

    def save_notes(self, text):
        with self.lock:
            self.store.mkdir(parents=True, exist_ok=True)
            (self.store / "notes.md").write_text(text)

    def summary_path(self):
        path = self.exam / "slide-summary.html"
        return path if path.exists() else None

    # Results (same CSV format as the exam-mock skill, kept in the store)

    def exam_rows(self):
        return [{**r, "score": num(r["score"]), "max": num(r["max"]), "percent": num(r["percent"])}
                for r in read_csv(self.store / "results" / "exam-results.csv")]

    def question_rows(self):
        return [{**r, "question": int(r["question"]), "points": num(r["points"]), "max": num(r["max"])}
                for r in read_csv(self.store / "results" / "question-results.csv")]

    def log(self, day, exam, kind, results, got, top, pct, grade):
        with self.lock:
            folder = self.store / "results"
            folder.mkdir(parents=True, exist_ok=True)
            append(folder / "exam-results.csv", EXAM_HEADER, [[day, exam, kind, fmt(got), fmt(top), f"{pct:.1f}".replace(".", ","), grade]])
            append(folder / "question-results.csv", QUESTION_HEADER,
                   [[day, exam, kind, r["n"], r["k"], r["s"], fmt(r["p"]), fmt(r["m"])] for r in results])

    def next_name(self, kind):
        """mock-04 if mock-01..03 already exist (here or in the imported results), so names never clash."""
        used = {r["exam"] for r in read_csv(self.store / "results" / "exam-results.csv")}
        numbers = [int(n.split("-")[1]) for n in used if n.startswith(kind + "-") and n.split("-")[1].isdigit()]
        return f"{kind}-{max(numbers, default=0) + 1:02d}"

    def history(self):
        path = self.store / "history.json"
        return json.loads(path.read_text())["quizzes"] if path.exists() else []

    def save_history(self, record):
        with self.lock:
            self.store.mkdir(parents=True, exist_ok=True)
            quizzes = self.history() + [record]
            tmp = self.store / ".history.json.tmp"
            tmp.write_text(json.dumps({"quizzes": quizzes}, ensure_ascii=False))
            tmp.replace(self.store / "history.json")

    # Material

    def files(self):
        out = []
        for path in sorted(self.root.rglob("*")):
            rel = path.relative_to(self.root)
            if not path.is_file() or path.suffix.lower() not in MATERIAL_EXT or any(p.startswith(".") or p in SKIP_DIRS for p in rel.parts):
                continue
            out.append(rel.as_posix())
            if len(out) >= MAX_FILES:
                break
        return out

    def material(self):
        data = self.read("files.json")
        return [{"path": p, "role": data["roles"].get(p) or data["suggested"].get(p) or guess_role(p), "traps": data["traps"].get(p, [])}
                for p in self.files()]

    def set_role(self, path, role):
        data = self.read("files.json")
        data["roles"][path] = role
        self.write("files.json", data)

    # Optional import of an exam/ folder made by the exam-study-setup skill

    def import_exam(self):
        """Facts, results, old mocks (as bank questions) and flashcards from exam/. App-made results and questions stay."""
        claude_md = (self.exam / "CLAUDE.md").read_text()
        facts = {**self.read("session.json"), **parse_claude_md(claude_md)}
        facts["context"] = claude_md
        facts["stage"] = "ready"
        facts["missing"] = [] if facts["ilos"] else ["ilos"]
        facts["iloSource"] = "exam/CLAUDE.md" if facts["ilos"] else ""
        self._merge_results()
        items, mocks = import_mocks(self.exam / "generated exams")
        bank = self.read("bank.json")
        own = [q for q in bank["items"] if not q["id"].startswith(("mock-", "drill-"))]
        bank["items"] = items + own
        facts["lectures"] = sorted({q["k"] for q in bank["items"]} | set(facts["slugs"]) | set(facts["lectures"]), key=lecture_key)
        progress = self.read("progress.json")
        progress["q"] = {**history_state(items, mocks, self.question_rows()), **progress["q"]}
        progress["days"] = sorted(set(progress["days"]) | {r["date"] for r in self.exam_rows()})
        deck = self.read("deck.json")
        imported = import_cards(self.exam / "generated exams" / "flashcards.html")
        ids = {c["id"] for c in imported}
        deck["cards"] = imported + [c for c in deck["cards"] if c["id"] not in ids]
        if not self.notes().strip() and (self.exam / "course-notes.md").exists():
            self.save_notes((self.exam / "course-notes.md").read_text())
        self.write("bank.json", bank)
        self.write("deck.json", deck)
        self.write("progress.json", progress)
        self.write("session.json", facts)
        return facts

    def _merge_results(self):
        """Adds exam/results rows that the store doesn't have yet (matched on date + exam)."""
        folder = self.store / "results"
        folder.mkdir(parents=True, exist_ok=True)
        for name, header, key in (("exam-results.csv", EXAM_HEADER, ("date", "exam")),
                                  ("question-results.csv", QUESTION_HEADER, ("date", "exam", "question"))):
            source = self.exam / "results" / name
            if not source.exists():
                continue
            mine = folder / name
            if not mine.exists():
                shutil.copyfile(source, mine)
                continue
            have = {tuple(r[k] for k in key) for r in read_csv(mine)}
            new = [[r[h] for h in header] for r in read_csv(source) if tuple(r[k] for k in key) not in have]
            if new:
                append(mine, header, new)


def parse_claude_md(text):
    sections = {}
    for part in re.split(r"^## ", text, flags=re.M)[1:]:
        head, _, body = part.partition("\n")
        sections[head.strip().lower()] = body
    title = re.search(r"^# (.+?)(?::.*)?$", text, re.M)
    facts_text = sections.get("exam facts", "")
    exam_date = re.search(r"\d{4}-\d{2}-\d{2}", facts_text)
    limits = re.search(r"(\d+)\s*/\s*(\d+)\s*/\s*(\d+)\s*%", facts_text)
    language = re.search(r"Language:\**\s*([A-Za-zÅÄÖåäö]+)", facts_text)
    fmt_ = re.search(r"`(mc|written|mixed)`", sections.get("question format", ""))
    size = re.search(r"~(\d+)-question", text)
    slugs = {}
    for line in sections.get("topic slugs", "").splitlines():
        m = re.match(r"-\s*([A-Za-z0-9]+):\s*(.+)", line.strip())
        if m:
            slugs[m.group(1)] = re.findall(r"`([^`]+)`", m.group(2))
    name = title.group(1).strip() if title else "Course"
    ilos = parse_ilos(md_section(text, "learning outcomes"), set(slugs))
    return {
        "title": name,
        "code": name.split()[0],
        "examDate": exam_date.group() if exam_date else "",
        "gradeLimits": [int(g) for g in limits.groups()] if limits else [60, 75, 90],
        "language": language.group(1) if language else "English",
        "format": fmt_.group(1) if fmt_ else "mc",
        "mockSize": int(size.group(1)) if size else DEFAULT_MOCK_SIZE,
        "slugs": slugs,
        "lectures": sorted(slugs, key=lecture_key),
        "ilos": ilos,
    }


def md_section(text, name):
    """The body of one '## ' section of a markdown text."""
    for part in re.split(r"^## ", text, flags=re.M)[1:]:
        head, _, body = part.partition("\n")
        if head.strip().lower() == name:
            return body
    return ""


def parse_ilos(text, lectures):
    """Numbered ILOs, e.g. `1. "verbatim text": L1, L3 (cases), NSE.` The lecture ids after the text say where it is covered;
    none (or "all lectures") means every lecture."""
    out = []
    for line in text.splitlines():
        m = re.match(r"\s*\d+\.\s*(.+)", line)
        if not m:
            continue
        body = m.group(1)
        quoted = re.match(r'"([^"]+)"\s*:?\s*(.*)', body)
        ilo, rest = (quoted.group(1), quoted.group(2)) if quoted else (body.split(":", 1)[0], body.split(":", 1)[1] if ":" in body else "")
        covered = [] if re.search(r"\ball lectures\b", rest, re.I) else list(dict.fromkeys(k for k in re.findall(r"\b[A-Za-z]+\d*\b", rest) if k in lectures))
        out.append({"text": ilo.strip(), "lectures": sorted(covered, key=lecture_key)})
    return out


def import_mocks(folder):
    """Questions from the skill's mock-NN/drill-NN pages, with ids that map back to the CSV rows."""
    items, mocks = [], set()
    if not folder.exists():
        return items, mocks
    for path in sorted(folder.iterdir()):
        m = MOCK_FILE.match(path.name)
        if not m:
            continue
        try:
            env = jslit.page_consts(path.read_text())
        except (ValueError, IndexError):
            continue
        adhd = env.get("ADHD", {})
        mocks.add(m.group(1))
        for n, q in enumerate(env.get("Q", []), 1):
            item = {key: q[key] for key in ("k", "s", "t", "h", "q", "o", "a", "items", "e") if key in q}
            item["id"] = f"{m.group(1)}-{n:02d}"
            item["src"] = f"exam/generated exams/{path.name}"
            if str(n) in adhd:
                item["adhd"] = adhd[str(n)]
            items.append(item)
    return items, mocks


def history_state(items, mocks, rows):
    """Per-question state from result rows of the imported mocks."""
    ids = {q["id"] for q in items}
    state = {}
    for r in rows:
        item_id = f"{r['exam']}-{r['question']:02d}"
        if r["exam"] not in mocks or item_id not in ids:
            continue
        s = state.setdefault(item_id, {"drawn": 0, "right": 0, "wrong": 0, "run": 0})
        full = r["points"] >= r["max"]
        s["drawn"] += 1
        s["right" if full else "wrong"] += 1
        s["run"] = s["run"] + 1 if full else 0
        s["last"] = r["date"]
    return state


def import_cards(path):
    if not path.exists():
        return []
    try:
        env = jslit.page_consts(path.read_text())
    except (ValueError, IndexError):
        return []
    return [{key: c[key] for key in ("id", "k", "t", "q", "o", "a", "e") if key in c} for c in env.get("CARDS", [])]


def guess_role(path):
    p = path.lower()
    if "facit" in p or "answer" in p:
        return "answer-key"
    if "old exam" in p or "exam-old" in p or "tenta" in p:
        return "old-exam-source"
    if p.startswith("exam/"):
        return "notes"
    if p.startswith("lectures/") or "slide" in p:
        return "slides"
    if "reading" in p:
        return "reading"
    if "study_guide" in p or "study guide" in p or "studyguide" in p or "syllabus" in p or "kursplan" in p:
        return "study-guide"
    if "note" in p or p.endswith(".md"):
        return "notes"
    return "ignore"


def read_csv(path):
    if not path.exists():
        return []
    with path.open(newline="") as f:
        return [r for r in csv.DictReader(f, delimiter=";") if r.get("date")]


def num(text):
    return float(str(text).replace(",", ".")) if "," in str(text) or "." in str(text) else int(text)


def fmt(value):
    return str(int(value)) if float(value).is_integer() else str(value).replace(".", ",")


def append(path, header, rows):
    new = not path.exists() or not path.read_text().strip()
    with path.open("a", newline="") as f:
        if not new and not path.read_text().endswith("\n"):
            f.write("\n")
        writer = csv.writer(f, delimiter=";", lineterminator="\n")
        if new:
            writer.writerow(header)
        writer.writerows(rows)
