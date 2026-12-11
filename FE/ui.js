export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

export const esc = (text) =>
  String(text ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

// Course text may contain simple markup (<b>, <br>) and entities from the skills' pages. Everything else is escaped.
const ALLOWED = /&lt;(\/?)(b|i|em|strong|br|code|sub|sup)\s*\/?&gt;/gi;
const ENTITY = /&amp;(#\d+|#x[0-9a-f]+|[a-z]+);/gi;
export const safe = (html) => esc(html).replace(ALLOWED, "<$1$2>").replace(ENTITY, "&$1;");

export function toast(text) {
  const el = document.createElement("div");
  el.className = "toast";
  el.textContent = text;
  document.body.append(el);
  requestAnimationFrame(() => el.classList.add("show"));
  setTimeout(() => { el.classList.remove("show"); setTimeout(() => el.remove(), 400); }, 2600);
}

export function seeded(seedText) {
  let h = 1779033703 ^ seedText.length;
  for (const ch of seedText) h = Math.imul(h ^ ch.charCodeAt(0), 3432918353), (h = (h << 13) | (h >>> 19));
  return () => {
    h = Math.imul(h ^ (h >>> 16), 2246822507);
    h = Math.imul(h ^ (h >>> 13), 3266489909);
    return ((h ^= h >>> 16) >>> 0) / 4294967296;
  };
}

export function shuffled(n, rand = Math.random) {
  const order = [...Array(n).keys()];
  for (let i = n - 1; i > 0; i--) {
    const j = Math.floor(rand() * (i + 1));
    [order[i], order[j]] = [order[j], order[i]];
  }
  return order;
}

export const level = (pct, limits) => (pct >= limits[1] ? "ok" : pct >= limits[0] ? "part" : "bad");

export function bar(pct, cls = "") {
  return `<div class="track"><div class="fill ${cls}" style="width:${Math.max(0, Math.min(100, pct ?? 0))}%"></div></div>`;
}

// In-app "Are you sure?" dialog. The Mac app's web view has no native confirm(), so this is used everywhere.
export function ask(text, { ok = "OK", danger = false } = {}) {
  return new Promise((resolve) => {
    const back = document.createElement("div");
    back.className = "modal";
    back.innerHTML = `<div class="dialog" role="dialog" aria-modal="true"><p>${esc(text)}</p>
      <div class="row end"><button class="ghost" data-a="no">Cancel</button><button class="${danger ? "dangerbtn" : ""}" data-a="yes">${esc(ok)}</button></div></div>`;
    const done = (yes) => { document.removeEventListener("keydown", key, true); back.remove(); resolve(yes); };
    const key = (e) => {
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); done(false); }
      else if (e.key === "Enter") { e.preventDefault(); e.stopPropagation(); done(true); }
      else e.stopPropagation();
    };
    back.addEventListener("click", (e) => { if (e.target === back) done(false); else if (e.target.dataset.a) done(e.target.dataset.a === "yes"); });
    document.addEventListener("keydown", key, true);
    document.body.append(back);
    back.querySelector('[data-a="yes"]').focus();
  });
}
