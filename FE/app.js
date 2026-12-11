import { api } from "./api.js";
import { renderCards } from "./cards.js";
import { renderQuiz, renderResult } from "./quiz.js";
import { $, $$, ask, bar, esc, level, toast } from "./ui.js";

const NAV = [
  ["overview", "Overview"], ["practice", "Practice"], ["history", "History"], ["weak", "Weak spots"], ["summary", "Course summary"],
  ["material", "Material"], ["notes", "Notes"], ["settings", "Settings"],
];
const SETUP_NAV = [["setup", "Setup"], ["material", "Material"], ["notes", "Notes"]];
const app = $("#app");
// ⌘ on Mac, Ctrl elsewhere
const MAC = /Mac/.test(navigator.platform);
const MOD = MAC ? "⌘" : "Ctrl+";
const mod = (e) => (MAC ? e.metaKey : e.ctrlKey);
let current = { sid: null, title: "", ready: false };
const nav = () => (current.ready ? NAV : SETUP_NAV);

setInterval(() => api.heartbeat().catch(() => {}), 15000);
api.heartbeat().catch(() => {});

window.addEventListener("hashchange", route);
document.addEventListener("keydown", (e) => {
  if (mod(e) && /^[1-9]$/.test(e.key) && current.sid && nav()[+e.key - 1]) {
    e.preventDefault();
    location.hash = `#/s/${current.sid}/${nav()[+e.key - 1][0]}`;
  }
});

async function route() {
  const [, s, sid, view = "overview", ...rest] = location.hash.split("/");
  try {
    if (s === "s" && sid) await sessionView(sid, view, rest.map(decodeURIComponent));
    else if (s === "guide") guide();
    else await home();
  } catch (e) {
    app.innerHTML = `<div class="page"><div class="card"><h2>Something went wrong</h2><p class="muted">${esc(e.message)}</p><button onclick="location.hash='#/'">Home</button></div></div>`;
  }
}

// Home

async function home() {
  current = { sid: null, title: "", ready: false };
  const { sessions, totals: tot } = await api.sessions();
  const lv = tot.level;
  app.innerHTML = `<div class="page home">
    <header class="homehead vhead"><div><h1>Exam Studio</h1><p class="muted">One place for mocks, drills, flashcards and weak spots.</p></div><a class="btnlink" href="#/guide">Guide</a></header>
    ${sessions.length ? `<div class="totals">
      <div class="tstat"><span class="tlabel">Level ${lv.level}</span><b class="gold">${lv.xp} XP</b><div class="xpbar"><div style="width:${Math.min(100, (100 * (lv.xp - lv.from)) / (lv.to - lv.from))}%"></div></div><span class="muted small">${lv.to - lv.xp} XP to level ${lv.level + 1}</span></div>
      <div class="tstat"><span class="tlabel">Streak</span><b>🔥 ${tot.streak}</b><span class="muted small">day${tot.streak === 1 ? "" : "s"} in a row</span></div>
      <div class="tstat"><span class="tlabel">Mocks & drills</span><b>${tot.quizzes}</b><span class="muted small">done</span></div>
      <div class="tstat"><span class="tlabel">Flashcards</span><b>${tot.cards}</b><span class="muted small">answered</span></div>
    </div>` : ""}
    <div class="grid">${sessions.map(sessionCard).join("")}
      <button class="card newcard" id="new"><span class="plus">+</span><span>New session</span><span class="muted small">Choose a course folder</span></button>
    </div>
    <div class="card pathform" id="pathform" hidden><h2>Course folder</h2><p class="muted">The folder with the course material: slides, readings, study guide</p>
      <div class="row"><input id="path" placeholder="${MAC ? "/Users" : "/home"}/…/course" spellcheck="false"><button id="add">Open</button></div><p class="error" id="err"></p></div>
  </div>`;
  $$(".sessioncard").forEach((el) => (el.onclick = (e) => {
    if (e.target.closest("[data-del]")) return deleteSession(el.dataset.id);
    location.hash = `#/s/${el.dataset.id}/overview`;
  }));
  $("#new").onclick = () => {
    if (window.webkit?.messageHandlers?.pickFolder) window.webkit.messageHandlers.pickFolder.postMessage(null);
    else { $("#pathform").hidden = false; $("#path").focus(); }
  };
  $("#add").onclick = () => addSession($("#path").value.trim());
  $("#path").onkeydown = (e) => e.key === "Enter" && addSession($("#path").value.trim());
}

