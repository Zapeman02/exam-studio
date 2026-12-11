"""Drawing mocks and drills from the question bank, bank status and coverage."""
import random

from grading import lecture_key

WRITTEN = "w"


def drawn(qstate, item_id):
    return qstate.get(item_id, {}).get("drawn", 0)


def selection(items, lectures=None, written=False, weak=None):
    """Items matching the filters. weak: set of (lecture, topic) to keep, or None for all."""
    return [q for q in items
            if (not lectures or q["k"] in lectures)
            and (written or q["t"] != WRITTEN)
            and (weak is None or (q["k"], q["s"]) in weak)]


def quotas(available, size, weighting=None, fresh=None):
    """Questions per lecture: proportional to weighting (or to bank size), capped by what each lecture has.

    Leftover slots go to the lectures with the most least-drawn questions, so no lecture repeats while another has unused ones.
    """
    fresh = fresh or {}
    weights = {k: (weighting or {}).get(k, 0) for k in available}
    if not sum(weights.values()):
        weights = dict(available)
    total = sum(weights.values()) or 1
    size = min(size, sum(available.values()))
    want = {k: size * w / total for k, w in weights.items()}
    given = {k: min(int(want[k]), available[k]) for k in available}
    while sum(given.values()) < size:
        open_ = [k for k in available if given[k] < available[k]]
        k = max(open_, key=lambda k: (want[k] - given[k] > 0, fresh.get(k, 0) - given[k], want[k] - given[k], available[k] - given[k]))
        given[k] += 1
    return given


def draw(items, qstate, size, weighting=None, weak=frozenset(), rng=random):
    """Least-drawn questions first, so nothing repeats until the whole selection is used. Weak topics win ties."""
    by_lecture = {}
    for q in items:
        by_lecture.setdefault(q["k"], []).append(q)
    least = min((drawn(qstate, q["id"]) for q in items), default=0)
    fresh = {k: sum(1 for q in v if drawn(qstate, q["id"]) == least) for k, v in by_lecture.items()}
    picked = []
    for k, n in sorted(quotas({k: len(v) for k, v in by_lecture.items()}, size, weighting, fresh).items(), key=lambda kv: lecture_key(kv[0])):
        pool = sorted(by_lecture[k], key=lambda q: (drawn(qstate, q["id"]), (q["k"], q["s"]) not in weak, rng.random()))
        picked += pool[:n]
    return picked


def status(items, qstate, size):
    """How much of the multiple-choice bank is used, and whether the next mock would have to repeat questions."""
    mc = [q for q in items if q["t"] != WRITTEN]
    unseen = sum(1 for q in mc if not drawn(qstate, q["id"]))
    used = round(100 * (len(mc) - unseen) / len(mc)) if mc else 0
    return {"total": len(mc), "unseen": unseen, "usedPct": used, "low": unseen < size}


def coverage(items, qstate):
    """Per lecture and topic: questions in the bank and how many you have answered fully right at least once."""
    out = {}
    for q in items:
        lec = out.setdefault(q["k"], {})
        t = lec.setdefault(q["s"], {"total": 0, "right": 0})
        t["total"] += 1
        t["right"] += 1 if qstate.get(q["id"], {}).get("right") else 0
    total = sum(t["total"] for lec in out.values() for t in lec.values())
    right = sum(t["right"] for lec in out.values() for t in lec.values())
    lectures = [{"k": k, "topics": [{"s": s, **t} for s, t in sorted(out[k].items())]} for k in sorted(out, key=lecture_key)]
    return {"pct": round(100 * right / total) if total else 0, "lectures": lectures}


def ilo_coverage(items, qstate, ilos):
    """Per learning outcome: questions that test it and how many you have answered fully right at least once."""
    out = [{"n": n, "text": i["text"], "lectures": i.get("lectures", []), "total": 0, "right": 0} for n, i in enumerate(ilos, 1)]
    unlinked = 0
    for q in items:
        n = q.get("ilo")
        if not n or n > len(out):
            unlinked += 1
            continue
        out[n - 1]["total"] += 1
        out[n - 1]["right"] += 1 if qstate.get(q["id"], {}).get("right") else 0
    return {"ilos": out, "unlinked": unlinked}
