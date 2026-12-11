async function request(method, path, body) {
  const res = await fetch(`/api/${path}`, {
    method,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `${method} ${path}: ${res.status}`);
  return data;
}

const s = (sid, rest) => `s/${sid}/${rest}`;

export const api = {
  heartbeat: () => request("GET", "heartbeat"),
  sessions: () => request("GET", "sessions"),
  addSession: (path) => request("POST", "sessions", { path }),
  removeSession: (sid) => request("DELETE", `s/${sid}`),
  openSession: (sid) => request("POST", s(sid, "open")),
  importExam: (sid) => request("POST", s(sid, "import")),
  setup: (sid) => request("GET", s(sid, "setup")),
  overview: (sid) => request("GET", s(sid, "overview")),
  settings: (sid) => request("GET", s(sid, "settings")),
  saveSettings: (sid, data) => request("PUT", s(sid, "settings"), data),
  quiz: (sid) => request("GET", s(sid, "quiz")),
  newQuiz: (sid, opts) => request("POST", s(sid, "quiz"), opts),
  saveAnswers: (sid, answers) => request("PUT", s(sid, "quiz/answers"), { answers }),
  grade: (sid) => request("POST", s(sid, "quiz/grade")),
  discard: (sid) => request("DELETE", s(sid, "quiz")),
  weak: (sid) => request("GET", s(sid, "weak")),
  history: (sid) => request("GET", s(sid, "history")),
  historyItem: (sid, name, date) => request("GET", s(sid, `history/${name}/${date}`)),
  coverage: (sid) => request("GET", s(sid, "coverage")),
  deck: (sid) => request("GET", s(sid, "deck")),
  card: (sid, data) => request("POST", s(sid, "card"), data),
  importCardProgress: (sid, data) => request("POST", s(sid, "cards/import"), { data }),
  notes: (sid) => request("GET", s(sid, "notes")),
  saveNotes: (sid, text) => request("PUT", s(sid, "notes"), { text }),
  material: (sid) => request("GET", s(sid, "material")),
  setRole: (sid, path, role) => request("PUT", s(sid, "material"), { path, role }),
  startJob: (sid, kind, lectures) => request("POST", s(sid, "jobs"), { kind, lectures }),
  job: () => request("GET", "job"),
  cancelJob: () => request("POST", "job/cancel"),
};