function guide() {
  current = { sid: null, title: "", ready: false };
  app.innerHTML = `<div class="page guide">
    <a class="backlink" href="#/">← Sessions</a>
    <header class="vhead"><div><h1>How Exam Studio works</h1><p class="muted">Point it at a course folder. Claude reads the material and writes your questions and flashcards. The folder is never changed.</p></div></header>

    <div class="card"><h2>1 · Prepare the course folder</h2>
      <p class="muted">Any folder works, but this layout gives the best results. The lecture number at the start of each file name lets Claude connect slides, readings and notes.</p>
      <pre class="tree">my-course/
  info/          study guide, syllabus, course info, exam info
  lectures/      L1-introduction.pdf, L2-networks.pdf, …
  readings/      L3-owasp-top-10.pdf  (number = the lecture it belongs to)
  old-exams/     2025-06-exam.pdf, …
  notes/         your own notes, L1.md, L2.md, …</pre>
      <ul class="tips">
        <li><b>Formats:</b> PDF, Markdown (.md) and text read best. Export PowerPoint slides to PDF.</li>
        <li><b>Study guide or syllabus</b> is where exam date, format, grade limits and learning outcomes are found. Put it in <code>info/</code>.</li>
        <li><b>Old exams:</b> you choose later whether they stay hidden as a real test (benchmark) or guide the question style (source). Questions are never copied from them.</li>
        <li>Teacher files (.pdf, .docx) are checked for hidden text aimed at AI. Anything found is shown to you and ignored.</li>
      </ul></div>

    <div class="card"><h2>2 · Set up a session</h2>
      <ol class="steps">
        <li><b>New session</b> → choose the course folder.</li>
        <li><b>Scan:</b> Claude reads the folder and finds the exam facts and lectures.</li>
        <li><b>Review:</b> fix what's wrong and answer what was missing. Under <b>Material</b> you can change what each file is (slides, reading, old exam…).</li>
        <li><b>Build:</b> Claude writes a question bank and flashcards for every lecture. This takes a few minutes.</li>
      </ol></div>

    <div class="card"><h2>3 · Study</h2>
      <ul class="tips">
        <li><b>Continue</b> on the overview always picks the most useful next step.</li>
        <li><b>Mock</b> = a full exam, <b>drill</b> = short and focused (a few lectures or only weak spots). Unseen questions come first, and nothing repeats until you've seen the whole bank.</li>
        <li><b>Weak spots</b> are topics you lost points on. A topic leaves the list after you get it fully right twice in a row.</li>
        <li><b>Generate more</b> (Practice) adds new questions plus reworded versions of your weak spots, so you learn the fact and not the answer option.</li>
        <li><b>XP</b> comes from mocks, drills and flashcards. Study every day to keep your 🔥 streak.</li>
        <li><b>Notes:</b> write down what teachers hint about the exam. Claude reads them before writing new questions.</li>
      </ul></div>

    <div class="card"><h2>Keyboard</h2>
      <div class="keys2"><span><kbd>1</kbd>–<kbd>9</kbd> answer</span><span><kbd>Enter</kbd> next</span><span><kbd>Esc</kbd> back</span><span><kbd>${MOD}1</kbd>–<kbd>${MOD}8</kbd> sidebar</span><span><kbd>T</kbd>/<kbd>F</kbd> true/false cards</span><span><kbd>M</kbd> mark a card</span></div></div>

    <div class="card"><h2>Already have an <code>exam/</code> folder?</h2>
      <p class="muted">If the course folder has <code>exam/CLAUDE.md</code> with results, mocks and flashcards in the exam-study format, choose <b>Use it</b> during setup and skip the scan. Your old results, questions and cards come along.</p></div>
  </div>`;
}

// Called by the Mac app after the native folder picker.
window.folderPicked = (path) => addSession(path);

async function addSession(path) {
  if (!path) return;
  try {
    const card = await api.addSession(path);
    location.hash = `#/s/${card.id}/${card.ready ? "overview" : "setup"}`;
  } catch (e) {
    if ($("#pathform")) { $("#pathform").hidden = false; $("#err").textContent = e.message; } else toast(e.message);
  }
}

function sessionCard(s) {
  const del = `<button class="del" data-del title="Delete session" aria-label="Delete session"><svg viewBox="0 0 12 12"><path d="M2 2l8 8M10 2l-8 8"/></svg></button>`;
  if (!s.ready) return `<div class="card sessioncard" data-id="${s.id}">${del}<div class="code">SETUP</div><h2>${esc(s.title)}</h2><p class="muted small">${esc(s.path)}</p><p class="muted">${s.stage === "review" ? "Review the facts and build" : s.stage === "building" ? "Building" : "Not scanned yet"}</p></div>`;
  const days = s.daysLeft == null ? "No exam date" : s.daysLeft < 0 ? "Exam done" : s.daysLeft === 0 ? "Exam today" : `${s.daysLeft} days to exam`;
  return `<div class="card sessioncard" data-id="${s.id}">${del}
    <div class="code">${esc(s.code)}</div><h2>${esc(s.title)}</h2>
    <div class="facts"><span>${days}</span><span>${s.predicted ? `Predicted <b>${s.predicted.grade}</b>` : "No mocks yet"}</span><span>🔥 ${s.streak}</span><span>Level ${s.level.level}</span></div></div>`;
}

// Session shell with sidebar

async function sessionView(sid, view, rest = []) {
  if (current.sid !== sid || !$(".shell")) {
    const facts = await api.settings(sid);
    await api.openSession(sid);
    current = { sid, title: facts.title, ready: facts.stage === "ready" };
    app.innerHTML = `<div class="shell"><nav class="side">
      <a class="back" href="#/">← Sessions</a><div class="course">${esc(facts.title || "New session")}</div>
      ${nav().map(([v, label], i) => `<a href="#/s/${sid}/${v}" data-v="${v}"><span>${label}</span><kbd>${MOD}${i + 1}</kbd></a>`).join("")}
      <div id="jobslot"></div><a class="guidelink" href="#/guide">Guide</a></nav><main id="view" class="page"></main></div>`;
    pollJob();
  }
  if (!current.ready && !SETUP_NAV.some(([v]) => v === view)) view = "setup";
  if (current.ready && view === "setup") view = "overview";
  $$(".side a[data-v]").forEach((a) => a.classList.toggle("on", a.dataset.v === view || (view === "quiz" && a.dataset.v === "practice") || (view === "cards" && a.dataset.v === "practice")));
  const root = $("#view");
  root.className = `page view-${view}`;
  const views = { setup, overview, practice, quiz, cards, history, weak, summary, material, notes, settings };
  await (views[view] || overview)(root, sid, rest);
}

