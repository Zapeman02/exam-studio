// In-app mock/drill: a port of the exam-mock engine (single, multiple, matching, ADHD mode, blocks of 10).
import { api } from "./api.js";
import { $, $$, ask, bar, esc, level, safe, seeded, shuffled, toast } from "./ui.js";

const ADHD_KEY = "studio-adhd";
const maxOf = (q) => (q.t === "s" ? 1 : q.t === "m" ? q.pick : q.items.length);
const answered = (q, a) => (q.t === "s" ? a != null : q.t === "m" ? !!a?.length : !!a && a.every((v) => v != null));

export function renderQuiz(root, sid, quiz, onExit) {
  const answers = { ...quiz.answers };
  const qs = quiz.questions;
  let idx = Math.max(0, qs.findIndex((q) => !answered(q, answers[q.id])));
  let adhd = localStorage.getItem(ADHD_KEY) === "1";
  let saveTimer = null;
  let match = null;
  const orders = Object.fromEntries(qs.map((q) => [q.id, shuffled(q.o.length, seeded(quiz.name + q.id))]));

  const save = () => {
    clearTimeout(saveTimer);
    saveTimer = setTimeout(() => api.saveAnswers(sid, answers).catch((e) => toast(e.message)), 250);
  };

  function draw() {
    const q = qs[idx];
    const alt = (adhd && q.adhd) || {};
    const a = answers[q.id];
    const done = qs.filter((x) => answered(x, answers[x.id])).length;
    const block = adhd ? `<div class="blocklabel">Block ${Math.floor(idx / 10) + 1} · questions ${Math.floor(idx / 10) * 10 + 1}–${Math.min(Math.floor(idx / 10) * 10 + 10, qs.length)}</div>` : "";
    let body = "";
    if (q.t === "x") {
      body = `<span class="hint">Drag from the dot, or click left then right · keys: 1–9 left, then 1–9 right</span>
        <div class="match"><svg class="wires"></svg>
          <div class="col">${q.items.map((it, i) => `<button type="button" class="lt" data-i="${i}"><span class="t">${safe(it)}</span><span class="mdot"></span></button>`).join("")}</div>
          <div class="col">${orders[q.id].map((j) => `<button type="button" class="rt" data-j="${j}"><span class="mdot"></span><span class="t">${safe(q.o[j])}</span></button>`).join("")}</div>
        </div>`;
    } else {
      body = `${q.t === "m" ? `<span class="hint">Pick ${q.pick} · wrong picks cost points</span>` : ""}<div class="opts">${orders[q.id].map((j, n) => {
        const on = q.t === "s" ? a === j : (a || []).includes(j);
        return `<button class="opt ${on ? "on" : ""} ${q.t === "m" ? "multi" : ""}" data-j="${j}"><span class="key">${n + 1}</span><span class="t">${safe(q.o[j])}</span></button>`;
      }).join("")}</div>`;
    }
    root.innerHTML = `<div class="quiz">
      <div class="qhead">
        <div><h1>${esc(quiz.name)}</h1><div class="muted">${quiz.kind === "drill" ? "Drill" : "Mock"} · ${qs.length} questions · ${done} answered</div></div>
        <div class="row"><label class="switch"><input type="checkbox" id="adhd" ${adhd ? "checked" : ""}> ADHD mode</label><button class="ghost" id="discard">Discard</button></div>
      </div>
      <div class="dots">${qs.map((x, n) => `<button class="dot ${n === idx ? "cur" : ""} ${answered(x, answers[x.id]) ? "done" : ""}" data-n="${n}" title="Question ${n + 1}">${n + 1}</button>`).join("")}</div>
      ${block}
      <section class="qcard">
        <div class="meta"><span class="num">${idx + 1}</span><span>${safe(q.h || "")}</span><span class="chip">${esc(q.k)}</span><span class="chip">${maxOf(q)}p</span></div>
        <p class="qtext">${safe(alt.q || q.q)}</p>
        ${body}
      </section>
      <div class="qnav">
        <button class="ghost" id="prev" ${idx === 0 ? "disabled" : ""}>← Prev</button>
        <span class="muted keys">1–9 answer · Enter next · Esc back</span>
        ${idx < qs.length - 1 ? `<button id="next">Next →</button>` : ""}
        <button id="grade" class="${idx < qs.length - 1 ? "ghost" : ""}">Grade</button>
      </div>
    </div>`;
    $$(".opt", root).forEach((b) => b.addEventListener("click", () => pick(+b.dataset.j)));
    match = q.t === "x" ? matching(q) : null;
    $$(".dot", root).forEach((b) => b.addEventListener("click", () => go(+b.dataset.n)));
    $("#prev", root).onclick = () => go(idx - 1);
    if ($("#next", root)) $("#next", root).onclick = () => go(idx + 1);
    $("#grade", root).onclick = grade;
    $("#discard", root).onclick = async () => {
      if (!(await ask("Discard this quiz? Your answers are lost and nothing is logged.", { ok: "Discard", danger: true }))) return;
      await api.discard(sid);
      onExit();
    };
    $("#adhd", root).onchange = (e) => { adhd = e.target.checked; localStorage.setItem(ADHD_KEY, adhd ? "1" : "0"); draw(); };
  }

  // Matching with wires, like the exam-mock engine: drag from a left dot to a right item, or click left then right.
  function matching(q) {
    const box = $(".match", root);
    const lt = (i) => $(`.lt[data-i="${i}"]`, box), rt = (j) => $(`.rt[data-j="${j}"]`, box);
    const links = () => answers[q.id] || q.items.map(() => null);
    let active = null, drag = null, suppress = false;

    function link(i, j) {
      const cur = [...links()];
      cur[i] = cur[i] === j ? null : j;
      if (cur.every((v) => v == null)) delete answers[q.id];
      else answers[q.id] = cur;
      active = null;
      save();
      refreshCounts();
      wires();
    }

    function wires(temp) {
      const r = box.getBoundingClientRect();
      if (!r.width) return;
      const at = (el) => { const b = $(".mdot", el).getBoundingClientRect(); return { x: b.left + b.width / 2 - r.left, y: b.top + b.height / 2 - r.top }; };
      let svg = "";
      const curve = (a, b, cls) => { const dx = Math.max(24, Math.abs(b.x - a.x) / 2); svg += `<path class="${cls}" d="M${a.x},${a.y} C${a.x + dx},${a.y} ${b.x - dx},${b.y} ${b.x},${b.y}"/>`; };
      const L = links();
      L.forEach((j, i) => j != null && curve(at(lt(i)), at(rt(j)), ""));
      if (temp) curve(at(lt(temp.i)), { x: temp.x - r.left, y: temp.y - r.top }, "temp");
      $(".wires", box).innerHTML = svg;
      const used = new Set(L.filter((v) => v != null));
      $$(".lt", box).forEach((el) => { el.classList.toggle("linked", L[+el.dataset.i] != null); el.classList.toggle("active", active === +el.dataset.i); });
      $$(".rt", box).forEach((el) => el.classList.toggle("linked", used.has(+el.dataset.j)));
      box.classList.toggle("picking", active != null);
    }

    const rtAt = (x, y) => { const el = document.elementFromPoint(x, y)?.closest(".rt"); return el && box.contains(el) ? el : null; };
    const clearHover = () => $$(".rt.hover", box).forEach((el) => el.classList.remove("hover"));
    box.addEventListener("pointerdown", (e) => {
      const el = e.target.closest(".lt");
      if (!el || (e.pointerType !== "mouse" && !e.target.closest(".mdot"))) return;
      e.preventDefault();
      drag = { i: +el.dataset.i, x0: e.clientX, y0: e.clientY, moved: false };
      el.setPointerCapture(e.pointerId);
    });
    box.addEventListener("pointermove", (e) => {
      if (!drag || (!drag.moved && Math.hypot(e.clientX - drag.x0, e.clientY - drag.y0) < 6)) return;
      drag.moved = true;
      wires({ i: drag.i, x: e.clientX, y: e.clientY });
      clearHover();
      rtAt(e.clientX, e.clientY)?.classList.add("hover");
    });
    box.addEventListener("pointerup", (e) => {
      const d = drag;
      drag = null;
      if (!d?.moved) return;
      clearHover();
      const hit = rtAt(e.clientX, e.clientY);
      if (hit) { const cur = links(); if (cur[d.i] === +hit.dataset.j) wires(); else link(d.i, +hit.dataset.j); } else wires();
      suppress = true;
      setTimeout(() => (suppress = false), 0);
    });
    box.addEventListener("pointercancel", () => { drag = null; wires(); });
    box.addEventListener("click", (e) => {
      if (suppress) return;
      const l = e.target.closest(".lt"), r = e.target.closest(".rt");
      if (l) { active = active === +l.dataset.i ? null : +l.dataset.i; wires(); }
      else if (r && active != null) link(active, +r.dataset.j);
    });
    requestAnimationFrame(() => wires());

    return {
      redraw: () => wires(),
      key(n) {
        if (active == null) { if (n < q.items.length) { active = n; wires(); } }
        else if (n < q.o.length) link(active, orders[q.id][n]);
      },
    };
  }

  function refreshCounts() {
    $$(".dot", root).forEach((b) => b.classList.toggle("done", answered(qs[+b.dataset.n], answers[qs[+b.dataset.n].id])));
  }

  function pick(j) {
    const q = qs[idx];
    if (q.t === "s") answers[q.id] = answers[q.id] === j ? null : j;
    else {
      const cur = new Set(answers[q.id] || []);
      cur.has(j) ? cur.delete(j) : cur.add(j);
      answers[q.id] = [...cur].sort((x, y) => x - y);
    }
    if (answers[q.id] == null || (Array.isArray(answers[q.id]) && !answers[q.id].length)) delete answers[q.id];
    save();
    draw();
  }

  const go = (n) => { if (n >= 0 && n < qs.length) { idx = n; draw(); } };

  async function grade() {
    const left = qs.filter((q) => !answered(q, answers[q.id])).length;
    if (left && !(await ask(`${left} questions are unanswered. Grade anyway?`, { ok: "Grade" }))) return;
    clearTimeout(saveTimer);
    await api.saveAnswers(sid, answers);
    const result = await api.grade(sid);
    document.removeEventListener("keydown", onKey);
    renderResult(root, sid, result);
  }

  function onKey(e) {
    if (!document.body.contains(root.firstElementChild) || !root.querySelector(".quiz")) return document.removeEventListener("keydown", onKey);
    if (e.metaKey || e.ctrlKey) return;
    const q = qs[idx];
    if (/^[1-9]$/.test(e.key) && q.t === "x") match.key(+e.key - 1);
    else if (/^[1-9]$/.test(e.key)) {
      const j = orders[q.id][+e.key - 1];
      if (j != null) pick(j);
    } else if (e.key === "Enter" || e.key === "ArrowRight") {
      e.preventDefault();
      idx < qs.length - 1 ? go(idx + 1) : grade();
    } else if (e.key === "ArrowLeft") go(idx - 1);
    else if (e.key === "Escape") onExit();
  }
  function onResize() {
    if (!root.querySelector(".quiz")) return window.removeEventListener("resize", onResize);
    match?.redraw();
  }
  document.addEventListener("keydown", onKey);
  window.addEventListener("resize", onResize);
  draw();
}

