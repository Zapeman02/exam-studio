// Flashcards from deck.json: flip on answer, right/wrong/marked piles, lecture filter, XP and streaks.
import { api } from "./api.js";
import { $, $$, esc, safe, shuffled, toast } from "./ui.js";

const PILES = { all: "All", new: "New", wrong: "Wrong", marked: "Marked", right: "Right" };
const SIZES = [10, 20, 30, 50, 0];

export function renderCards(root, sid, data) {
  const cards = data.cards;
  const st = data.state;
  let lvl = data.level;
  let record = data.bestRun || 0;
  let chosen = new Set(), pile = "all", size = 0;
  let queue = [], pos = 0, answered = false, round;
  const lectures = [...new Set(cards.map((c) => c.k))];

  const inPile = (c, p) => {
    const s = st[c.id] || {};
    return p === "all" || (p === "new" && !s.last) || (p === "wrong" && s.last === "w") || (p === "right" && s.last === "r") || (p === "marked" && s.flag);
  };
  const filtered = (p = pile) => cards.filter((c) => (!chosen.size || chosen.has(c.k)) && inPile(c, p));

  function start() {
    const list = filtered();
    queue = shuffled(list.length).map((i) => list[i]).slice(0, size || undefined);
    pos = 0;
    round = { right: 0, wrong: 0, run: 0, best: 0, xp: 0, requeued: new Set(), recordShown: false };
    frame();
    show();
  }

  function frame() {
    if (!cards.length) {
      root.innerHTML = `<div class="empty card"><h2>No flashcards yet</h2><p class="muted">This course has no deck yet. Generate one under Practice → More cards.</p></div>`;
      return;
    }
    root.innerHTML = `<div class="cardsview">
      <div class="hud"><span class="pill gold" id="lvl"></span><span class="pill" id="xp"></span><span class="pill" id="run"></span><span class="pill" id="record"></span><div class="xpbar"><div id="xpfill"></div></div></div>
      <div class="filters">
        <div class="chips">${["all", ...lectures].map((k) => `<button class="chipbtn ${(k === "all" ? !chosen.size : chosen.has(k)) ? "on" : ""}" data-k="${esc(k)}">${k === "all" ? "All lectures" : esc(k)}</button>`).join("")}</div>
        <div class="seg">${SIZES.map((n) => `<button class="${n === size ? "on" : ""}" data-n="${n}">${n ? `${n} cards` : "All cards"}</button>`).join("")}</div>
        <div class="seg">${Object.entries(PILES).map(([p, label]) => `<button class="${p === pile ? "on" : ""}" data-p="${p}">${label} <span class="n">${filtered(p).length}</span></button>`).join("")}</div>
      </div>
      <div class="cprog"><span id="count"></span><span id="score" class="muted"></span></div>
      <div id="area"></div>
    </div>`;
    $$("[data-k]", root).forEach((b) => (b.onclick = () => {
      const k = b.dataset.k;
      if (k === "all") chosen.clear();
      else chosen.has(k) ? chosen.delete(k) : chosen.add(k);
      start();
    }));
    $$("[data-p]", root).forEach((b) => (b.onclick = () => { pile = b.dataset.p; start(); }));
    $$("[data-n]", root).forEach((b) => (b.onclick = () => { size = +b.dataset.n; start(); }));
    hud();
  }

  function counts() {
    $$("[data-p]", root).forEach((b) => { $(".n", b).textContent = filtered(b.dataset.p).length; });
  }

  function hud() {
    if (!$("#lvl", root)) return;
    $("#lvl", root).textContent = `Level ${lvl.level}`;
    $("#xp", root).textContent = `${lvl.xp} XP`;
    $("#run", root).textContent = `🔥 Streak ${round?.run || 0}`;
    $("#record", root).textContent = `🏆 Best ${record}`;
    $("#run", root).classList.toggle("hot", (round?.run || 0) >= 5);
    $("#xpfill", root).style.width = `${Math.min(100, (100 * (lvl.xp - lvl.from)) / (lvl.to - lvl.from))}%`;
  }

  function show() {
    const area = $("#area", root);
    if (!area) return;
    answered = false;
    $("#count", root).textContent = queue.length ? `${Math.min(pos + 1, queue.length)} / ${queue.length}` : "";
    $("#score", root).textContent = round.right + round.wrong ? `${round.right} ✓  ${round.wrong} ✗` : "";
    if (!queue.length) return (area.innerHTML = `<div class="empty card"><p class="muted">No cards in this pile and lecture.</p></div>`);
    if (pos >= queue.length) return finish(area);
    const c = queue[pos], s = st[c.id] || {};
    const tf = c.o.length === 2 && /^(true|sant)$/i.test(c.o[0]);
    const order = tf ? [0, 1] : shuffled(c.o.length);
    area.innerHTML = `<div class="flip" id="flip"><div class="face front">
        <div class="meta"><span class="chip">${esc(c.k)}</span>${c.t ? `<span class="chip">${esc(c.t)}</span>` : ""}<span class="chip">${s.last ? (s.last === "r" ? "was right" : "was wrong") : "new"}</span><button class="flag ${s.flag ? "on" : ""}" id="flag">⚑ ${s.flag ? "Marked" : "Mark"}</button></div>
        <p class="cq">${safe(c.q)}</p></div><div class="face back" id="back"></div></div>
      <div class="copts ${tf ? "tf" : ""}">${order.map((i, n) => `<button class="opt" data-i="${i}"><span class="key">${tf ? (n ? "F" : "T") : n + 1}</span><span class="t">${safe(c.o[i])}</span></button>`).join("")}</div>
      <div class="qnav"><span class="muted keys">${tf ? "T / F" : `1–${c.o.length}`} answer · M mark · Enter next</span><button id="next" disabled>Next →</button></div>`;
    $$(".copts .opt", area).forEach((b) => (b.onclick = () => answer(c, +b.dataset.i)));
    $("#flag", area).onclick = () => flag(c);
    $("#next", area).onclick = next;
    $("#flip", area).onclick = (e) => { if (answered && !e.target.closest("button")) $("#flip", area).classList.toggle("flipped"); };
  }

  async function answer(c, i) {
    if (answered) return;
    answered = true;
    const ok = i === c.a;
    round.run = ok ? round.run + 1 : 0;
    const res = await api.card(sid, { id: c.id, choice: i, run: round.run });
    st[c.id] = res.state;
    lvl = res.level;
    round.xp += res.gain;
    round[ok ? "right" : "wrong"]++;
    round.best = Math.max(round.best, round.run);
    if (!ok && !round.requeued.has(c.id)) { round.requeued.add(c.id); queue.push(c); }
    const area = $("#area", root);
    $$(".copts .opt", area).forEach((b) => { b.disabled = true; });
    $(`.copts .opt[data-i="${c.a}"]`, area).classList.add("ok");
    if (!ok) $(`.copts .opt[data-i="${i}"]`, area).classList.add("bad");
    $("#back", area).innerHTML = `<div class="verdict ${ok ? "ok" : "bad"}">${ok ? "Right" : "Wrong"}</div><p class="cq small">${safe(c.o[c.a])}</p><div class="exp">${safe(c.e || "")}</div>
      <div class="gain">+${res.gain} XP${ok && round.run > 1 ? ` · streak ${round.run}` : ""}${!ok ? " · comes back later this round" : ""}</div>`;
    $("#flip", area).classList.add("flipped");
    $("#next", area).disabled = false;
    $("#next", area).focus();
    const newRecord = ok && round.run > record;
    if (newRecord) record = round.run;
    const lines = [];
    if (ok && round.run % 10 === 0) lines.push(`🔥 ${round.run} streak!`);
    if (newRecord && !round.recordShown && round.run > 1) { round.recordShown = true; lines.push(`🏆 New record: ${round.run}`); }
    if (lines.length) celebrate(lines);
    if (res.levelUp) toast(`★ Level ${lvl.level}!`);
    hud();
    counts();
  }

  async function flag(c) {
    const res = await api.card(sid, { id: c.id, flag: !(st[c.id] || {}).flag });
    st[c.id] = res.state;
    const b = $("#flag", root);
    b.classList.toggle("on", !!res.state.flag);
    b.textContent = `⚑ ${res.state.flag ? "Marked" : "Mark"}`;
    counts();
  }

  function next() {
    if (!answered) return;
    pos++;
    show();
  }

  function finish(area) {
    const pct = Math.round((100 * round.right) / Math.max(1, round.right + round.wrong));
    area.innerHTML = `<div class="card done"><h2>Round done</h2><div class="stats3"><div><b>${round.right}</b><span>right</span></div><div><b>${round.best}</b><span>best streak</span></div><div><b>+${round.xp}</b><span>XP</span></div></div>
      <p class="muted">${pct >= 90 ? "Outstanding." : pct >= 75 ? "Strong round." : pct >= 60 ? "Passing level. Keep going." : "The wrong pile is where the points are."}</p>
      <div class="row"><button id="again">New round</button>${filtered("wrong").length ? `<button class="ghost" id="wrongpile">Wrong pile (${filtered("wrong").length})</button>` : ""}</div></div>`;
    $("#again", area).onclick = start;
    if ($("#wrongpile", area)) $("#wrongpile", area).onclick = () => { pile = "wrong"; start(); };
  }

  function celebrate(lines) {
    const el = document.createElement("div");
    el.className = "celebrate";
    el.innerHTML = lines.map((l) => `<div>${esc(l)}</div>`).join("");
    document.body.append(el);
    setTimeout(() => el.remove(), 2400);
  }

  function onKey(e) {
    if (!root.querySelector(".cardsview")) return document.removeEventListener("keydown", onKey);
    if (e.metaKey || e.ctrlKey || ["INPUT", "TEXTAREA", "SELECT"].includes(e.target.tagName)) return;
    const c = queue[pos];
    if (!c) return;
    const btns = $$(".copts .opt", root);
    const key = e.key.toLowerCase();
    if (!answered && /^[1-9]$/.test(key) && btns[+key - 1]) btns[+key - 1].click();
    else if (!answered && (key === "t" || key === "f") && $(".copts.tf", root)) btns[key === "t" ? 0 : 1].click();
    else if (key === "m") flag(c);
    else if (key === "enter" && answered) { e.preventDefault(); next(); }
  }
  document.addEventListener("keydown", onKey);
  frame();
  start();
}