// Setup: optional import of exam/, then scan → review facts and answer what's missing → build

const MISSING = {
  examDate: ["When is the exam?", () => `<input type="date" data-f="examDate">`],
  format: ["What kind of questions are on the exam?", () => ["mc:Multiple choice", "written:Written", "mixed:Mixed", "mc:Don't know"].map((o) => `<button class="ghost" data-pick="format" data-val="${o.split(":")[0]}">${o.split(":")[1]}</button>`).join("")],
  gradeLimits: ["Grade 3 / 4 / 5 at what percent?", () => [60, 75, 90].map((g, i) => `<input class="lim" type="number" data-i="${i}" value="${g}">`).join("")],
  language: ["What language is the exam in?", () => `<input data-f="language" placeholder="English">`],
  oldExamUse: ["How do you want to use the old exams?", () => `<button class="ghost" data-pick="oldExamUse" data-val="benchmark">Benchmark: keep them hidden, take them as real tests</button><button class="ghost" data-pick="oldExamUse" data-val="source">Source: follow their topics and style</button>`],
  ilos: ["No learning outcomes (ILOs) were found in the folder. Copy them from the course syllabus (kursplan) or Canvas and paste them here, one per line. Every question is written to test one of them.", () => `<textarea data-f="ilos" rows="5" placeholder="After the course, the student should be able to …"></textarea>`],

};