// One line per option: what you picked and what was right, marked Correct / Wrong / Missed.
function reviewOptions(q, a, noAnswers) {
  const mark = (st) => (st ? `<span class="rmark ${st}">${{ ok: "✓ Correct", bad: "✗ Wrong", miss: "Missed" }[st]}</span>` : "");
  if (q.t === "x") return `<div class="ropts">${q.items.map((it, i) => {
    const mine = a?.[i], right = q.a[i], st = noAnswers ? "" : mine === right ? "ok" : "bad";
    const pick = noAnswers ? safe(q.o[right]) : mine != null ? safe(q.o[mine]) : "No answer";
    const fix = st === "bad" ? `<div class="rfix">Right: ${safe(q.o[right])}</div>` : "";
    return `<div class="ropt ${st}"><div><b>${safe(it)}</b> → ${pick}${fix}</div>${mark(st)}</div>`;
  }).join("")}</div>`;
  const picked = new Set(q.t === "m" ? a || [] : a == null ? [] : [a]);
  const right = new Set(q.t === "m" ? q.a : [q.a]);
  return `<div class="ropts">${q.o.map((o, j) => {
    const st = noAnswers ? (right.has(j) ? "ok" : "") : picked.has(j) ? (right.has(j) ? "ok" : "bad") : right.has(j) ? "miss" : "";
    return `<div class="ropt ${st}"><div>${safe(o)}</div>${mark(st)}</div>`;
  }).join("")}${!noAnswers && !picked.size ? `<p class="muted small">You didn't answer.</p>` : ""}</div>`;
}

