"use strict";
const REPO = "djgraver/groceries";
const STORES = { coles: "Coles", woolworths: "Woolies" };
const state = { week: "now", view: "compare", q: "", cat: "", freq: "", sort: "saving", special: false };
let DATA = null, HISTORY = {};

const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const money = (n) => (n == null ? "–" : "$" + n.toFixed(2));

$("#editLink").href = `https://github.com/${REPO}/edit/main/items.csv`;
$("#runLink").href = `https://github.com/${REPO}#refreshing-prices`;

// ---------- estimates for next week ----------
// Uses weekly history: {itemKey: {store: {"YYYY-MM-DD": {price, was, special, half}}}}
function estimate(key, store, current, nextWeek) {
  const weeks = (HISTORY[key] || {})[store] || {};
  const dates = Object.keys(weeks).sort();
  const regular = current ? (current.was || current.price) : null;
  const base = { estimate: true, title: current?.title, url: current?.url, unitPrice: null };
  if (dates.length < 3) {
    return { ...base, price: regular, onSpecial: false, reason: "Not enough history yet; showing normal price" };
  }
  // starts of special runs
  const starts = [];
  dates.forEach((d, i) => { if (weeks[d].special && !(i > 0 && weeks[dates[i - 1]].special)) starts.push(d); });
  const wk = (a, b) => Math.round((new Date(b) - new Date(a)) / 6048e5);
  if (starts.length < 2) {
    return { ...base, price: regular, onSpecial: false,
      reason: starts.length ? "Only one special seen so far" : "No specials seen in " + dates.length + " weeks" };
  }
  const gaps = starts.slice(1).map((d, i) => wk(starts[i], d));
  const avg = gaps.reduce((a, b) => a + b, 0) / gaps.length;
  const sinceLast = wk(starts[starts.length - 1], nextWeek);
  const likely = Math.abs(sinceLast - avg) <= 0.5 || (sinceLast > avg && sinceLast - avg < 1.5);
  const specialPrices = dates.filter((d) => weeks[d].special).map((d) => weeks[d].price).filter((p) => p != null);
  const specialPrice = specialPrices.length ? specialPrices[specialPrices.length - 1] : null;
  if (likely && specialPrice != null) {
    return { ...base, price: specialPrice, was: regular > specialPrice ? regular : null, onSpecial: true,
      halfPrice: regular && specialPrice <= regular * 0.51, reason: `On special about every ${avg.toFixed(1)} weeks` };
  }
  return { ...base, price: regular, onSpecial: false, reason: `Specials about every ${avg.toFixed(1)} weeks; next looks ${sinceLast < avg ? "later" : "overdue"}` };
}

// ---------- build rows ----------
function rows() {
  const nextWeek = addDays(DATA.weekStart, 7);
  return DATA.items.map((it) => {
    const r = { it, p: {} };
    for (const s of Object.keys(STORES)) {
      const cur = DATA.stores[s]?.items?.[it.key] || null;
      r.p[s] = state.week === "now" ? cur : estimate(it.key, s, cur, nextWeek);
    }
    const c = r.p.coles?.price, w = r.p.woolworths?.price;
    r.best = c != null && w != null ? (c < w ? "coles" : w < c ? "woolworths" : "tie") : c != null ? "coles" : w != null ? "woolworths" : null;
    r.diff = c != null && w != null ? Math.abs(c - w) : 0;
    r.saving = Math.max(...Object.values(r.p).map((p) => (p?.was && p?.price ? p.was - p.price : 0)), 0);
    r.min = Math.min(...[c, w].filter((x) => x != null), Infinity);
    r.anySpecial = Object.values(r.p).some((p) => p?.onSpecial);
    return r;
  });
}
function addDays(iso, n) { const d = new Date(iso + "T00:00:00"); d.setDate(d.getDate() + n); return d.toISOString().slice(0, 10); }