async function setup(root, sid) {
  const { facts: f, hasExam, files, bank, cards } = await api.setup(sid);
  const { job } = await api.job();
  const running = job && job.session === sid && job.status === "running";
  const flagged = files.filter((x) => x.traps.length);
  const examCard = hasExam && f.stage !== "building" ? `<div class="card banner info"><div><b>This folder has study notes in exam/.</b> <span class="muted">Use them as starting info: exam facts, results, old mocks, flashcards and notes. Nothing in the folder is changed.</span></div><button id="import">Use it</button></div>` : "";
  const trapCard = flagged.length ? `<div class="card warn"><h2>⚠ Hidden text in ${flagged.length} teacher file${flagged.length > 1 ? "s" : ""}</h2><p class="muted small">Possible AI traps. Claude is told to ignore them. Check them yourself before you use the files.</p>
    ${flagged.map((x) => `<div class="trap"><b>${esc(x.path)}</b>${x.traps.map((t) => `<div class="muted small">${esc(t)}</div>`).join("")}</div>`).join("")}</div>` : "";
  let body;
  if (f.stage === "new") {
    body = `<div class="card step"><div class="num">1</div><div><h2>Scan the course folder</h2>
      <p class="muted">Teacher files are checked for hidden AI-trap text. Then Claude reads the folder (read-only) and finds the exam date, format, grade limits, lectures, learning outcomes and what the lecturers emphasise. ${files.length} files found.</p>
      <button id="scan" ${running ? "disabled" : ""}>Scan</button></div></div>`;
  } else {
    const questions = (f.missing || []).filter((m) => MISSING[m]);
    const uncovered = f.ilos.length ? f.lectures.filter((k) => !f.ilos.some((i) => !i.lectures.length || i.lectures.includes(k))) : [];
    body = `${questions.length ? `<div class="card"><h2>Missing info</h2><div class="qcards">${questions.map((m) => `<div class="qcardsmall" data-m="${m}"><div class="qq">${MISSING[m][0]}</div><div class="row">${MISSING[m][1]()}</div>${["examDate", "gradeLimits", "language", "ilos"].includes(m) ? `<div class="row"><button class="ghost small" data-save="${m}">Save</button>${m === "ilos" ? `<button class="link" id="infer" ${running ? "disabled" : ""}>There are none: let Claude work them out from the slides</button>` : ""}</div>` : ""}</div>`).join("")}</div></div>` : ""}
      <div class="card form"><h2>Course facts</h2>
        <div class="two"><label class="field">Title <input id="title" value="${esc(f.title)}"></label><label class="field">Code <input id="code" value="${esc(f.code)}"></label></div>
        <div class="two"><label class="field">Exam date <input id="date" type="date" value="${esc(f.examDate)}"></label><label class="field">Exam language <input id="lang" value="${esc(f.language)}"></label></div>
        <div class="two"><label class="field">Format <select id="format">${["mc", "written", "mixed"].map((x) => `<option ${x === f.format ? "selected" : ""}>${x}</option>`).join("")}</select></label><label class="field">Questions in a mock <input id="size" type="number" min="5" max="150" value="${f.mockSize}"></label></div>
        <label class="field">Grade 3 / 4 / 5 at (%) <span class="row">${f.gradeLimits.map((g, i) => `<input class="flim" type="number" data-i="${i}" value="${g}">`).join("")}</span></label>
        <label class="field">Lectures <input id="lectures" value="${esc(f.lectures.join(", "))}" placeholder="L1, L2, L3"></label>
        ${f.lectures.length ? `<div class="lecinfo">${f.lectures.map((k) => `<div><span class="chip">${esc(k)}</span> ${esc(f.lectureInfo?.[k]?.title || "")} <span class="muted small">${esc((f.slugs?.[k] || []).join(" · "))}</span></div>`).join("")}</div>` : ""}
        <div class="field">Learning outcomes <span class="muted small">Every question and card is written to test one of these.${f.iloSource ? ` From: ${esc(f.iloSource)}` : ""}</span>
          ${f.iloSource.startsWith("assumed") ? `<p class="warnline small">Assumed, not from the teacher. Read them and fix anything that doesn't match the course (Settings after the build).</p>` : ""}
          ${f.ilos.length ? `<div class="ilolist">${f.ilos.map((i, n) => `<div class="ilotext"><b>ILO ${n + 1}</b> ${esc(i.text)} ${(i.lectures.length ? i.lectures : ["all lectures"]).map((k) => `<span class="chip">${esc(k)}</span>`).join(" ")}</div>`).join("")}</div>` : `<p class="bad small">No learning outcomes yet. Add them above before you build.</p>`}
          ${uncovered.length ? `<p class="bad small">No learning outcome covers ${uncovered.map(esc).join(", ")}. Those lectures get no questions tied to an ILO.</p>` : ""}</div>
        ${[f.sources, f.emphasis, f.hints, f.conflicts].some((x) => x?.length) ? `<details class="found"><summary>More that Claude found</summary>${list("Sources of truth (priority order)", f.sources)}${list("Emphasis", f.emphasis)}${list("Teacher hints", f.hints)}${list("Slide vs reading conflicts", f.conflicts)}</details>` : ""}
        <div class="row"><button class="ghost" id="savefacts">Save facts</button><span class="error" id="err"></span><button class="link" id="rescan" ${running ? "disabled" : ""}>Scan again</button></div>
      </div>
      <div class="card step"><div class="num">2</div><div><h2>${f.stage === "building" && !running ? "Resume build" : "Build"}</h2>
        <p class="muted">Claude writes a question bank and flashcards for every lecture, from the material and the facts above. Lectures that already have them are skipped. ${bank} questions and ${cards} cards so far.</p>
        <button id="build" ${running || !f.lectures.length || !f.ilos.length ? "disabled" : ""}>${f.stage === "building" ? "Resume build" : "Build question bank and flashcards"}</button></div></div>`;
  }
  root.innerHTML = `<header class="vhead"><div><h1>Set up ${esc(f.title || "your course")}</h1><p class="muted">Exam Studio keeps its own data. The course folder is only read.</p></div><button class="ghost danger" id="delete">Delete</button></header>${examCard}${trapCard}${body}`;

  const job_ = (kind) => async () => { await saveFacts(true); startJob(sid, kind); };
  if ($("#import")) $("#import").onclick = async () => { await api.importExam(sid); current.sid = null; location.hash = `#/s/${sid}/overview`; };
  if ($("#scan")) $("#scan").onclick = () => startJob(sid, "scan");
  $("#delete").onclick = () => deleteSession(sid);
  if ($("#rescan")) $("#rescan").onclick = () => startJob(sid, "scan");
  if ($("#build")) $("#build").onclick = job_("build");
  if ($("#savefacts")) $("#savefacts").onclick = () => saveFacts(false);
  if ($("#infer")) $("#infer").onclick = async () => { await saveFacts(true); startJob(sid, "infer-ilos"); };
  $$("[data-pick]", root).forEach((b) => (b.onclick = () => answer({ [b.dataset.pick]: b.dataset.val })));
  $$("[data-save]", root).forEach((b) => (b.onclick = () => {
    const card = b.closest(".qcardsmall"), m = b.dataset.save;
    if (m === "gradeLimits") return answer({ gradeLimits: $$(".lim", card).map((i) => +i.value) });
    if (m === "ilos") return answer({ ilos: $("textarea", card).value.split("\n") });
    answer({ [m]: $(`[data-f="${m}"]`, card).value });
  }));

  async function answer(data) {
    try { await api.saveSettings(sid, data); setup(root, sid); } catch (e) { toast(e.message); }
  }

  async function saveFacts(quiet) {
    if (!$("#savefacts")) return;
    try {
      await api.saveSettings(sid, {
        title: $("#title").value, code: $("#code").value, examDate: $("#date").value, language: $("#lang").value,
        format: $("#format").value, mockSize: +$("#size").value, gradeLimits: $$(".flim", root).map((i) => +i.value),
        lectures: $("#lectures").value.split(/[\s,]+/).filter(Boolean),
      });
      $("#err").textContent = "";
      if (!quiet) { toast("Saved"); setup(root, sid); }
    } catch (e) { $("#err").textContent = e.message; throw e; }
  }
}

const list = (title, items) => (items?.length ? `<div class="factlist"><div class="lbl2">${title}</div><ul>${items.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>` : "");

async function overview(root, sid) {
  const o = await api.overview(sid);
  const f = o.facts;
  const limits = f.gradeLimits;
  const days = o.daysLeft == null ? null : Math.max(0, o.daysLeft);
  const when = days == null ? "No exam date set" : days === 0 ? "Exam today" : `Exam in ${days} day${days === 1 ? "" : "s"} · ${esc(f.examDate)}`;
  root.innerHTML = `
    <header class="vhead"><div><h1>${esc(f.title)}</h1><p class="muted">${when}</p></div>${hud(o)}</header>
    <div class="hero2">
      <div class="card continue" id="continue" role="button" tabindex="0"><span class="lbl">Continue</span><span class="t">${esc(o.next.label)}</span><span class="muted">${esc(o.next.detail)}</span>
        ${o.next.action === "resume" ? `<button class="link" id="discard">Discard ${esc(o.current.name)}</button>` : ""}</div>
      <div class="card stat"><div class="big ${o.predicted ? level(o.predicted.pct, limits) : ""}">${o.predicted ? o.predicted.grade : "–"}</div>
        <div class="muted small">${o.predicted ? `Predicted grade<br>${o.predicted.pct} % in your last ${o.predicted.from} mock${o.predicted.from > 1 ? "s" : ""}` : "Predicted grade<br>after your first mock"}</div></div>
    </div>
    ${!f.ilos.length ? `<div class="card banner"><div><b>No learning outcomes.</b> <span class="muted">New questions can't be tied to what the exam tests. Paste them from the course syllabus or Canvas, or let Claude work them out from the slides.</span></div><div class="row"><a class="btnlink" href="#/s/${sid}/settings">Add them</a><button class="ghost" id="inferilos">Work them out</button></div></div>` : ""}
    ${o.bank.low ? `<div class="card banner"><div><b>You've used ${o.bank.usedPct} % of the question bank.</b> <span class="muted">Generate more so mocks don't repeat.</span></div><button id="more">Generate more</button></div>` : ""}
    <div class="ovgrid two">
      <div class="card"><h2>Your lectures</h2><div class="bars">${o.mastery.map((m) => `<div class="lrow"><span>${esc(m.k)}</span>${bar(m.pct, m.pct == null ? "" : level(m.pct, limits))}<span class="n">${m.pct == null ? "–" : m.pct + " %"}</span></div>`).join("")}</div></div>
      <div class="card"><div class="cardhead"><h2>Fix these next</h2>${o.weakCount > 3 ? `<a href="#/s/${sid}/weak">All ${o.weakCount} →</a>` : ""}</div>
        ${o.weak.length ? `<div class="weaklist">${o.weak.slice(0, 3).map((w) => `<div class="wrow"><span class="chip">${esc(w.k)}</span><span>${esc(w.s)}</span><span class="bad">−${w.lost}p</span></div>`).join("")}</div>` : `<p class="muted">Nothing yet. A mock shows what to fix.</p>`}</div>
    </div>
    ${o.trend.length ? `<div class="card"><div class="cardhead"><h2>Results</h2><a href="#/s/${sid}/history">History →</a></div>${trendChart(o.trend, limits)}</div>` : ""}`;
  $("#continue").onclick = (e) => { if (!e.target.closest("#discard")) doNext(sid, o.next.action); };
  $("#continue").onkeydown = (e) => e.key === "Enter" && doNext(sid, o.next.action);
  if ($("#discard")) $("#discard").onclick = async () => {
    if (!(await ask(`Discard ${o.current.name}? Questions you didn't answer count as unseen again.`, { ok: "Discard", danger: true }))) return;
    await api.discard(sid);
    overview(root, sid);
  };
  if ($("#more")) $("#more").onclick = () => startJob(sid, "bank-more");
  if ($("#inferilos")) $("#inferilos").onclick = () => startJob(sid, "infer-ilos");
}