// Result of a quiz just graded, or of one from the history (r.xp is then undefined).
export function renderResult(root, sid, r) {
  const cls = level(r.pct, r.limits);
  const fresh = r.xp != null;
  let onlyLost = fresh;
  const question = (x) => {
    const st = x.p === x.m ? "ok" : x.p > 0 ? "part" : "bad";
    if (!x.q) return `<div class="lost"><div class="meta"><span class="num">${x.n}</span><span class="chip">${esc(x.k)}</span><span>${esc(x.s)}</span><span class="chip ${st}">${x.p}/${x.m}p</span></div><p class="muted small">The question text is not available.</p></div>`;
    return `<div class="lost" data-st="${st}">
      <div class="meta"><span class="num">${x.n}</span><span>${safe(x.q.h || "")}</span><span class="chip">${esc(x.k)}</span><span class="chip ${st}">${x.p}/${x.m}p</span></div>
      <p class="qtext">${safe(x.q.q)}</p>
      ${["s", "m", "x"].includes(x.q.t) ? reviewOptions(x.q, x.answer, r.noAnswers) : ""}
      ${x.q.e ? `<details class="exp"><summary>Why</summary>${safe(x.q.e)}</details>` : ""}</div>`;
  };
  root.innerHTML = `<div class="result">
    ${fresh ? "" : `<a class="backlink" href="#/s/${sid}/history">← History</a>`}
    <div class="card hero">
      <div><div class="big">${r.pct.toFixed(1)} %</div><div class="muted">${r.got} of ${r.max} points · ${esc(r.name)} · ${esc(r.date)}</div>
      ${fresh ? `<div class="gain">+${r.xp} XP · level ${r.level.level}${r.predicted ? ` · predicted grade ${r.predicted.grade}` : ""}</div>` : ""}</div>
      <div class="gradebadge ${cls}">${r.grade}</div>
    </div>
    <div class="card"><h2>Per lecture</h2><div class="bars">${r.byLecture.map((l) => `<div class="lrow"><span>${esc(l.k)}</span>${bar(100 * l.p / l.m, level(100 * l.p / l.m, r.limits))}<span class="n">${l.p}/${l.m}</span></div>`).join("")}</div></div>
    <div class="card"><div class="cardhead"><h2>Questions</h2><div class="seg"><button data-f="lost">Lost points (${r.lost.length})</button><button data-f="all">All (${r.questions.length})</button></div></div>
      ${r.noAnswers ? `<p class="muted small">Imported result: points per question and the right answer, but not what you picked.</p>` : ""}
      <div id="qlist"></div></div>
    ${fresh ? `<div class="row end"><button class="ghost" data-go="overview">Overview</button><button data-go="practice">Practice again</button></div>` : ""}
  </div>`;
  const list = () => {
    const shown = onlyLost ? r.lost : r.questions;
    $("#qlist", root).innerHTML = shown.length ? shown.map(question).join("") : `<p class="muted">Nothing lost. Clean sheet.</p>`;
    $$("[data-f]", root).forEach((b) => b.classList.toggle("on", (b.dataset.f === "lost") === onlyLost));
  };
  $$("[data-f]", root).forEach((b) => (b.onclick = () => { onlyLost = b.dataset.f === "lost"; list(); }));
  list();
  $$("[data-go]", root).forEach((b) => (b.onclick = () => (location.hash = `#/s/${sid}/${b.dataset.go}`)));
  if (r.levelUp) setTimeout(() => toast(`★ Level ${r.level.level}!`), 300);
  if (r.gradeChanged) setTimeout(() => toast(`Predicted grade is now ${r.predicted.grade}`), r.levelUp ? 3000 : 300);
}
