"""Scoring (same rules as the exam-mock engine.js), grades, weak spots, mastery and gamification numbers."""
from datetime import timedelta

FIRST_LEVEL_XP = 100
CARD_STREAK_CAP = 20
DEFAULT_LIMITS = [60, 75, 90]
XP_PER_POINT = 5
XP_FINISH = 20


def max_of(q):
    return 1 if q["t"] == "s" else len(q["a"]) if q["t"] == "m" else len(q["items"])


def score_of(q, ans):
    if q["t"] == "s":
        return 1 if ans == q["a"] else 0
    if q["t"] == "m":
        picked = set(ans or [])
        right = len(picked & set(q["a"]))
        return max(0, right - (len(picked) - right))
    ans = ans or []
    return sum(1 for i, want in enumerate(q["a"]) if i < len(ans) and ans[i] == want)


def grade_of(pct, limits=None):
    three, four, five = limits or DEFAULT_LIMITS
    return "5" if pct >= five else "4" if pct >= four else "3" if pct >= three else "U"


def grade_quiz(items, answers):
    """items: bank items in quiz order; answers: {item id: answer}. Returns per-question results and totals."""
    results = []
    for n, q in enumerate(items, 1):
        p, m = score_of(q, answers.get(q["id"])), max_of(q)
        results.append({"n": n, "id": q["id"], "k": q["k"], "s": q["s"], "p": p, "m": m})
    got = sum(r["p"] for r in results)
    top = sum(r["m"] for r in results)
    return results, got, top, (100 * got / top if top else 0)


def record(qstate, results, today):
    """Updates per-question state: times right/wrong and the current run of full scores."""
    for r in results:
        s = qstate.setdefault(r["id"], {"drawn": 0, "right": 0, "wrong": 0, "run": 0})
        full = r["p"] == r["m"]
        s["right" if full else "wrong"] += 1
        s["run"] = s["run"] + 1 if full else 0
        s["last"] = today


def weak_topics(rows):
    """Topics that lost points and haven't been fully right twice in a row since. Most points lost first.

    rows: question-results rows in date order, each {lecture, topic, points, max}.
    """
    topics = {}
    for r in rows:
        t = topics.setdefault((r["lecture"], r["topic"]), {"k": r["lecture"], "s": r["topic"], "lost": 0, "run": 0, "seen": 0})
        t["seen"] += 1
        if r["points"] >= r["max"]:
            t["run"] += 1
        else:
            t["lost"] += r["max"] - r["points"]
            t["run"] = 0
    weak = [t for t in topics.values() if t["lost"] and t["run"] < 2]
    return sorted(weak, key=lambda t: (-t["lost"], t["k"], t["s"]))


def mastery(rows):
    """Per lecture: points/max over the latest attempt of each topic, in percent."""
    latest = {}
    for r in rows:
        latest[(r["lecture"], r["topic"])] = r
    out = {}
    for (k, _), r in latest.items():
        p, m = out.get(k, (0, 0))
        out[k] = (p + r["points"], m + r["max"])
    return {k: round(100 * p / m) for k, (p, m) in out.items() if m}


def predicted(exam_rows, limits=None):
    """Grade from the mean of the last 3 mocks or real exams (drills don't count)."""
    last = [r["percent"] for r in exam_rows if r["type"] in ("mock", "real")][-3:]
    if not last:
        return None
    pct = sum(last) / len(last)
    return {"pct": round(pct, 1), "grade": grade_of(pct, limits), "from": len(last)}


def level(xp):
    """Each level needs more XP than the last: +50 per level up to 300, then +100 (100, 150, … 300, 400, 500 …)."""
    lvl, low, gap = 1, 0, FIRST_LEVEL_XP
    while xp >= low + gap:
        lvl, low = lvl + 1, low + gap
        gap += 50 if gap < 300 else 100
    return {"level": lvl, "xp": xp, "from": low, "to": low + gap}


def quiz_xp(got):
    return got * XP_PER_POINT + XP_FINISH


def card_xp(ok, run, was_wrong):
    """+2 XP per card in the current streak, capped at CARD_STREAK_CAP, plus a bonus for fixing a wrong card."""
    if not ok:
        return 2
    return 10 + min(max(run, 1) - 1, CARD_STREAK_CAP) * 2 + (5 if was_wrong else 0)


def day_streak(days, today):
    """Consecutive study days ending today (or yesterday, so the streak survives until you study today)."""
    have = set(days)
    day = today if today.isoformat() in have else today - timedelta(days=1)
    n = 0
    while day.isoformat() in have:
        n += 1
        day -= timedelta(days=1)
    return n


def lecture_key(k):
    """L2 before L10, and named modules (NSE) after numbered lectures."""
    digits = "".join(ch for ch in k if ch.isdigit())
    return (0, int(digits), k) if k[:1] == "L" and digits and k[1:].isdigit() else (1, 0, k)