const hud = (o) => `<div class="hud" title="XP comes from everything you do in this course: mocks, drills and flashcards"><span class="pill gold">Level ${o.level.level}</span><span class="pill">${o.level.xp} XP</span><span class="pill ${o.streak >= 3 ? "hot" : ""}">🔥 ${o.streak} day${o.streak === 1 ? "" : "s"}</span></div>`;

async function doNext(sid, action) {
  if (action === "resume") location.hash = `#/s/${sid}/quiz`;
  else if (action === "cards") location.hash = `#/s/${sid}/cards`;
  else if (action === "weak-drill") await startQuiz(sid, { kind: "drill", size: 20, weakOnly: true });
  else await startQuiz(sid, { kind: "mock" });
}

async function startQuiz(sid, opts) {
  try {
    await api.newQuiz(sid, opts);
    location.hash = `#/s/${sid}/quiz`;
  } catch (e) { toast(e.message); }
}

function trendChart(trend, limits) {
  if (!trend.length) return `<p class="muted">No results yet.</p>`;
  const W = 900, H = 220, P = 28;
  const low = Math.max(0, Math.min(limits[0], ...trend.map((r) => r.percent)) - 10);
  const x = (i) => P + (trend.length === 1 ? (W - 2 * P) / 2 : (i * (W - 2 * P)) / (trend.length - 1));
  const y = (pct) => H - P - ((pct - low) / (100 - low)) * (H - 2 * P);
  const line = trend.map((r, i) => `${i ? "L" : "M"}${x(i)},${y(r.percent)}`).join(" ");
  const guides = limits.map((l, i) => `<line x1="${P}" x2="${W - P}" y1="${y(l)}" y2="${y(l)}" class="guide"/><text x="${W - P + 4}" y="${y(l) + 4}" class="glabel">${i + 3}</text>`).join("");
  const dots = trend.map((r, i) => `<circle cx="${x(i)}" cy="${y(r.percent)}" r="4.5" class="pt ${r.type}"><title>${esc(r.exam)} ${r.date}: ${r.percent} % (${r.grade})</title></circle>`).join("");
  const labels = trend.map((r, i) => `<text x="${x(i)}" y="${H - 6}" class="xlabel">${esc(r.exam.replace(/^(mock|drill)-/, (m, k) => k[0].toUpperCase()))}</text>`).join("");
  return `<svg class="trend" viewBox="0 0 ${W} ${H}" role="img" aria-label="Grade trend">${guides}<path d="${line}" class="tline"/>${dots}${labels}</svg>`;
}