function filtered() {
  const q = state.q.toLowerCase();
  let list = rows().filter((r) =>
    (!q || (r.it.name + " " + r.it.category).toLowerCase().includes(q)) &&
    (!state.cat || r.it.category === state.cat) &&
    (!state.freq || r.it.frequency === state.freq));
  if (state.special) {
    list = list.filter((r) => state.view === "coles" || state.view === "woolworths" ? r.p[state.view]?.onSpecial : r.anySpecial);
  }
  const by = {
    saving: (a, b) => b.saving - a.saving || b.diff - a.diff,
    diff: (a, b) => b.diff - a.diff,
    name: (a, b) => a.it.name.localeCompare(b.it.name),
    category: (a, b) => a.it.category.localeCompare(b.it.category) || a.it.name.localeCompare(b.it.name),
    price: (a, b) => a.min - b.min,
  }[state.sort];
  return list.sort(by);
}

// ---------- render ----------
function cell(p, isBest) {
  if (!p || p.price == null) return `<td class="none">${p?.reason ? esc(p.reason) : "Not found"}</td>`;
  const badges = [
    p.halfPrice ? `<span class="badge b-half">½ price</span>` : p.onSpecial ? `<span class="badge b-spec">Special</span>` : p.label ? `<span class="badge b-dd" title="Store's long-running low price, not a weekly special">${esc(p.label)}</span>` : "",
    p.estimate ? `<span class="badge b-est" title="${esc(p.reason)}">est.</span>` : "",
  ].join("");
  return `<td class="${isBest ? "best" : ""}">
    <span class="price">${money(p.price)}</span>${p.was ? `<span class="was">${money(p.was)}</span>` : ""}${badges}
    ${p.offer ? `<div class="meta">${esc(p.offer)}</div>` : ""}
    ${p.unitPrice ? `<div class="meta">${esc(p.unitPrice)}</div>` : ""}
    ${p.estimate && p.reason ? `<div class="meta">${esc(p.reason)}</div>` : ""}
    ${p.title ? `<div class="prod"><a href="${esc(p.url)}" target="_blank" rel="noopener">${esc(p.title)}</a></div>` : ""}
  </td>`;
}
function itemCell(it) {
  return `<td><div class="item">${esc(it.name)}</div><div class="meta">${esc(it.category)} · ${esc(it.frequency)}</div></td>`;
}

function renderCompare(list) {
  return `<table><thead><tr><th>Item</th><th class="coles">Coles</th><th class="wool">Woolies</th><th class="hide-sm">Cheaper</th></tr></thead><tbody>
  ${list.map((r) => `<tr>${itemCell(r.it)}${cell(r.p.coles, r.best === "coles")}${cell(r.p.woolworths, r.best === "woolworths")}
    <td class="hide-sm">${r.best && r.best !== "tie" && r.diff > 0 ? `<span class="badge b-best">${STORES[r.best]}</span><div class="meta">saves ${money(r.diff)}</div>` : r.best === "tie" ? "Same" : ""}</td></tr>`).join("")}
  </tbody></table>`;
}

function renderStore(list, s) {
  const items = list.filter((r) => r.p[s]?.price != null);
  const total = items.reduce((a, r) => a + r.p[s].price, 0);
  return `<table><thead><tr><th>Item</th><th class="${s === "coles" ? "coles" : "wool"}">${STORES[s]}</th><th class="hide-sm">vs other store</th></tr></thead><tbody>
  ${items.map((r) => {
    const o = s === "coles" ? "woolworths" : "coles", op = r.p[o]?.price, mine = r.p[s].price;
    const vs = op == null ? "" : mine < op ? `<span class="badge b-best">cheaper by ${money(op - mine)}</span>` : mine > op ? `<span class="meta">${STORES[o]} ${money(op)}</span>` : "Same";
    return `<tr>${itemCell(r.it)}${cell(r.p[s], false)}<td class="hide-sm">${vs}</td></tr>`;
  }).join("")}
  </tbody></table><p class="total">${items.length} items · ${money(total)} for one of each</p>`;
}