async function practice(root, sid) {
  const [o, q] = await Promise.all([api.overview(sid), api.quiz(sid)]);
  const f = o.facts;
  const lectures = f.lectures || [];
  root.innerHTML = `<header class="vhead"><div><h1>Practice</h1><p class="muted">Unseen questions come first. Nothing repeats until you've seen them all.</p></div>${hud(o)}</header>
    ${q.quiz ? `<div class="card banner"><div><b>${esc(q.quiz.name)} is not finished.</b> <span class="muted">${Object.keys(q.quiz.answers).length} of ${q.quiz.ids.length} answered</span></div><button id="resume">Resume</button></div>` : ""}
    <div class="ovgrid three">
      <div class="card tile"><h2>Mock</h2><p class="muted">Like the real exam, all lectures.</p>
        <label class="field">Questions <input type="number" id="msize" min="5" max="150" value="${f.mockSize}"></label>
        <button id="mock">Start mock</button></div>
      <div class="card tile"><h2>Drill</h2><p class="muted">Short and focused.</p>
        <label class="field">Questions <input type="number" id="dsize" min="5" max="60" value="20"></label>
        <label class="switch"><input type="checkbox" id="weakonly" ${o.weakCount ? "checked" : ""}> Only weak spots</label>
        <button id="drill">Start drill</button></div>
      <div class="card tile"><h2>Flashcards</h2><p class="muted">${o.cards.total} cards${o.cards.wrong ? ` · ${o.cards.wrong} to fix` : ""}.</p>
        <button id="cards" ${o.cards.total ? "" : "disabled"}>Open flashcards</button></div>
    </div>
    <div class="card"><h2>Lectures</h2><p class="muted small">For drills and for writing new questions or cards. None picked = all.</p>
      <div class="chips" id="lecs">${lectures.map((k) => `<button class="chipbtn" data-k="${esc(k)}">${esc(k)}</button>`).join("")}</div></div>
    <div class="card"><div class="cardhead"><h2>Question bank</h2><span class="muted">${o.bank.total} questions · ${o.bank.unseen} unseen · ${o.bank.usedPct} % used</span></div>
      ${bar(o.bank.usedPct, o.bank.low ? "bad" : "")}
      <p class="muted small">Claude writes new questions for the picked lectures (or all), plus reworded versions of your weak spots. It only reads the course folder.</p>
      <div class="row"><button class="ghost" id="more">Generate more questions</button><button class="ghost" id="morecards">Generate more flashcards</button>${o.cards.unchecked ? `<button class="ghost" id="checkcards">Check ${o.cards.unchecked} flashcards against ILOs</button>` : ""}</div></div>`;
  const picked = () => $$("#lecs .on").map((b) => b.dataset.k);
  $$("#lecs .chipbtn").forEach((b) => (b.onclick = () => b.classList.toggle("on")));
  const confirmReplace = async () => !q.quiz || ask(`${q.quiz.name} is not finished. Discard it and start a new one?`, { ok: "Start new", danger: true });
  $("#mock").onclick = async () => (await confirmReplace()) && startQuiz(sid, { kind: "mock", size: +$("#msize").value });
  $("#drill").onclick = async () => (await confirmReplace()) && startQuiz(sid, { kind: "drill", size: +$("#dsize").value, lectures: picked(), weakOnly: $("#weakonly").checked });
  $("#cards").onclick = () => (location.hash = `#/s/${sid}/cards`);
  $("#more").onclick = () => startJob(sid, "bank-more", picked());
  $("#morecards").onclick = () => startJob(sid, "deck-more", picked());
  if ($("#checkcards")) $("#checkcards").onclick = async () => (await ask("Claude checks the flashcards of the picked lectures (or all) against their learning outcomes, deletes the ones that don't test one, and writes new ones to fill up.", { ok: "Check flashcards", danger: true })) && startJob(sid, "deck-check", picked());
  if ($("#resume")) $("#resume").onclick = () => (location.hash = `#/s/${sid}/quiz`);
}

async function quiz(root, sid) {
  const { quiz: q } = await api.quiz(sid);
  if (!q) return (location.hash = `#/s/${sid}/practice`);
  renderQuiz(root, sid, q, () => (location.hash = `#/s/${sid}/practice`));
}

async function cards(root, sid) {
  renderCards(root, sid, await api.deck(sid));
}

async function history(root, sid, [name, date] = []) {
  if (name && date) return renderResult(root, sid, await api.historyItem(sid, name, date));
  const { items, limits } = await api.history(sid);
  root.innerHTML = `<header class="vhead"><div><h1>History</h1><p class="muted">Every mock and drill you've done. Open one to see the questions.</p></div></header>
    <div class="card">${items.length ? `<div class="hist">${items.map((r) => `<a class="hrow" href="#/s/${sid}/history/${encodeURIComponent(r.exam)}/${r.date}">
        <span class="muted">${esc(r.date)}</span><span><b>${esc(r.exam)}</b> <span class="chip">${esc(r.type)}</span></span>
        <span class="n">${r.score}/${r.max}</span>${bar(r.percent, level(r.percent, limits))}<span class="gradebadge small ${level(r.percent, limits)}">${esc(r.grade)}</span></a>`).join("")}</div>`
      : `<p class="muted">Nothing yet. Your mocks and drills show up here.</p>`}</div>`;
}

async function weak(root, sid) {
  const [{ weak: list }, cov] = await Promise.all([api.weak(sid), api.coverage(sid)]);
  root.innerHTML = `<header class="vhead"><div><h1>Weak spots</h1><p class="muted">Topics that lost points. A topic leaves the list after two full scores in a row.</p></div>
      ${list.length ? `<button id="drill">Drill weak spots</button>` : ""}</header>
    <div class="card">${list.length ? `<div class="weaklist">${list.map((w) => `<div class="wrow"><span class="chip">${esc(w.k)}</span><span>${esc(w.s)}</span><span class="muted small">${w.questions} in bank · ${w.run ? "1 right in a row" : "not fixed yet"}</span><span class="bad">−${w.lost}p</span></div>`).join("")}</div>` : `<p class="muted">Nothing here. Take a mock.</p>`}</div>
    ${cov.ilos.length ? `<div class="card"><div class="cardhead"><h2>Learning outcomes</h2><span class="muted">What the exam tests</span></div>
      <div class="ilolist">${cov.ilos.map((i) => `<div class="ilo"><div class="ilotext"><b>ILO ${i.n}</b> ${esc(i.text)}</div>
        <div class="ilostat">${bar(i.total ? (100 * i.right) / i.total : 0, i.total && i.right === i.total ? "ok" : i.right ? "part" : "")}<span class="muted small">${i.right} of ${i.total} questions right</span></div></div>`).join("")}</div>
      ${cov.unlinked ? `<p class="muted small">${cov.unlinked} questions are not linked to an ILO (imported or written before ILOs were known).</p>` : ""}</div>` : ""}
    <div class="card"><div class="cardhead"><h2>Coverage</h2><span class="muted">${cov.pct} % of the bank answered right at least once</span></div>
      <div class="covmap">${cov.lectures.map((l) => `<div class="covlec"><div class="covk">${esc(l.k)}</div><div class="covtopics">${l.topics.map((t) => `<div class="covt" title="${esc(t.s)}: ${t.right} of ${t.total} right"><span>${esc(t.s)}</span>${bar((100 * t.right) / t.total, t.right === t.total ? "ok" : t.right ? "part" : "")}</div>`).join("")}</div></div>`).join("")}</div></div>`;
  if ($("#drill")) $("#drill").onclick = () => startQuiz(sid, { kind: "drill", size: 20, weakOnly: true });
}

async function summary(root, sid) {
  const res = await fetch(`/api/s/${sid}/summary`).catch(() => null);
  if (!res?.ok) {
    root.innerHTML = `<div class="card empty"><h2>No course summary yet</h2><p class="muted">Exam Studio shows exam/slide-summary.html from the course folder when there is one.</p></div>`;
    return;
  }
  root.innerHTML = `<iframe class="summary" src="/api/s/${sid}/summary" title="Course summary"></iframe>`;
  rememberScroll(root, $("iframe.summary", root), `summary-scroll-${sid}`);
}

// Opens the summary where you stopped reading last time.
// The notice lives inside the view, so it goes away as soon as you leave the Summary tab.
function rememberScroll(root, frame, key) {
  frame.addEventListener("load", () => {
    const win = frame.contentWindow;
    const saved = +localStorage.getItem(key) || 0;
    if (saved) {
      win.scrollTo(0, saved);
      root.insertAdjacentHTML("beforeend", `<div class="toast" id="resumed">Back where you stopped reading</div>`);
      const note = $("#resumed", root);
      requestAnimationFrame(() => note.classList.add("show"));
      setTimeout(() => { note.classList.remove("show"); setTimeout(() => note.remove(), 400); }, 2600);
    }
    let timer = null;
    win.addEventListener("scroll", () => {
      clearTimeout(timer);
      timer = setTimeout(() => localStorage.setItem(key, String(Math.round(win.scrollY))), 300);
    });
  });
}

async function material(root, sid) {
  const { files, roles } = await api.material(sid);
  root.innerHTML = `<header class="vhead"><div><h1>Material</h1><p class="muted">${files.length} files. Roles decide what Claude treats as slides, readings or old exams.</p></div></header>
    <div class="card"><table class="files"><thead><tr><th>File</th><th>Role</th></tr></thead><tbody>
    ${files.map((f) => `<tr><td>${esc(f.path)}${f.traps.length ? `<div class="bad small" title="${esc(f.traps.join("\n"))}">⚠ hidden text: ${esc(f.traps[0])}</div>` : ""}</td><td><select data-path="${esc(f.path)}">${roles.map((r) => `<option ${r === f.role ? "selected" : ""}>${r}</option>`).join("")}</select></td></tr>`).join("")}
    </tbody></table></div>`;
  $$("select[data-path]", root).forEach((s) => (s.onchange = () => api.setRole(sid, s.dataset.path, s.value).then(() => toast("Saved")).catch((e) => toast(e.message))));
}

async function notes(root, sid) {
  const { text } = await api.notes(sid);
  root.innerHTML = `<header class="vhead"><div><h1>Notes</h1><p class="muted">Hints from teachers, what to focus on. Claude reads them before writing questions and cards.</p></div><span class="muted" id="state"></span></header>
    <textarea class="notes" id="notes" spellcheck="true"></textarea>`;
  const area = $("#notes");
  area.value = text;
  let timer = null;
  const save = () => api.saveNotes(sid, area.value).then(() => ($("#state").textContent = "Saved")).catch((e) => toast(e.message));
  area.oninput = () => { $("#state").textContent = "…"; clearTimeout(timer); timer = setTimeout(save, 800); };
  area.onkeydown = (e) => { if (mod(e) && e.key === "s") { e.preventDefault(); clearTimeout(timer); save(); } };
}