function renderSplit(list) {
  const groups = { coles: [], woolworths: [] };
  list.forEach((r) => { if (r.best === "coles" || r.best === "woolworths") groups[r.best].push(r); else if (r.best === "tie") groups.coles.push(r); });
  return Object.entries(groups).map(([s, rs]) => {
    const total = rs.reduce((a, r) => a + r.p[s].price, 0), saved = rs.reduce((a, r) => a + r.diff, 0);
    return `<h2 class="${s === "coles" ? "coles" : "wool"}">Buy at ${STORES[s]} (${rs.length})</h2>
    <table><tbody>${rs.map((r) => `<tr>${itemCell(r.it)}${cell(r.p[s], true)}<td class="hide-sm meta">${r.diff ? `saves ${money(r.diff)} vs ${STORES[s === "coles" ? "woolworths" : "coles"]}` : "same price"}</td></tr>`).join("") || `<tr><td class="none">Nothing</td></tr>`}</tbody></table>
    <p class="total">${money(total)} for one of each · ${money(saved)} cheaper than the other store</p>`;
  }).join("");
}

function render() {
  if (!DATA) return;
  const list = filtered();
  $("#nextNote").hidden = state.week !== "next";
  $("#out").innerHTML = !list.length ? `<p class="none">No items match.</p>` :
    state.view === "compare" ? renderCompare(list) : state.view === "split" ? renderSplit(list) : renderStore(list, state.view);
}

function renderStatus() {
  const fmt = (iso) => iso ? new Date(iso).toLocaleString("en-AU", { weekday: "short", day: "numeric", month: "short", hour: "numeric", minute: "2-digit" }) : "never";
  const wk = (iso) => new Date(iso + "T00:00:00").toLocaleDateString("en-AU", { day: "numeric", month: "short" });
  const parts = [`Specials week ${wk(DATA.weekStart)} – ${wk(DATA.weekEnd)}`];
  for (const [s, label] of Object.entries(STORES)) {
    const st = DATA.stores[s] || {};
    if (st.ok) parts.push(`${label}: updated ${fmt(st.fetchedAt)}`);
    else parts.push(`<span class="err">${label}: ${st.stale ? `couldn't refresh, showing prices from ${fmt(st.fetchedAt)}${st.error ? ` (${esc(st.error.slice(0, 120))})` : ""}` : esc(st.error || "no prices yet")}</span>`);
  }
  $("#status").innerHTML = parts.join(" · ");
}

// ---------- wire up ----------
document.querySelectorAll(".seg").forEach((seg) => seg.addEventListener("click", (e) => {
  const b = e.target.closest("button"); if (!b) return;
  seg.querySelectorAll("button").forEach((x) => x.classList.toggle("on", x === b));
  state[seg.id] = b.dataset.v; save(); render();
}));
for (const id of ["q", "cat", "freq", "sort"]) $("#" + id).addEventListener("input", (e) => { state[id] = e.target.value; save(); render(); });
$("#special").addEventListener("change", (e) => { state.special = e.target.checked; save(); render(); });

function save() { localStorage.setItem("groceries-ui", JSON.stringify({ ...state, q: "" })); }
function restore() {
  try { Object.assign(state, JSON.parse(localStorage.getItem("groceries-ui") || "{}")); } catch {}
  document.querySelectorAll(".seg").forEach((seg) => seg.querySelectorAll("button").forEach((b) => b.classList.toggle("on", b.dataset.v === state[seg.id])));
  $("#freq").value = state.freq; $("#sort").value = state.sort; $("#special").checked = state.special;
}

(async function init() {
  try {
    const bust = "?t=" + Date.now();
    const [p, h] = await Promise.all([
      fetch("data/prices.json" + bust).then((r) => r.json()),
      fetch("data/history.json" + bust).then((r) => (r.ok ? r.json() : {})).catch(() => ({})),
    ]);
    DATA = p; HISTORY = h;
  } catch (e) {
    $("#status").textContent = "Couldn't load price data: " + e.message;
    return;
  }
  const cats = [...new Set(DATA.items.map((i) => i.category))].sort();
  $("#cat").insertAdjacentHTML("beforeend", cats.map((c) => `<option>${esc(c)}</option>`).join(""));
  restore();
  $("#cat").value = cats.includes(state.cat) ? state.cat : (state.cat = "");
  renderStatus();
  render();
})();