async function settings(root, sid) {
  const { facts: f, hasExam } = await api.setup(sid);
  const lectures = f.lectures || [];
  root.innerHTML = `<header class="vhead"><div><h1>Settings</h1><p class="muted">Stored in Exam Studio's own data, not in the course folder.</p></div></header>
    <div class="card form">
      <label class="field">Title <input id="title" value="${esc(f.title)}"></label>
      <label class="field">Exam date <input id="date" type="date" value="${esc(f.examDate)}"></label>
      <label class="field">Exam language <input id="lang" value="${esc(f.language)}"></label>
      <label class="field">Grade 3 / 4 / 5 at (%) <span class="row">${f.gradeLimits.map((g, i) => `<input class="lim" type="number" data-i="${i}" value="${g}">`).join("")}</span></label>
      <label class="field">Mock size <input id="size" type="number" min="5" max="150" value="${f.mockSize}"></label>
      <label class="field">Learning outcomes, one per line <span class="muted small">Copied from the course syllabus or Canvas.${f.iloSource ? ` From: ${esc(f.iloSource)}` : ""}</span>${f.iloSource.startsWith("assumed") ? `<span class="warnline small">Assumed by Claude, not from the teacher.</span>` : ""}
        <textarea id="ilos" rows="6">${esc(f.ilos.map((i) => i.text).join("\n"))}</textarea></label>
      <div class="field">Questions per lecture in a mock <span class="muted small">(empty = proportional to the bank)</span>
        <div class="weights">${lectures.map((k) => `<label>${esc(k)} <input type="number" min="0" data-k="${esc(k)}" value="${f.weighting?.[k] ?? ""}"></label>`).join("")}</div></div>
      <div class="row"><button id="save">Save</button><span class="error" id="err"></span></div>
    </div>
    <div class="card"><h2>Data</h2>${hasExam ? `<p class="muted small">The course folder has an exam/ folder from the study skills. Import it as extra info: facts, new results, old mocks and flashcards. Your own questions, cards, XP and history stay.</p>` : ""}
      <div class="row">${hasExam ? `<button class="ghost" id="reimport">Import from exam/</button>` : ""}<button class="ghost danger" id="remove">Delete session</button></div></div>
    <div class="card"><h2>Progress from old flashcards</h2>
      <p class="muted small">For flashcard pages in the exam/ format (flashcards.html + cards.js), progress is saved in the browser you used. Open that page, open the browser console, run <code>copy(localStorage.getItem("cards:" + DECK))</code> and paste here. Can be done once.</p>
      <textarea id="oldcards" rows="3" placeholder='{"cards": {...}, "xp": 120, "best": 7}'></textarea>
      <div class="row"><button class="ghost" id="importcards">Import progress</button></div></div>`;
  $("#save").onclick = async () => {
    const weighting = Object.fromEntries($$("[data-k]", root).filter((i) => i.value !== "").map((i) => [i.dataset.k, +i.value]));
    try {
      await api.saveSettings(sid, { title: $("#title").value, examDate: $("#date").value, language: $("#lang").value,
        gradeLimits: $$(".lim", root).map((i) => +i.value), mockSize: +$("#size").value, weighting, ilos: $("#ilos").value.split("\n") });
      $("#err").textContent = "";
      toast("Saved");
    } catch (e) { $("#err").textContent = e.message; }
  };
  if ($("#reimport")) $("#reimport").onclick = async () => { try { await api.importExam(sid); toast("Imported"); current.sid = null; route(); } catch (e) { toast(e.message); } };
  $("#remove").onclick = () => deleteSession(sid);
  $("#importcards").onclick = async () => {
    try {
      const r = await api.importCardProgress(sid, $("#oldcards").value.trim());
      toast(`Imported progress for ${r.cards} cards, +${r.xp} XP`);
      $("#oldcards").value = "";
    } catch (e) { toast(e.message); }
  };
}

async function deleteSession(sid) {
  if (!(await ask("Are you sure? This deletes the session and all its progress in Exam Studio. The course folder is not touched.", { ok: "Delete", danger: true }))) return;
  try {
    await api.removeSession(sid);
    if (location.hash === "#/" || !location.hash) route(); else location.hash = "#/";
  } catch (e) { toast(e.message); }
}

// Claude jobs

const JOB_NAMES = { scan: "Scanning course", build: "Building course", "bank-more": "New questions", "deck-more": "New flashcards", "deck-check": "Checking flashcards", "infer-ilos": "Learning outcomes" };

async function startJob(sid, kind, lectures = []) {
  try {
    await api.startJob(sid, kind, lectures);
    pollJob(true);
    if (location.hash.endsWith("/setup")) route();
  } catch (e) { toast(e.message); }
}

let polling = false;
// started: we just started a job, so refresh when it ends even if it ends before the first poll.
async function pollJob(started = false) {
  if (polling) return;
  polling = true;
  let seenRunning = started;
  try {
    for (;;) {
      const { job } = await api.job();
      const slot = $("#jobslot");
      if (!slot) break;
      slot.innerHTML = job && (job.status === "running" || Date.now() / 1000 - job.started < 3600)
        ? `<div class="job ${job.status}"><div class="jt">${JOB_NAMES[job.kind] || esc(job.kind)} · ${job.status}</div><div class="muted small">${esc(job.message)}</div>${job.status === "running" ? `${bar(job.progress)}<button class="link" id="cancel">Cancel</button>` : `<button class="link" id="dismiss">Dismiss</button>`}</div>`
        : "";
      if ($("#cancel")) $("#cancel").onclick = () => api.cancelJob();
      if ($("#dismiss")) $("#dismiss").onclick = () => (slot.innerHTML = "");
      if (!job || job.status !== "running") {
        if (seenRunning && job) refreshAfterJob(job);
        break;
      }
      seenRunning = true;
      await new Promise((r) => setTimeout(r, 2000));
    }
  } finally { polling = false; }
}

// After a job, show what it made. A quiz in progress is never interrupted.
function refreshAfterJob(job) {
  if (job.status === "failed") toast(`${JOB_NAMES[job.kind] || job.kind} failed: ${job.message}`);
  else if (job.status === "done") toast(job.message);
  const view = location.hash.split("/")[3] || "overview";
  if (job.session === current.sid && ["setup", "overview", "practice", "cards"].includes(view)) {
    current.sid = null;
    route();
  }
}

route();
