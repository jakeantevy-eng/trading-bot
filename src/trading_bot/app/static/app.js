/* Swift & Steady: the page. Reads JSON from the local server; never sees a key. */
(() => {
"use strict";
const TOKEN = document.querySelector('meta[name="ss-token"]').content;
const $ = s => document.querySelector(s);
const main = $("#main"), modal = $("#modal"), mbody = $("#modal-body"), toastEl = $("#toast");
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const I = (n, s = 18) => `<i data-lucide="${n}" style="width:${s}px;height:${s}px"></i>`;
const pct = (x, d = 2) => x == null || isNaN(x) ? "–" : (x >= 0 ? "+" : "−") + Math.abs(x * 100).toFixed(d) + "%";
const usd = (x, d = 2) => x == null || isNaN(x) ? "–" : (x < 0 ? "−" : "+") + "$" + Math.abs(x).toLocaleString("en-US", {minimumFractionDigits: d, maximumFractionDigits: d});
const money = (x, d = 2) => x == null || isNaN(x) ? "–" : "$" + Number(x).toLocaleString("en-US", {minimumFractionDigits: d, maximumFractionDigits: d});
const cls = x => x == null || isNaN(x) ? "" : x > 0 ? "up" : x < 0 ? "dn" : "";
const avCls = r => ["quinn", "rosa", "theo"].includes(r) ? "s" : "";
const letter = r => r === "hq-memo" ? "H" : (r || "?")[0].toUpperCase();
const icons = () => window.lucide && lucide.createIcons();

async function api(path, body) {
  const opt = {headers: {"X-SS-Token": TOKEN}};
  if (body !== undefined) { opt.method = "POST"; opt.headers["Content-Type"] = "application/json"; opt.body = JSON.stringify(body); }
  const r = await fetch(path, opt);
  return r.json();
}
function toast(t) { toastEl.textContent = t; toastEl.classList.add("on"); clearTimeout(toast.t); toast.t = setTimeout(() => toastEl.classList.remove("on"), 1800); }
function openModal(html) { mbody.innerHTML = html; modal.hidden = false; icons(); }
function closeModal() { modal.hidden = true; mbody.innerHTML = ""; }

/* ---------- tiny Markdown (headings, lists, tables, bold, code) ---------- */
function md(text) {
  const inline = s => esc(s).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/`([^`]+)`/g, "<code>$1</code>");
  const lines = String(text || "").split("\n"); let out = [], list = null, table = null, fold = false;
  const flush = () => { if (list) { out.push(`</${list}>`); list = null; } if (table) { out.push("</table>"); table = null; } };
  lines.forEach((l, i) => {
    if (/^\s*\|/.test(l)) { if (/^\s*\|[\s\-:|]+\|\s*$/.test(l)) return;
      const cells = l.trim().replace(/^\||\|$/g, "").split("|").map(c => inline(c.trim()));
      if (!table) { flush(); table = 1; out.push("<table><tr>" + cells.map(c => `<th>${c}</th>`).join("") + "</tr>"); }
      else out.push("<tr>" + cells.map(c => `<td>${c}</td>`).join("") + "</tr>"); return; }
    let m;
    if (/^##\s+All details\s*$/i.test(l)) { flush(); fold = true; out.push('<details class="fold"><summary>All details</summary>'); return; }
    if (i === 0 && (m = l.match(/^\*\*(.+)\*\*\s*$/))) { flush(); out.push(`<p class="headline">${inline(m[1])}</p>`); return; }
    if ((m = l.match(/^(#{1,3})\s+(.*)/))) { flush(); out.push(`<h${m[1].length}>${inline(m[2])}</h${m[1].length}>`); return; }
    if ((m = l.match(/^\s*[-*]\s+(.*)/))) { if (list !== "ul") { flush(); list = "ul"; out.push("<ul>"); } out.push(`<li>${inline(m[1])}</li>`); return; }
    if ((m = l.match(/^\s*\d+\.\s+(.*)/))) { if (list !== "ol") { flush(); list = "ol"; out.push("<ol>"); } out.push(`<li>${inline(m[1])}</li>`); return; }
    flush(); if (l.trim()) out.push(`<p${i === 0 ? ' class="lead"' : ""}>${inline(l)}</p>`);
  });
  flush(); if (fold) out.push("</details>"); return `<div class="md">${out.join("")}</div>`;
}

/* ---------- shared pieces (same markup as the mock-up) ---------- */
let alertsData = {alerts: [], unread: 0, banner: null, dots: {}, watched: []};
let shell = {}, lastLoad = Date.now(), page = "hq", thread = "g-hq", swiftTab = "today", swiftSort = {k: "rank", d: 1}, rankDay = null;
const kpi = (lab, ic, c, val, dl, dc, sm) => `<div class="card kpi c3"><div class="lab"><span class="ic ${c}">${I(ic)}</span>${esc(lab)}</div><div class="val ${sm ? "sm" : ""}">${val}</div><div class="dl ${dc || ""}">${esc(dl || "")}</div></div>`;
function top(t, s, extra = "") {
  const ago = Math.round((Date.now() - lastLoad) / 60000);
  return `<div class="top"><div><h1>${esc(t)}</h1><p>${esc(s)}</p></div><div class="right">
  <span class="upd">${I("refresh-cw", 13)}Updated ${ago < 1 ? "just now" : ago + " min ago"}</span>
  <span class="chip paper">${I("shield", 14)}Paper money only</span>
  <span class="chip ${shell.market === "Market open" ? "open" : ""}">${I("clock", 14)}${esc(shell.market || "")} · ${esc(shell.time || "")}</span>${extra}
  <button class="btn bell" data-act="bell" title="Alerts" aria-label="Alerts">${I("bell", 16)}${alertsData.unread ? `<span class="bb">${alertsData.unread}</span>` : ""}</button>
  <button class="btn" data-act="refresh" title="Refresh now">${I("rotate-cw", 15)}Refresh</button></div></div>`;
}
const card = (cl, ic, icc, title, sub, body) => `<div class="card ${cl}"><div class="hd"><span class="ic ${icc}">${I(ic)}</span><h2>${esc(title)}</h2><span class="sub">${sub || ""}</span></div>${body}</div>`;
const openBtn = (p, label = "Open") => `<button class="btn sm" data-act="product" data-path="${esc(p.path)}" data-ext="${esc(p.ext)}">${I(p.ext === "xlsx" ? "table" : "external-link", 15)}${label}</button>`;
function feed(items) {
  if (!items.length) return `<p class="empty">Nothing yet.</p>`;
  return `<div class="feed">${items.map(p => `<div class="it"><span class="av ${avCls(p.role)}">${letter(p.role)}</span><span title="${esc(p.summary)}"><b>${esc(p.title)}</b><small>${esc(p.who)} · ${esc(dayLabel(p.day))}</small></span>${openBtn(p)}</div>`).join("")}</div>`;
}
function leaderRows(rows) {
  const mx = Math.max(0.001, ...rows.map(r => Math.abs(r.pct)));
  return rows.map(r => { const w = Math.min(Math.abs(r.pct) / mx * 50, 50), pos = r.pct >= 0;
    return `<div class="lb"><span class="n">${r.rank}</span><span>${esc(r.label)}</span><span class="track"><b style="left:${pos ? 50 : 50 - w}%;width:${w}%;background:var(${pos ? "--up" : "--dn"})"></b></span><span class="v ${cls(r.pct)}">${pct(r.pct)}</span></div>`; }).join("");
}
function rosaCard(r, cl = "c4") {
  if (!r || !r.verdict) return card(cl, "shield-check", "n", "Rosa · risk check", "", `<p class="empty">No risk check yet. Rosa posts one every trading day at 4:20 PM.</p>`);
  const ok = r.verdict === "PASS";
  const checks = (r.issues || []).map(x => `<div class="bad">${I("x", 16)}${esc(x)}</div>`).join("") + (r.passed || []).slice(0, 8).map(x => `<div>${I("check", 16)}${esc(x)}</div>`).join("");
  return `<div class="card ${cl}"><div class="hd"><span class="ic ${ok ? "u" : "d"}">${I(ok ? "shield-check" : "shield-alert")}</span><h2>Rosa · risk check</h2><span class="sub">${esc(r.day)}</span></div>
  <div class="pass ${ok ? "" : "fail"}"><span class="big">${I(ok ? "shield-check" : "shield-alert", 32)}</span><div><strong>${r.verdict}</strong><small style="color:var(--mute)">checked ${esc(r.time)} · ${r.issues.length} issue${r.issues.length === 1 ? "" : "s"}</small></div>
  <button class="btn sm" style="margin-left:auto" data-act="product" data-path="${esc(r.path)}" data-ext="md">${I("external-link", 15)}Open</button></div><div class="checks">${checks}</div></div>`;
}

/* ---------- charts (plain SVG) ---------- */
function lineChart(svg, series, labels, fmt = v => pct(v, 1), zero = true) {
  if (!svg) return; const W = svg.clientWidth || 600, H = svg.clientHeight || 220, p = 8, n = labels.length;
  const all = series.flatMap(s => s.data.filter(v => v != null)); if (!all.length || n < 1) { svg.innerHTML = ""; return; }
  let mn = zero ? Math.min(0, ...all) : Math.min(...all), mx = zero ? Math.max(0, ...all) : Math.max(...all); const pad = (mx - mn) * .12 || .001; mn -= pad; mx += pad;
  const X = i => n === 1 ? W / 2 : p + i * (W - 2 * p) / (n - 1), Y = v => H - 24 - (v - mn) / (mx - mn) * (H - 40);
  const grid = [mn + pad, (mn + mx) / 2, mx - pad].map(v => `<line x1="0" x2="${W}" y1="${Y(v)}" y2="${Y(v)}" stroke="var(--line)"/><text x="${W - 4}" y="${Y(v) - 4}" text-anchor="end" font-size="12" fill="var(--mute)">${fmt(v)}</text>`).join("");
  const pts = d => d.map((v, i) => v == null ? null : X(i) + "," + Y(v)).filter(Boolean).join(" ");
  const first = series[0], area = first.area && first.data.length ? `<polygon fill="var(--gold)" opacity=".12" points="${X(0)},${Y(mn)} ${pts(first.data)} ${X(n - 1)},${Y(mn)}"/>` : "";
  const lines = series.slice().reverse().map(s => `<polyline fill="none" stroke="${s.color}" stroke-width="${s.w || 2.5}" stroke-linejoin="round" stroke-linecap="round" ${s.dash ? 'stroke-dasharray="5 5"' : ""} points="${pts(s.data)}"/>`).join("");
  const step = Math.max(1, Math.ceil(n / 6));
  const xl = labels.map((t, i) => (i % step === 0 || i === n - 1) ? `<text x="${X(i)}" y="${H - 4}" font-size="12" fill="var(--mute)" text-anchor="${i === 0 ? "start" : i === n - 1 ? "end" : "middle"}">${esc(t)}</text>` : "").join("");
  const lastV = first.data[n - 1];
  const dot = lastV != null ? `<circle cx="${X(n - 1)}" cy="${Y(lastV)}" r="5" fill="var(--gold)" stroke="var(--card)" stroke-width="2"/>` : "";
  const marks = (series.marks || []).map(m => `<circle cx="${X(m.i)}" cy="${Y(m.v)}" r="5" fill="var(${m.buy ? "--up" : "--dn"})" stroke="var(--card)" stroke-width="2"/>`).join("");
  svg.innerHTML = area + lines + dot + marks + grid + xl;
}
const dayLabel = d => { const t = new Date(d + "T12:00:00"); return t.toLocaleDateString("en-US", {month: "short", day: "numeric"}); };

/* ---------- pages ---------- */
const pages = {};

pages.hq = async () => {
  const d = await api("/api/overview"); if (d.error) return errBox(d.error);
  const r = d.rosa || {};
  const todo = d.todo.map(t => `<div class="step ${t.made ? "done" : "todo"}">${I(t.made ? "check-circle-2" : "circle")}${esc(t.what)} · ${t.made ? "made" : "due " + esc(t.when)}</div>`).join("") +
    (d.learning.week ? `<div class="step todo">${I("circle")}Learning: ${esc(d.learning.title)}</div>` : "");
  const copyBtns = d.todo.filter(t => !t.made).map(t => `<button class="btn" data-act="copy" data-text="${esc(t.command)}">${I("copy", 15)}Copy ${esc(t.command)}</button>`).join("");
  const L = d.lesson;
  main.innerHTML = top(d.hello, `${shell.date} · here's how the company did`) + `<div class="grid">
  ${kpi("Swift desk, " + d.since, "zap", "g", pct(d.swift), d.swift_vs || "paper bot, all strategies", cls(d.swift - d.spy))}
  ${kpi("Steady desk, " + d.since, "landmark", "", d.steady == null ? "No holdings yet" : pct(d.steady), d.steady == null ? "add them in holdings.csv" : d.steady_vs, d.steady == null ? "" : cls(d.steady - d.spy), d.steady == null)}
  ${kpi("SPY, same dates", "bar-chart-3", "", pct(d.spy), "Benchmark", "")}
  ${kpi("Risk check " + (r.day || ""), r.verdict === "FAIL" ? "shield-alert" : "shield-check", r.verdict === "PASS" ? "u" : r.verdict ? "d" : "n", r.verdict || "–", r.verdict ? `${r.issues.length} issue${r.issues.length === 1 ? "" : "s"} · Rosa` : "none yet", r.verdict === "PASS" ? "up" : "dn")}
  ${card("c8", "line-chart", "", "Firm vs SPY", esc(d.label.toLowerCase()), `<svg class="chart" id="chart"></svg><div class="legend"><span><i style="background:var(--gold)"></i>Swift desk</span>${d.chart.steady ? `<span><i style="background:var(--ink)"></i>Steady desk</span>` : ""}<span><i style="background:var(--mute)"></i>SPY</span></div>`)}
  ${card("c4", "inbox", "g", "New from the team", `${d.new.length} products`, feed(d.new))}
  ${card("c7", "trophy", "", "Today's leaderboard", d.leaders.day ? `Quinn · ${esc(d.leaders.day)} · top and bottom` : "", d.leaders.rows.length ? leaderRows(d.leaders.rows) : `<p class="empty">No results yet.</p>`)}
  ${card("c5", "calendar-check", "g", "Due today", "", `<div class="steps">${todo || '<p class="empty">Nothing due today.</p>'}</div><div class="row2" style="margin-top:16px">${copyBtns}<button class="btn" data-act="hqchat">${I("message-square", 15)}Open HQ chat</button></div>`)}
  <div class="card c12 lesson"><div class="hd"><span class="ic g">${I("lightbulb")}</span><h2>Lesson of the day · week ${L.week}: ${esc(L.title)}</h2><span class="sub">${esc(L.uses)}</span></div><p style="margin:0">${esc(L.text)}</p></div>
  </div>`;
  const ch = d.chart, labels = ch.days.map(dayLabel);
  const draw = () => lineChart($("#chart"), [{data: ch.swift, color: "var(--gold)", w: 3, area: true}, ...(ch.steady ? [{data: ch.steady, color: "var(--ink)"}] : []), {data: ch.spy, color: "var(--mute)", w: 2, dash: true}], labels);
  draw(); observe(draw);
};

pages.swift = async () => {
  const d = await api("/api/swift" + (rankDay ? "?day=" + rankDay : "")); if (d.error) return errBox(d.error);
  const t = d.tiles, st = d.status;
  const tabs = [["today", "Today"], ["strategies", "Strategies"], ["ranking", "Ranking"], ["practice", "Practice"]];
  main.innerHTML = top("Bot lab", "Theo's side project: the day-trading bot keeps paper trading on its own · " + d.strategies.length + " strategies", `<span class="chip">${I("cloud", 14)}${esc(shell.cloud ? shell.cloud.text : "")}</span>`) +
  (st.problem ? `<div class="banner err">${I("alert-triangle", 16)}Couldn't read the paper account: ${esc(st.problem)}</div>` : "") +
  (st.repo_problems.length ? `<div class="banner err">${I("alert-triangle", 16)}Couldn't download some results from GitHub (showing the last copy).</div>` : "") +
  `<div class="grid">
  ${kpi("Today's paper P&L", "wallet", t.pnl_usd >= 0 ? "u" : "d", usd(t.pnl_usd), t.pnl_pct == null ? "" : (t.pnl_pct >= 0 ? "▲ " : "▼ ") + pct(t.pnl_pct), cls(t.pnl_usd))}
  ${kpi("Trades today", "repeat", "", String(t.trades), `of ${t.limit.toLocaleString()} order limit`, "")}
  ${kpi("Winning strategies", "trophy", "g", `${t.winners} / ${t.total}`, `${Math.round(t.winners / Math.max(1, t.total) * 100)}% green today`, t.winners ? "up" : "")}
  ${t.worst && t.worst.pct < 0 ? kpi("Worst strategy", "trending-down", "d", pct(t.worst.pct), t.worst.label, "dn") : kpi("Worst strategy", "trending-down", "n", "None lost", "no strategy lost money today", "")}
  <div class="c12 row2"><button class="btn" data-act="nav" data-p="hq">${I("line-chart", 15)}Bot vs SPY since start, and today's leaderboard</button></div>
  ${rosaCard(d.rosa)}
  ${card("c8", "list-ordered", "", "Quinn · full ranking", d.ranking.day ? `${d.ranking.rows.length} strategies · ${esc(d.ranking.day)}` : "", rankingTable(d.ranking, d.quinn))}
  ${card("c12", "flask-conical", "g", "Theo · practice on past data", d.theo ? esc(d.theo.day) : "starts after Part D", d.theo ? `<div class="it"><span class="av s">T</span><span><b>${esc(d.theo.summary)}</b></span>${openBtn(d.theo)}</div>` : `<p style="margin:0;color:var(--mute)">Weekly test report on Saturdays: which strategies still make money after costs over years of past data, and which to pause. It starts once Part D (practice runs on 10 years of past data) is built.</p>`)}
  <div class="card c12"><div class="tabs seg">${tabs.map(([k, l]) => `<button class="${swiftTab === k ? "on" : ""}" data-act="stab" data-k="${k}">${l}</button>`).join("")}</div><div id="stab">${swiftView(d)}</div>
  <p class="note" style="margin-top:10px">Bot results from GitHub at ${esc(st.results_at)} · paper account read at ${esc(st.account_at)} · ${st.market_open ? "updates every minute while the market is open" : "market closed"}</p></div>
  </div>`;
  pages.swift.data = d;
};
function rankingTable(rk, quinn) {
  if (!rk.day) return `<p class="empty">No daily results yet.</p>`;
  const k = swiftSort.k, dir = swiftSort.d;
  const rows = rk.rows.slice().sort((a, b) => (k === "label" ? a.label.localeCompare(b.label) : (a[k] - b[k])) * dir);
  const th = (key, l, r) => `<th class="sort ${r ? "r" : ""}" data-act="sort" data-k="${key}">${l}${k === key ? (dir > 0 ? " ▲" : " ▼") : ""}</th>`;
  const spy = rk.spy_day == null ? "SPY: price not available" : `SPY ${pct(rk.spy_day)} today, ${pct(rk.spy_week)} this week`;
  return `<div class="row2" style="margin-bottom:8px"><select data-act="rankday" aria-label="Day">${rk.days.map(x => `<option ${x === rk.day ? "selected" : ""}>${x}</option>`).join("")}</select><span class="tag g">${esc(spy)}</span>${quinn ? openBtn(quinn, "Quinn's report") : ""}</div>
  <div class="scroll"><table class="tbl"><thead><tr>${th("rank", "#")}${th("label", "Strategy")}${th("pct", "Today %", 1)}${th("usd", "Today $", 1)}${th("week", "Week %", 1)}${th("trades", "Trades", 1)}<th class="r">vs SPY</th></tr></thead><tbody>
  ${rows.map(r => `<tr class="click" data-act="strategy" data-label="${esc(r.label)}"><td class="n">${r.rank}</td><td><b>${esc(r.label)}</b></td><td class="r ${cls(r.pct)}">${pct(r.pct)}</td><td class="r">${usd(r.usd)}</td><td class="r ${cls(r.week)}">${pct(r.week)}</td><td class="r">${r.trades}</td><td class="r">${rk.spy_day == null ? "" : r.pct > rk.spy_day ? '<span class="tag u">beat</span>' : '<span class="tag n">behind</span>'}</td></tr>`).join("")}</tbody></table></div>`;
}
function swiftView(d) {
  if (swiftTab === "today") {
    const a = d.account;
    return `<div class="grid" style="margin-bottom:14px">${kpi("Balance (fake money)", "landmark", "", money(a.equity), "paper account", "")}${kpi("Today $", "wallet", "", usd(a.day_usd), "", cls(a.day_usd))}${kpi("Today %", "percent", "", pct(d.tiles.pnl_pct), "", cls(d.tiles.pnl_pct))}${kpi("SPY today", "bar-chart-3", "", pct(a.spy_today), "", cls(a.spy_today))}</div>
    <div class="hd"><span class="ic">${I("briefcase")}</span><h2>What the account holds right now</h2></div>
    ${d.positions.length ? `<div class="scroll"><table class="tbl"><thead><tr><th>Stock</th><th class="r">Shares</th><th class="r">Price</th><th class="r">Value</th><th>Which strategies</th></tr></thead><tbody>${d.positions.map(p => `<tr><td><b>${esc(p.stock)}</b></td><td class="r">${p.shares}</td><td class="r">${money(p.price)}</td><td class="r">${money(p.value)}</td><td>${esc(p.strategies)}</td></tr>`).join("")}</tbody></table></div>` : `<p class="empty">Nothing: every strategy is out (always the case after 3:55 PM).</p>`}
    <div class="hd" style="margin-top:16px"><span class="ic">${I("repeat")}</span><h2>Today's trades (${d.fills.length})</h2></div>
    ${d.fills.length ? `<div class="scroll" style="max-height:360px;overflow-y:auto"><table class="tbl"><thead><tr><th>Time</th><th>Strategy</th><th>Stock</th><th>Action</th><th class="r">Shares</th><th class="r">Price</th></tr></thead><tbody>${d.fills.map(f => `<tr><td>${f.time}</td><td>${esc(f.strategy)}</td><td>${esc(f.stock)}</td><td><span class="tag ${f.action === "buy" ? "u" : "d"}">${f.action}</span></td><td class="r">${(+f.shares).toFixed(4).replace(/\.?0+$/, "")}</td><td class="r">${money(f.price)}</td></tr>`).join("")}</tbody></table></div>` : `<p class="empty">No trades yet today.</p>`}`;
  }
  if (swiftTab === "strategies") {
    const s = pages.swift.sSort || "today";
    const rows = d.strategies.slice().sort((a, b) => s === "name" ? a.label.localeCompare(b.label) : s === "week" ? b.week - a.week : (b.today || 0) - (a.today || 0));
    return `<div class="row2" style="margin-bottom:12px"><span style="color:var(--mute);font-size:13px">Sort by</span><div class="seg">${[["today", "Today %"], ["week", "Week %"], ["name", "Name"]].map(([k, l]) => `<button class="${s === k ? "on" : ""}" data-act="ssort" data-k="${k}">${l}</button>`).join("")}</div></div>
    <div class="scards">${rows.map(r => `<div class="scard"><b>${esc(r.label)}</b><small>${esc(r.status)}</small><div class="nums"><span>Today <b class="${cls(r.today)}" style="display:inline">${pct(r.today)}</b></span><span>Week <b class="${cls(r.week)}" style="display:inline">${pct(r.week)}</b></span></div><small>Win rate ${esc(r.win)} · ${r.trades} trades</small><div class="row2" style="margin-top:10px"><button class="btn sm" data-act="strategy" data-label="${esc(r.label)}">${I("info", 14)}Details</button><button class="btn sm" data-act="copy" data-text="${esc(r.question)}">${I("copy", 14)}Ask Claude</button><button class="btn sm" data-act="askq" data-label="${esc(r.label)}">${I("message-square", 14)}Ask Quinn</button></div></div>`).join("")}</div>`;
  }
  if (swiftTab === "ranking") return `<p class="empty" style="margin-bottom:10px">The full ranking is in Quinn's card above: pick a day, click a column to sort, click a row for details.</p>`;
  return `<p class="empty">Practice results on past data will show here once Part D (nightly practice runs) is set up.</p>`;
}

pages.steady = async () => {
  const d = await api("/api/steady"); if (d.error) return errBox(d.error);
  const t = d.tiles, tot = d.totals;
  main.innerHTML = top("Steady desk", "Research and your long-term portfolio · teaching mode, no buy or sell calls") + `<div class="grid">
  ${kpi("Your holdings, " + (t.label || "").replace(/^Since start \((.*)\)$/, "since $1").replace("Year to date", "this year"), "briefcase", "", t.gain == null ? "No holdings yet" : pct(t.gain), t.gain == null ? "add rows to holdings.csv" : t.vs, t.gain == null ? "" : cls(t.gain - t.spy), t.gain == null)}
  ${kpi("Models built", "file-spreadsheet", "g", String(t.models), d.models.map(m => m.ticker).join(", "), "")}
  ${kpi("Lesson of the day", "lightbulb", "u", esc(t.lesson.title), t.lesson.uses ? "Uses your " + t.lesson.uses : "", "", true)}
  ${kpi("Learning path", "graduation-cap", "", t.week ? `Week ${t.week} of 8` : "All 8 done", t.week_title.replace(/^Week \d+: /, ""), "")}
  ${card("c7", "file-spreadsheet", "g", "Research models", "", `${d.models.length ? `<div class="scroll"><table class="tbl"><thead><tr><th>Company</th><th>Built</th><th>Model value range</th><th></th></tr></thead><tbody>${d.models.map(m => `<tr><td><b>${esc(m.ticker)}</b> ${esc(m.name)}</td><td>${esc(m.built)}</td><td>${m.range[0] == null ? "–" : `$${Math.round(m.range[0])} to $${Math.round(m.range[1])}`}</td><td><button class="btn sm" data-act="open" data-path="${esc(m.path)}">${I("table", 15)}Open in Excel</button></td></tr>`).join("")}</tbody></table></div>` : `<p class="empty">No models yet.</p>`}
   <div class="row2" style="margin-top:12px"><button class="btn pri" data-act="goto" data-thread="dm-ava">${I("message-square", 15)}Ask Ava for a model</button><button class="btn" data-act="nav" data-p="learn">${I("help-circle", 15)}How to use Excel</button></div>`)}
  ${card("c5", "telescope", "", "Mia · study list", d.mia ? esc(d.mia.day) : "", d.mia ? md(d.mia_text) + openBtn(d.mia) : `<p class="empty">Mia's first study list comes on the first Saturday of the month. You can also text her.</p>`)}
  ${card("c7", "book-open", "g", "Ava · newest explainer", d.ava ? esc(d.ava.day) : "", d.ava ? md(d.ava_text) + openBtn(d.ava) : `<p class="empty">No explainer yet. Text Ava a ticker (for example "MSFT please") and she'll build the model and write one.</p>`)}
  ${card("c5", "briefcase", "", "Your holdings vs SPY", tot.real ? `${money(tot.value)} now · cost ${money(tot.cost)}` : "", holdingsTable(d))}
  </div>`;
};
function holdingsTable(d) {
  if (!d.holdings.length) return `<p class="empty">No holdings file yet.</p>`;
  return `<div class="scroll"><table class="tbl"><thead><tr><th>Stock</th><th class="r">Shares</th><th class="r">Cost</th><th class="r">Now</th><th class="r">Since bought</th><th class="r">SPY same dates</th></tr></thead><tbody>${d.holdings.map(h => `<tr><td><b>${esc(h.stock)}</b>${h.sample ? ' <span class="tag g">sample, delete it</span>' : ""}</td><td class="r">${h.shares}</td><td class="r">${money(h.cost)}</td><td class="r">${money(h.price)}</td><td class="r ${cls(h.gain)}">${pct(h.gain)}</td><td class="r">${pct(h.spy)}</td></tr>`).join("")}</tbody></table></div>
  <p class="note" style="margin-top:8px">From company/private/holdings.csv (private, never uploaded). Prices: last daily close (read-only market data). The sample row isn't counted.</p>`;
}

pages.team = async () => {
  const d = await api("/api/team"); if (d.error) return errBox(d.error);
  const voices = (await api("/api/voices")).people || {};
  const tag = s => s === "up to date" ? `<span class="tag u">${I("check", 12)}up to date</span>` : s === "late" ? `<span class="tag d">${I("alert-circle", 12)}late</span>` : `<span class="tag n">${esc(s)}</span>`;
  main.innerHTML = top("Team", "Text anyone from Messages · they hand you finished products") + `<div class="team">${d.roles.map(r => `<div class="card"><div class="hd"><span class="av ${avCls(r.key)}">${letter(r.key)}</span><div><h2>${esc(r.name)}</h2><small style="color:var(--mute)">${esc(r.title)} · ${esc(r.desk)}</small></div></div><p>${esc(r.makes)}</p>
  <div class="row2"><span class="tag g">${I("clock", 12)}${esc(r.often)}</span>${tag(r.state)}</div><p style="margin:8px 0 0;font-size:13px">Last product: ${esc(r.last || "none yet")}</p>
  ${voices[r.key] ? `<div class="vrow">Voice: ${["chatterbox", "kokoro"].map(e => `<audio controls preload="none" src="/api/voices/sample?who=${r.key}&engine=${e}&t=${encodeURIComponent(TOKEN)}"></audio><button class="btn sm ${voices[r.key].engine === e ? "pri" : ""}" data-act="voice" data-who="${r.key}" data-engine="${e}">${e === "chatterbox" ? "Chatterbox" : "Kokoro"}</button>`).join("")}</div>` : ""}
  <div class="row2" style="margin-top:12px"><button class="btn pri" data-act="goto" data-thread="${esc(r.thread)}">${I("message-square", 15)}Message</button><code>${esc(r.command)}</code><button class="btn sm" data-act="copy" data-text="${esc(r.command)}">${I("copy", 14)}Copy</button></div></div>`).join("")}</div>
  <div class="row2" style="margin-top:16px"><button class="btn pri" data-act="hqchat">${I("message-square", 15)}Open HQ chat</button><button class="btn" data-act="terminal">${I("terminal", 15)}Open bot folder in Terminal</button></div>
  <p class="note">The slash commands still work in Claude Code in Terminal, but you never need them: the Message button does the same thing.</p>`;
};

let libF = {desk: "All", role: "All", q: ""};
pages.lib = async () => {
  const d = await api("/api/library"); if (d.error) return errBox(d.error);
  pages.lib.data = d;
  main.innerHTML = top("Library", "Every product the team has handed you") + `<div class="card"><div class="row2" style="margin-bottom:10px">
  <select data-act="libf" data-k="desk" aria-label="Desk"><option>All</option>${d.desks.map(x => `<option ${libF.desk === x ? "selected" : ""}>${esc(x)}</option>`).join("")}</select>
  <select data-act="libf" data-k="role" aria-label="Role"><option>All</option>${d.roles.map(x => `<option ${libF.role === x ? "selected" : ""}>${esc(x)}</option>`).join("")}</select>
  <input class="f" id="libq" placeholder="Search…" value="${esc(libF.q)}" aria-label="Search" style="flex:1;min-width:160px"></div><div id="librows"></div></div>`;
  libRows();
};
function libRows() {
  const d = pages.lib.data, q = libF.q.toLowerCase();
  const items = d.items.filter(p => (libF.desk === "All" || p.desk === libF.desk) && (libF.role === "All" || p.who === libF.role) && (!q || (p.summary + p.path + p.who).toLowerCase().includes(q)));
  $("#librows").innerHTML = `<p class="note" style="margin:0 0 6px">${items.length} files in company/reports/, newest first.</p><div class="scroll"><table class="tbl"><thead><tr><th>Product</th><th>Desk</th><th>From</th><th>Date</th><th></th></tr></thead><tbody>${items.map(p => `<tr><td><b>${esc(p.title)}</b><br>${p.summary !== p.path.split("/").pop() ? `<small style="color:var(--mute)">${esc(p.summary)}</small><br>` : ""}<small style="color:var(--mute)">${esc(p.path.split("/").pop())}</small></td><td><span class="tag ${p.desk_key === "swift" ? "g" : "n"}">${esc(p.desk.replace(" desk", ""))}</span></td><td>${esc(p.who)}</td><td>${esc(p.day)}</td><td>${openBtn(p)}</td></tr>`).join("")}</tbody></table></div>`;
  icons();
}

pages.learn = async () => {
  const d = await api("/api/learn"); if (d.error) return errBox(d.error);
  pages.learn.data = d;
  const keys = [["Next / previous tab", "Option + → / ←"], ["See where a number comes from", "Control + ["], ["Jump back", "Control + G, Return"], ["Show all formulas", "Control + `"], ["Go to a cell (e.g. DCF!B5)", "Control + G"], ["Jump to the end of a column", "Command + ↓ / ↑"], ["Find a word", "Command + F"], ["Undo", "Command + Z"]];
  main.innerHTML = top("Learn", "Your 8-week path · one short lesson a day") + `<div class="grid">
  ${card("c6", "graduation-cap", "g", "Learning path", `${d.weeks.filter(w => w.done).length} of 8 done · click a week to tick it`, `<div class="steps">${d.weeks.map(w => `<button class="step click ${w.done ? "done" : "todo"}" data-act="week" data-n="${w.n}">${I(w.done ? "check-circle-2" : "circle")}${esc(w.title)}</button>`).join("")}</div>`)}
  ${card("c6", "table", "", "Excel quick keys (Mac)", "", `<table class="tbl"><tbody>${keys.map(r => `<tr><td>${r[0]}</td><td><code>${esc(r[1])}</code></td></tr>`).join("")}</tbody></table>`)}
  ${card("c6", "history", "", "Lesson history", `${d.history.length} of 16 seen`, d.history.map(h => `<div class="hist"><b>Week ${h.week}: ${esc(h.title)}</b> <small>· ${esc(h.day)}</small><p style="margin:4px 0 0;font-size:14px">${esc(h.text)}</p></div>`).join("") || `<p class="empty">No lessons yet.</p>`)}
  ${card("c6", "book-open", "g", "Getting around your Excel models", "", md(d.excel))}
  ${card("c6", "book-a", "", "Market basics", "words from the memos, 2 sentences each", (d.glossary || []).length ? `<table class="tbl"><tbody>${d.glossary.map(g => `<tr><td><b>${esc(g.term)}</b></td><td>${esc(g.text)}</td></tr>`).join("")}</tbody></table>` : `<p class="empty">The glossary grows from the "words to know" box in each memo.</p>`)}
  </div>`;
};


/* ---------- in-app alerts: bell, panel, banner, sidebar dots ---------- */
const ago = t => { const m = Math.round((Date.now() / 1000 - t) / 60); return m < 1 ? "just now" : m < 60 ? m + "m ago" : m < 1440 ? Math.round(m / 60) + "h ago" : Math.round(m / 1440) + "d ago"; };
const BTN = {pitch: "Open pitch room", risk: "Open portfolio", confirm: "Review and confirm"};
async function loadAlerts(d) {
  alertsData = d || await api("/api/alerts"); if (alertsData.error) return;
  document.querySelectorAll(".bell").forEach(b => { const n = alertsData.unread; let s = b.querySelector(".bb"); if (!n) { if (s) s.remove(); return; } if (!s) { s = document.createElement("span"); s.className = "bb"; b.append(s); } s.textContent = n; });
  for (const p of ["chat", "pipe", "pitch"]) { const e = $("#dot-" + p); if (e) e.hidden = !alertsData.dots[p] || page === p; }
  const a = alertsData.banner, box = $("#abanner");
  const html = a ? `<div class="abanner" id="abanner-in"><span class="ic">${I(a.icon, 18)}</span><div><b>${esc(a.title)}</b><small>${esc(a.text)}</small></div><button class="btn go" data-act="alink" data-id="${esc(a.id)}" data-link="${esc(a.link)}">${esc(BTN[a.type] || "Open")}</button><button class="btn x" data-act="adismiss" data-id="${esc(a.id)}" aria-label="Close">${I("x", 15)}</button></div>` : "";
  box.innerHTML = html; icons();
  if (!$("#apanel").hidden) renderPanel();
}
function renderPanel() {
  const L = alertsData.alerts;
  $("#apanel").innerHTML = `<div class="ah">${I("bell", 16)}<b>Alerts</b><small style="color:var(--mute)">${alertsData.unread} unread</small><button class="btn sm" data-act="aallread">${I("check-check", 14)}Mark all as read</button></div>` +
    (L.length ? L.map(a => `<button class="al ${a.read ? "" : "unread"}" data-act="alink" data-id="${esc(a.id)}" data-link="${esc(a.link)}"><span class="ic ${a.big ? "g" : ""}">${I(a.icon, 16)}</span><span><b>${esc(a.title)}</b><small>${esc(a.text)}</small></span><time>${ago(a.time)}</time></button>`).join("") : `<p class="empty" style="padding:12px">No alerts yet. When something's ready, it shows up here.</p>`);
  icons();
}
function goLink(link) {
  const [where, a, b] = link.split(":");
  if (where === "pitch") { roomId = a || roomId; show("pitch"); }
  else if (where === "pipe") { pipeWeek = a || null; pipeStep = null; pipeKey = b || null; show("pipe"); }
  else if (where === "chat") { thread = a || thread; show("chat"); }
  else if (where === "portfolio") show("portfolio");
  else if (where === "research") show("research");
  else show("fund");
}
let pipeKey = null;

/* ---------- FUND PIVOT + PITCH ROOM pages ---------- */
pages.fund = async () => {
  const d = await api("/api/fund"); if (d.error) return errBox(d.error);
  const pl = d.pipeline, L = d.lesson;
  const wait = d.waiting.map(w => `<div class="it"><span class="av">${I("presentation", 16)}</span><span><b>${esc(w.company)} (${esc(w.ticker)})</b><small>pitched ${esc(w.date)} · ${esc(w.rating || "")}</small></span><button class="btn sm pri" data-act="room" data-id="${esc(w.id)}">${I("play", 14)}Pitch room</button></div>`).join("");
  const prod = p => p ? `<div class="it"><span class="av ${avCls(p.role)}">${letter(p.role)}</span><span title="${esc(p.summary)}"><b>${esc(p.summary)}</b><small>${esc(p.who)} · ${esc(dayLabel(p.day))}</small></span>${openBtn(p)}</div>` : "";
  main.innerHTML = top("Swift & Steady Capital", `${shell.date} · the model portfolio vs SPY (with dividends)`) + `<div class="grid">
  ${kpi("Model portfolio", "landmark", "g", money(d.value, 0), `started at $100,000 on Dec 18`, "")}
  ${kpi("Since start vs SPY", "bar-chart-3", "", pct(d.return_pct), `SPY ${pct(d.spy_pct)} · ${d.vs_spy_usd >= 0 ? "+" : "−"}$${Math.abs(d.vs_spy_usd).toFixed(0)} vs SPY`, cls(d.return_pct - d.spy_pct))}
  ${kpi("Holdings", "briefcase", "", String(d.holdings), d.holdings ? "stocks besides the SPY core" : "100% SPY core so far", "")}
  ${kpi("Mandate check", d.mandate_ok ? "shield-check" : "shield-alert", d.mandate_ok ? "u" : "d", d.mandate_ok ? "All limits OK" : "Broken", d.mandate_ok ? "core, sizes, sectors, cash" : d.broken.join("; "), d.mandate_ok ? "up" : "dn", true)}
  ${card("c8", "line-chart", "", "Model portfolio vs SPY", "since Dec 18", `<svg class="chart" id="chart"></svg><div class="legend"><span><i style="background:var(--gold)"></i>Model portfolio</span><span><i style="background:var(--mute)"></i>SPY total return</span></div>`)}
  ${card("c4", "inbox", "g", "Waiting for your decision", `${d.waiting.length}`, wait || `<p class="empty">No pitches waiting. ${pl ? `This week: ${esc(pl.company || "screening")} · ${pl.done} of ${pl.total} steps done.` : ""}</p><div class="row2" style="margin-top:10px"><button class="btn" data-act="nav" data-p="pipe">${I("git-commit-horizontal", 15)}Research pipeline</button><button class="btn" data-act="room" data-id="sample-KGS">${I("presentation", 15)}Sample pitch</button></div>`)}
  ${card("c6", "trending-up", "", "Quinn · weekly market rundown", "", d.rundown ? `<div class="feed">${prod(d.rundown)}</div>` : `<p class="empty">Quinn's first rundown comes Sunday at 6 PM, in Markets.</p>`)}
  ${card("c6", "mail", "g", "HQ · monthly letter", "", d.letter ? `<div class="feed">${prod(d.letter)}</div>` : `<p class="empty">The first letter comes on the first weekend of January.</p>`)}
  ${card("c5", "calendar-check", "g", "Due today", "", `<div class="steps">${d.todo.map(t => `<div class="step ${t.made ? "done" : "todo"}">${I(t.made ? "check-circle-2" : "circle")}${esc(t.what)} · ${t.made ? "made" : "due " + esc(t.when)}</div>`).join("") || '<p class="empty">Nothing due today.</p>'}</div>`)}
  <div class="card c7 lesson"><div class="hd"><span class="ic g">${I("lightbulb")}</span><h2>Lesson of the day · week ${L.week}: ${esc(L.title)}</h2></div><p style="margin:0">${esc(L.text)}</p></div>
  </div>`;
  const ch = d.chart, draw = () => lineChart($("#chart"), [{data: ch.portfolio.map(v => v / 100000 - 1), color: "var(--gold)", w: 3, area: true}, {data: ch.spy.map(v => v / 100000 - 1), color: "var(--mute)", w: 2, dash: true}], ch.days.map(dayLabel));
  draw(); observe(draw);
};
pages.portfolio = async () => {
  const d = await api("/api/portfolio"); if (d.error) return errBox(d.error);
  const pend = (await api("/api/fund/pending")).pending || [], today = new Date().toISOString().slice(0, 10);
  const g = d.gauges.map(x => { const bad = x.kind === "max" ? x.value > x.limit + 1e-9 : x.value < x.limit - 1e-9, scale = Math.max(x.limit * 1.5, x.value, 0.01);
    return `<div class="gauge"><span>${esc(x.name)}</span><span class="bar"><i class="${bad ? "warn" : ""}" style="width:${Math.min(100, x.value / scale * 100)}%"></i><em style="left:${x.limit / scale * 100}%" title="limit"></em></span><b>${pct(x.value, 1).replace("+", "")}</b></div>`; }).join("");
  const sec = Object.entries(d.sectors);
  const mine = d.mine;
  main.innerHTML = top("Portfolio", "The paper model portfolio: records, not trades") + `<div class="grid">
  ${pend.length ? card("c12", "calendar-check", "g", "Waiting to go in", "nothing is bought until you press Confirm", `<table class="tbl"><tbody>${pend.map(p => `<tr><td><b>${esc(p.ticker)}</b></td><td>${(p.size_pct * 100).toFixed(1)}% chosen ${esc(p.date)}</td><td>${p.effective <= today ? '<span class="tag u">cooling-off day over</span>' : `<span class="tag n">can go in ${esc(p.effective)}</span>`}</td><td class="r">${p.effective <= today ? `<button class="btn sm pri" data-act="confirm" data-t="${esc(p.ticker)}">${I("check", 14)}Confirm</button>` : ""}</td></tr>`).join("")}</tbody></table>`) : ""}
  ${card("c8", "table", "", "Holdings", money(d.value, 0), `<div class="scroll"><table class="tbl"><thead><tr><th>Ticker</th><th class="r">Weight</th><th class="r">Value</th><th class="r">Return</th><th class="r">Contribution</th><th>Sector</th></tr></thead><tbody>${d.rows.map(r => `<tr><td><b>${esc(r.ticker)}</b></td><td class="r">${pct(r.weight, 1).replace("+", "")}</td><td class="r">${money(r.value, 0)}</td><td class="r ${cls(r.return)}">${pct(r.return)}</td><td class="r ${cls(r.contribution)}">${r.contribution == null ? "–" : pct(r.contribution)}</td><td>${esc(r.sector)}</td></tr>`).join("")}</tbody></table></div>`)}
  ${card("c4", "gauge", "g", "Mandate limits", "black line = the limit", g + `<div class="checks">${d.checks.map(c => `<div class="${c.ok ? "" : "bad"}">${I(c.ok ? "check" : "x", 16)}${esc(c.rule)}: ${esc(c.detail)}</div>`).join("")}</div>`)}
  ${card("c6", "pie-chart", "", "Sectors of the stocks we picked", "", sec.length ? sec.map(([k, v]) => `<div class="gauge"><span>${esc(k)}</span><span class="bar"><i style="width:${Math.min(100, v / 0.25 * 100)}%"></i></span><b>${pct(v, 1).replace("+", "")}</b></div>`).join("") + `<p class="note">${esc(d.sector_note)} Max 25% per sector.</p>` : `<p class="empty">No stocks yet: everything is in the SPY core, which spreads across all 11 sectors.</p>`)}
  ${card("c6", "history", "", "Decisions", `${d.decisions.length}`, d.decisions.length ? `<table class="tbl"><tbody>${d.decisions.map(x => `<tr><td>${esc(x.date)}</td><td><b>${esc(x.ticker)}</b></td><td><span class="tag ${x.action === "add" ? "u" : x.action === "pass" ? "d" : "g"}">${esc(x.action)}</span></td><td>${esc(x.reason)}</td></tr>`).join("")}</tbody></table>` : `<p class="empty">No decisions yet. They're made in the Pitch room.</p>`)}
  ${card("c12", "briefcase", "", "My real holdings vs SPY (private)", mine.totals.cost ? `${money(mine.totals.value)} now · cost ${money(mine.totals.cost)}` : "", holdingsTable({holdings: mine.holdings}))}
  </div>`;
};
pages.research = async () => {
  const d = await api("/api/research"); if (d.error) return errBox(d.error);
  const kan = Object.entries(d.board).map(([k, v]) => `<div class="col"><h4>${esc(k)} · ${v.length}</h4>${v.map(t => `<div class="tk"><b>${esc(t.ticker)}</b> ${esc(t.company || "")}<br><small style="color:var(--mute)">${esc(t.week)}${t.decision ? " · " + esc(t.decision) : ""}</small></div>`).join("")}</div>`).join("");
  main.innerHTML = top("Research", "Ideas become Excel models, memos and pitches · analyst views are for learning, not advice", `<button class="btn pri" data-act="nextresearch">${I("play", 15)}Start next research now</button>`) + `<div class="grid">
  <div class="card c12"><div class="hd"><span class="ic g">${I("kanban")}</span><h2>Pipeline board</h2></div><div class="kan">${kan}</div></div>
  ${card("c7", "presentation", "", "Pitches", "", `<table class="tbl"><tbody>${d.pitches.map(p => `<tr><td><b>${esc(p.ticker)}</b> ${esc(p.company)}${p.sample ? ' <span class="tag g">sample</span>' : ""}</td><td>${esc(p.date)}</td><td>${esc(p.rating || "")}</td><td class="r"><button class="btn sm pri" data-act="room" data-id="${esc(p.id)}">${I("play", 14)}Start pitch meeting</button>${p.deck ? ` <button class="btn sm" data-act="open" data-path="${esc(p.deck)}">${I("monitor", 14)}Open deck</button>` : ""}</td></tr>`).join("")}</tbody></table>`)}
  ${card("c5", "file-spreadsheet", "g", "Excel models", "", `<table class="tbl"><tbody>${d.models.map(m => `<tr><td><b>${esc(m.ticker)}</b> ${esc(m.name)}</td><td>${esc(m.built)}</td><td><button class="btn sm" data-act="open" data-path="${esc(m.path)}">${I("table", 14)}Open in Excel</button></td></tr>`).join("")}</tbody></table>`)}
  ${card("c6", "file-text", "", "Memos", "", d.memos.length ? `<table class="tbl"><tbody>${d.memos.map(m => `<tr><td><b>${esc(m.first)}</b><br><small style="color:var(--mute)">${esc(m.name)}</small></td><td><button class="btn sm" data-act="product" data-path="${esc(m.path)}" data-ext="md">${I("book-open", 14)}Read</button></td></tr>`).join("")}</tbody></table>` : `<p class="empty">Memos appear here on Thursdays of each research week.</p>`)}
  ${card("c6", "award", "", "Scorecard: pitches vs SPY", "graded 6, 12 and 24 months later", d.scorecard.length ? `<table class="tbl"><thead><tr><th>Pitch</th><th>Rating</th><th>6 mo</th><th>12 mo</th><th>24 mo</th></tr></thead><tbody>${d.scorecard.map(s => `<tr><td><b>${esc(s.ticker)}</b> ${esc(s.date)}</td><td>${esc(s.rating)}</td>${[6, 12, 24].map(m => `<td><small>${esc(s.grades[m])}</small></td>`).join("")}</tr>`).join("")}</tbody></table>` : `<p class="empty">No real pitches yet. Quinn grades each one against SPY 6, 12 and 24 months after it's pitched.</p>`)}
  </div>`;
};
let pipeStep = null, pipeWeek = null;
pages.pipe = async () => {
  const d = await api("/api/pipeline" + (pipeWeek ? "?week=" + pipeWeek : "")); if (d.error) return errBox(d.error);
  if (!d.week) { main.innerHTML = top("Research pipeline", "No research week yet") + `<p class="empty">Press "Start next research now" on the Research page.</p>`; return; }
  const st = d.status, steps = st.steps;
  if (pipeKey) { const k = steps.findIndex(s => s.key === pipeKey); if (k >= 0) pipeStep = k; pipeKey = null; }
  if (pipeStep == null) { const k = steps.findIndex(s => s.status !== "done"); pipeStep = k < 0 ? steps.length - 1 : k; }
  const lab = s => s.status === "done" ? "Done" : s.status === "working" ? s.pct + "%, working" : s.status === "failed" ? "Failed: retrying next run" : "Not started";
  const s = steps[pipeStep];
  const files = (s.files || []).map(f => `<button class="btn sm" data-act="${/\.(md|csv)$/.test(f) ? "product" : "open"}" data-path="${esc(f)}" data-ext="${esc(f.split(".").pop())}">${I("file", 14)}${esc(f.split("/").pop())}</button>`).join(" ");
  let body = `<h3>${esc(s.name)} · ${esc(s.who)}</h3><p>${esc(s.note || "Not started yet.")}</p>${s.sources && s.sources.length ? `<p><b>Sources:</b> ${s.sources.map(esc).join("; ")}</p>` : ""}<div class="row2">${files}</div>`;
  if (s.key === "screen" && d.screen) { const sc = d.screen;
    body += `<p style="margin-top:12px">${sc.universe.toLocaleString()} companies screened, ${sc.kept.toLocaleString()} passed the rules (market cap $300M to $10B, price over $5, no OTC, over $5M traded a day, real revenue). The best-looking ${sc.shortlist.length}:</p><div class="scroll"><table class="tbl"><thead><tr><th>Company</th><th class="r">Mkt cap</th><th class="r">Growth</th><th>Analysts</th><th>Result</th><th>Why</th></tr></thead><tbody>${sc.shortlist.map(r => `<tr><td><b>${esc(r.ticker)}</b> ${esc(r.name)}</td><td class="r">$${(r.market_cap / 1e9).toFixed(2)}B</td><td class="r">${pct(r.growth, 0)}</td><td><small>unknown</small></td><td><span class="tag u">${esc(r.result)}</span></td><td><small>${esc(r.why)}</small></td></tr>`).join("")}</tbody></table></div>${d.screen_csv ? `<div class="row2" style="margin-top:8px"><button class="btn sm" data-act="product" data-path="${esc(d.screen_csv)}" data-ext="csv">${I("sheet", 14)}All ${sc.universe.toLocaleString()} rows</button></div>` : ""}<p class="note">${sc.sources.map(esc).join(" · ")}</p>`; }
  if (s.key === "pitch" && st.pitch_id) body += `<button class="btn pri" data-act="room" data-id="${esc(st.pitch_id)}">${I("presentation", 15)}Start pitch meeting</button>`;
  if (s.key === "decision") body += `<p>Rosa proposes a size and shows her reasoning in the Pitch room. You approve, change it, watch or reject. You always have the final say.</p>${st.pitch_id ? `<button class="btn pri" data-act="room" data-id="${esc(st.pitch_id)}">${I("presentation", 15)}Open the decision</button>` : ""}`;
  main.innerHTML = top("Research pipeline", `This week: ${st.company || "screening"} · ${steps.filter(x => x.status === "done").length} of ${steps.length} steps done`, `<span class="chip">${I("cloud", 14)}Runs on GitHub every weekday morning</span>`) +
  (d.problems.length ? `<div class="banner err">${I("alert-triangle", 16)}${d.problems.map(esc).join(" · ")}</div>` : "") +
  `<div class="tl">${steps.map((x, k) => `<button class="st ${k === pipeStep ? "on" : ""} ${x.status === "working" ? "doing" : ""} ${x.status === "failed" ? "fail" : ""}" data-act="pstep" data-k="${k}"><span class="d">${esc(x.day)} · ${esc(x.who)}</span><b>${esc(x.name)}</b><span class="pb"><i style="width:${x.status === "done" ? 100 : x.pct}%"></i></span><span class="ss ${x.status === "done" ? "up" : x.status === "failed" ? "dn" : ""}">${lab(x)}</span></button>`).join("")}</div>
  <div class="card det">${body}</div>
  <div class="card" style="margin-top:16px"><div class="hd"><span class="ic">${I("history")}</span><h2>Past research weeks</h2></div><table class="tbl"><tbody>${d.weeks.map(w => `<tr class="click" data-act="pweek" data-w="${esc(w.week)}"><td>${esc(w.week)}</td><td><b>${esc(w.company || "screening")}</b></td><td>${w.decision ? `<span class="tag ${w.decision === "add" ? "u" : w.decision === "pass" ? "d" : "g"}">${esc(w.decision)}</span>` : ""}</td></tr>`).join("")}</tbody></table></div>`;
};
let roomId = "sample-KGS";
pages.pitch = async () => {
  const d = await api("/api/research"); const al = await api("/api/alerts");
  const watched = new Set(al.watched || []), real = (d.pitches || []).filter(p => !p.sample);
  const fresh = real.find(p => !watched.has(p.id) && !p.problems);
  main.innerHTML = top("Pitch room", "Mia pitches at the board, the team questions her, you decide") + (fresh ? `<div class="card newpitch" style="margin-bottom:14px"><span class="ic">${I("presentation", 20)}</span><div><b>New pitch ready: ${esc(fresh.company)} (${esc(fresh.ticker)})</b><small style="color:var(--mute);display:block">${esc(fresh.date)} · ${esc(fresh.rating || "")} · not watched yet</small></div><button class="btn pri" style="margin-left:auto" data-act="room" data-id="${esc(fresh.id)}">${I("play", 15)}Watch it now</button></div>` : "") +
    `<iframe class="roomf" title="Pitch room" src="/pitchroom?id=${encodeURIComponent(roomId)}" allow="autoplay"></iframe>
    <div class="card" style="margin-top:14px"><div class="hd"><span class="ic">${I("history")}</span><h2>All pitches</h2></div><table class="tbl"><tbody>${d.pitches.map(p => `<tr><td><b>${esc(p.ticker)}</b> ${esc(p.company)}${p.sample ? ' <span class="tag g">sample</span>' : ""}</td><td>${esc(p.date)}</td><td>${esc(p.rating || "")}</td><td>${watched.has(p.id) ? '<span class="tag u">watched</span>' : '<span class="tag n">not watched</span>'}</td><td class="r"><button class="btn sm ${p.id === roomId ? "pri" : ""}" data-act="room" data-id="${esc(p.id)}">${I("play", 14)}${p.id === roomId ? "Showing" : "Open"}</button></td></tr>`).join("")}</tbody></table></div>`;
};

/* ---------- Messages ---------- */
let chatData = {threads: [], names: {}}, chatPoll = null;
pages.chat = async () => {
  chatData = await api("/api/chat/threads");
  main.innerHTML = top("Messages", "Text your team like a group chat · powered by Claude on your Mac") + `<div class="chatw"><div class="thl" id="thl"></div><div class="cv" id="cv"></div></div>`;
  threadList(); await openThread(thread, true);
};
function threadList() {
  const tl = chatData.threads, g = tl.filter(t => t.group), p = tl.filter(t => !t.group);
  const row = t => `<button class="th ${t.id === thread ? "on" : ""}" data-act="thread" data-id="${t.id}">${t.group ? `<span class="grp">${I(t.icon, 20)}</span>` : `<span class="av ${avCls(t.role)}">${letter(t.role)}</span>`}<span><b>${esc(t.name)}</b><small>${t.typing ? esc(chatData.names[t.typing]) + " is typing…" : esc(t.last || (t.group ? t.members.map(m => chatData.names[m]).join(", ") : "Say hi"))}</small></span>${t.unread && t.id !== thread ? `<span class="ub">${t.unread}</span>` : "<span></span>"}</button>`;
  $("#thl").innerHTML = `<button class="btn newg" data-act="newgroup">${I("plus", 15)}New group</button><div class="lab">Groups</div>${g.map(row).join("")}<div class="lab">Private chats</div>${p.map(row).join("")}`;
  icons();
}
async function openThread(id, scroll) {
  thread = id;
  const d = await api("/api/chat/thread?id=" + encodeURIComponent(id));
  const t = chatData.threads.find(x => x.id === id) || {name: "", group: false};
  const names = d.names, g = d.group;
  const sub = g ? g.members.map(m => names[m] + (m === g.lead ? " (lead)" : "")).join(", ") : "replies in about a minute";
  let lastDay = "";
  const msgs = d.messages.map(m => {
    const dt = new Date(m.ts * 1000), day = dt.toDateString(), time = dt.toLocaleTimeString("en-US", {hour: "numeric", minute: "2-digit"});
    const sep = day !== lastDay ? `<div class="day">${dt.toLocaleDateString("en-US", {weekday: "long", month: "short", day: "numeric"})}</div>` : ""; lastDay = day;
    if (m.from === "jake") return sep + `<div class="m me"><div class="tl"><div class="bub">${esc(m.text)}</div><span class="tm">${time}</span></div></div>`;
    const att = (m.attachments || []).map(a => { const ext = a.split(".").pop(); return `<div class="att" data-act="product" data-path="${esc(a)}" data-ext="${esc(ext)}">${I(ext === "xlsx" ? "file-spreadsheet" : ext === "csv" ? "sheet" : "file-text", 16)}${esc(a.split("/").pop())}</div>`; }).join("");
    const err = m.error ? `<div class="note2">${I("alert-circle", 14)}${m.error === "usage" ? "Claude usage limit" : "Didn't go through"}<button class="btn sm" data-act="retry" style="margin-left:6px">${I("rotate-cw", 13)}Retry</button></div>` : "";
    return sep + `<div class="m"><span class="av ${avCls(m.from)}">${letter(m.from)}</span><div class="tl"><div class="bub bot ${m.error ? "err" : ""}">${g ? `<span class="who">${esc(names[m.from] || m.from)}</span>` : ""}${md(m.text).replace('<p class="lead">', "<p>")}${att}${err}</div><span class="tm">${time}</span></div></div>`;
  }).join("");
  const typingLine = d.typing ? `<div class="typing">${I("more-horizontal", 16)}${esc(names[d.typing])} is typing…</div>` : "";
  const cv = $("#cv"); if (!cv) return;
  const ms = cv.querySelector(".msgs"), atBottom = !ms || ms.scrollHeight - ms.scrollTop - ms.clientHeight < 60, draft = cv.querySelector("#msg") ? cv.querySelector("#msg").value : "";
  cv.innerHTML = `<div class="ch">${g ? `<span class="grp">${I(g.icon, 20)}</span>` : `<span class="av ${avCls(id.slice(3))}">${letter(id.slice(3))}</span>`}<div><b>${esc(t.name || (g && g.name))}</b><small>${esc(sub)}</small></div>${g ? `<button class="btn sm gear" data-act="groupset">${I("settings", 15)}Group settings</button>` : ""}</div>
  <div class="msgs">${msgs || `<p class="empty" style="align-self:center">${g ? "Post here and the right people answer. Use @name to ask someone directly." : "Text " + esc(t.name) + " anything about their work."}</p>`}${typingLine}</div>
  ${g ? `<div class="hint">${esc(names[g.lead])} answers by default · @mention to pick someone · at most 3 replies</div>` : ""}
  <form class="comp" id="comp"><input id="msg" placeholder="Message ${esc(t.name || "")}…" aria-label="Message" autocomplete="off"><button class="send" aria-label="Send">${I("send", 18)}</button></form>`;
  const input = cv.querySelector("#msg"); input.value = draft;
  icons();
  const box = cv.querySelector(".msgs"); if (scroll || atBottom) box.scrollTop = box.scrollHeight;
  if (scroll) input.focus();
  await api("/api/chat/read", {thread: id});
  const tt = chatData.threads.find(x => x.id === id); if (tt) tt.unread = 0;
  clearTimeout(chatPoll); chatPoll = setTimeout(pollChat, d.typing ? 1500 : 5000);
}
async function pollChat() {
  if (page !== "chat") return;
  chatData = await api("/api/chat/threads"); threadList();
  const focused = document.activeElement && document.activeElement.id === "msg";
  await openThread(thread, false); if (focused) $("#msg") && $("#msg").focus();
  loadShell();
}
function groupForm(g) {
  const roles = Object.keys(chatData.names), ic = ["users", "building-2", "zap", "landmark", "shield-check", "trending-up", "flask-conical", "file-spreadsheet", "graduation-cap", "star", "briefcase", "telescope"];
  openModal(`<h2>${g ? "Group settings" : "New group"}</h2><p class="empty">The lead answers by default. Others join when a message is about their work, or when you @mention them.</p>
  <div class="form"><label>Name<input class="f" id="gname" value="${esc(g ? g.name : "")}" maxlength="40"></label>
  <label>Icon<select id="gicon">${ic.map(x => `<option ${g && g.icon === x ? "selected" : ""}>${x}</option>`).join("")}</select></label>
  <label>Members<div class="checkrow">${roles.map(r => `<label><input type="checkbox" class="gm" value="${r}" ${g && g.members.includes(r) ? "checked" : ""}>${esc(chatData.names[r])}</label>`).join("")}</div></label>
  <label>Lead<select id="glead">${roles.map(r => `<option value="${r}" ${g && g.lead === r ? "selected" : ""}>${esc(chatData.names[r])}</option>`).join("")}</select></label>
  <div class="row2"><button class="btn pri" data-act="gsave" data-id="${g ? esc(g.id) : ""}">${I("check", 15)}Save</button>${g ? `<button class="btn" data-act="gdel" data-id="${esc(g.id)}">${I("trash-2", 15)}Delete group</button>` : ""}</div></div>`);
}

/* ---------- pop-ups ---------- */
async function showProduct(path, ext) {
  if (ext === "xlsx") { await api("/api/open", {path}); toast("Opening in Excel…"); return; }
  const d = await api("/api/file?path=" + encodeURIComponent(path));
  if (d.error) return toast(d.error);
  const body = d.ext === "csv" ? csvTable(d.text) : md(d.text);
  openModal(`<p class="note" style="margin:0 0 8px">${esc(d.path)}</p>${body}<div class="row2" style="margin-top:14px"><button class="btn" data-act="open" data-path="${esc(d.path)}">${I("external-link", 15)}Open in its Mac app</button></div>`);
}
function csvTable(text) {
  const rows = text.split("\n").filter(l => l && !l.startsWith("#")).map(l => l.split(","));
  if (!rows.length) return "";
  return `<div class="scroll"><table class="tbl"><thead><tr>${rows[0].map(c => `<th>${esc(c)}</th>`).join("")}</tr></thead><tbody>${rows.slice(1).map(r => `<tr>${r.map(c => `<td>${esc(c)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
}
async function showStrategy(label) {
  const d = await api("/api/strategy?label=" + encodeURIComponent(label)); if (d.error) return toast(d.error);
  openModal(`<h2>${esc(d.label)}</h2><p class="empty">Pretend balance at the start of today: <b>${money(d.slice, 0)}</b> · ${esc(d.status)}</p>
  <p><b>Its rules, in plain words:</b> ${esc(d.rules)}</p>
  ${d.spy.length ? `<div class="hd" style="margin-top:12px"><span class="ic">${I("line-chart")}</span><h2>Today: SPY with this strategy's buys (green) and sells (red)</h2></div><svg class="chart" id="schart"></svg>` : ""}
  ${d.days.length ? `<div class="hd" style="margin-top:12px"><span class="ic">${I("bar-chart-3")}</span><h2>Each day's result</h2></div><div class="bars">${barCols(d.days)}</div><div class="legend">${d.days.map(x => `<span>${dayLabel(x[0])}: <b class="${cls(x[1])}">${pct(x[1])}</b></span>`).join("")}</div>` : ""}
  <div class="hd" style="margin-top:14px"><span class="ic">${I("repeat")}</span><h2>Its trades (newest first)</h2></div>
  ${d.trades.length ? `<div class="scroll" style="max-height:300px;overflow-y:auto"><table class="tbl"><thead><tr><th>Time</th><th>Stock</th><th>Action</th><th class="r">Shares</th><th class="r">Price</th></tr></thead><tbody>${d.trades.map(t => `<tr><td>${esc(t.time)}</td><td>${esc(t.stock)}</td><td><span class="tag ${t.action === "buy" ? "u" : "d"}">${t.action}</span></td><td class="r">${(+t.shares).toFixed(4).replace(/\.?0+$/, "")}</td><td class="r">${money(t.price)}</td></tr>`).join("")}</tbody></table></div>` : `<p class="empty">No trades yet.</p>`}`);
  if (d.spy.length) {
    const lab = d.spy.map(x => x[0]), idx = Object.fromEntries(lab.map((t, i) => [t, i]));
    const ser = [{data: d.spy.map(x => x[1]), color: "var(--gold)", w: 2.5}];
    ser.marks = d.marks.filter(m => m[0] in idx).map(m => ({i: idx[m[0]], v: m[1], buy: m[2] === "buy"}));
    lineChart($("#schart"), ser, lab, v => "$" + v.toFixed(2), false);
  }
}
function barCols(days) {
  const mx = Math.max(0.0001, ...days.map(x => Math.abs(x[1])));
  return days.map(x => `<div title="${esc(x[0])}: ${pct(x[1])}" style="height:${Math.max(2, Math.abs(x[1]) / mx * 100)}%;background:var(${x[1] >= 0 ? "--up" : "--dn"})"></div>`).join("");
}

/* ---------- shell, navigation, refresh, updates ---------- */
function errBox(e) { main.innerHTML = top("Something went wrong", "") + `<div class="banner err">${I("alert-triangle", 16)}${esc(e)}</div>`; icons(); }
let ro = null;
function observe(fn) { if (ro) ro.disconnect(); ro = new ResizeObserver(fn); const c = $("#chart"); if (c) ro.observe(c); }
async function loadShell() {
  shell = await api("/api/shell"); if (shell.error) return;
  const set = (id, n) => { const e = $(id); e.textContent = n || ""; e.style.display = n ? "" : "none"; };
  set("#ct-hq", shell.new_products); set("#ct-chat", shell.unread); set("#ct-swift", shell.swift_new);
  set("#ct-pipe", shell.pipeline ? `${shell.pipeline.done}/${shell.pipeline.total}` : "");
  const c = shell.cloud || {}; $("#cloud-dot").className = "live " + (c.ok === true ? "" : c.ok === false ? "off" : "unk");
  $("#cloud-text").textContent = "Paper account · " + (c.text || "");
  const b = $("#banner"), parts = [];
  if (shell.update && !shell.update.ok) parts.push(`<div class="banner ${/skipped: local/.test(shell.update.text) ? "" : "err"}">${I("info", 16)}${esc(shell.update.text)}<button class="btn sm" data-act="dismiss">OK</button></div>`);
  if (shell.restart_needed || (webV && shell.version_web !== webV)) parts.push(`<div class="banner">${I("sparkles", 16)}New version, click to reload<button class="btn sm pri" data-act="reload">Reload</button></div>`);
  b.innerHTML = parts.join(""); icons();
}
let webV = null, busy = false;
async function show(p, keep) {
  page = p; document.querySelectorAll("#nav button").forEach(b => b.dataset.p === p ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current"));
  if (!keep) main.innerHTML = `<div class="loading">Loading…</div>`;
  busy = true;
  try { await pages[p](); } catch (e) { errBox(String(e)); }
  busy = false; lastLoad = Date.now(); icons();
  if (["chat", "pipe", "pitch"].includes(p)) loadAlerts(await api("/api/alerts/opened", {page: p})); else loadAlerts(alertsData);
}
async function reload() {
  if (shell.restart_needed) { await api("/api/restart", {}); toast("Reopening with the new version…"); return; }
  location.reload();
}
document.addEventListener("click", async e => {
  if (!e.target.closest("#apanel") && !e.target.closest(".bell")) $("#apanel").hidden = true;
  const nav = e.target.closest("#nav button"); if (nav) { show(nav.dataset.p); return; }
  const el = e.target.closest("[data-act]"); if (!el) { if (e.target === modal) closeModal(); return; }
  const a = el.dataset.act;
  if (a === "close") closeModal();
  else if (a === "refresh") { await api("/api/refresh", {}); await loadShell(); show(page, true); toast("Refreshed"); }
  else if (a === "copy") { await api("/api/copy", {text: el.dataset.text}); toast("Copied " + (el.dataset.text.length > 30 ? "the question" : el.dataset.text)); }
  else if (a === "product") showProduct(el.dataset.path, el.dataset.ext);
  else if (a === "open") { const r = await api("/api/open", {path: el.dataset.path}); toast(r.error || "Opening…"); }
  else if (a === "hqchat") { await api("/api/hqchat", {}); toast("Opening the HQ chat in your browser…"); }
  else if (a === "terminal") { await api("/api/terminal", {}); toast("Opening Terminal…"); }
  else if (a === "strategy") showStrategy(el.dataset.label);
  else if (a === "stab") { swiftTab = el.dataset.k; $("#stab").innerHTML = swiftView(pages.swift.data); el.parentNode.querySelectorAll("button").forEach(b => b.classList.toggle("on", b === el)); icons(); }
  else if (a === "ssort") { pages.swift.sSort = el.dataset.k; $("#stab").innerHTML = swiftView(pages.swift.data); icons(); }
  else if (a === "sort") { const k = el.dataset.k; swiftSort = {k, d: swiftSort.k === k ? -swiftSort.d : (k === "rank" || k === "label" ? 1 : -1)}; show("swift", true); }
  else if (a === "nav") show(el.dataset.p);
  else if (a === "goto") { thread = el.dataset.thread; show("chat"); }
  else if (a === "askq") { thread = "dm-quinn"; await show("chat"); $("#msg").value = `How is ${el.dataset.label} doing, and why?`; $("#msg").focus(); }
  else if (a === "thread") openThread(el.dataset.id, true).then(threadList);
  else if (a === "retry") { await api("/api/chat/retry", {thread}); setTimeout(() => openThread(thread, true), 400); }
  else if (a === "newgroup") groupForm(null);
  else if (a === "groupset") { const d = await api("/api/chat/thread?id=" + thread); groupForm(d.group); }
  else if (a === "gsave") { const members = [...document.querySelectorAll(".gm:checked")].map(x => x.value);
    const r = await api("/api/chat/group", {id: el.dataset.id || undefined, name: $("#gname").value, icon: $("#gicon").value, members, lead: $("#glead").value});
    if (r.error) return toast(r.error); closeModal(); thread = r.group.id; show("chat"); toast("Group saved"); }
  else if (a === "gdel") { if (!confirm("Delete this group? Its messages stay saved on this Mac.")) return; await api("/api/chat/group", {id: el.dataset.id, delete: true}); closeModal(); thread = "g-hq"; show("chat"); }
  else if (a === "week") { const d = pages.learn.data, n = +el.dataset.n; const done = d.weeks.filter(w => w.done).map(w => w.n); const next = done.includes(n) ? done.filter(x => x !== n) : done.concat(n); await api("/api/learning", {weeks_done: next}); show("learn", true); }
  else if (a === "update") checkUpdate();
  else if (a === "bell") { const p = $("#apanel"); p.hidden = !p.hidden; if (!p.hidden) renderPanel(); }
  else if (a === "aallread") loadAlerts(await api("/api/alerts/read", {}));
  else if (a === "alink") { $("#apanel").hidden = true; await api("/api/alerts/read", {ids: [el.dataset.id]}); await api("/api/alerts/dismiss", {id: el.dataset.id}); goLink(el.dataset.link); loadAlerts(); }
  else if (a === "adismiss") loadAlerts(await api("/api/alerts/dismiss", {id: el.dataset.id}));
  else if (a === "settings") openModal(`<h2>Settings</h2><p class="empty">Swift &amp; Steady keeps everything on this Mac. Alerts show only inside the app: no pop-ups, sounds or emails.</p><details style="margin-top:14px"><summary style="cursor:pointer;color:var(--mute)">Testing</summary><div class="row2" style="margin-top:10px"><button class="btn" data-act="atest">${I("bell-plus", 15)}Send test alerts</button><button class="btn" data-act="aclear">${I("trash-2", 15)}Clear test alerts</button></div></details>`);
  else if (a === "atest") { const r = await api("/api/alerts/test", {}); closeModal(); loadAlerts(r); toast(`${r.added} test alerts sent`); }
  else if (a === "aclear") { const r = await api("/api/alerts/cleartest", {}); closeModal(); loadAlerts(r); toast(`${r.removed} test alerts cleared`); }
  else if (a === "confirm") { const r = await api("/api/fund/confirm", {ticker: el.dataset.t}); toast(r.error || r.text); if (!r.error) show("portfolio", true); }
  else if (a === "room") { roomId = el.dataset.id; show("pitch"); }
  else if (a === "pstep") { pipeStep = +el.dataset.k; show("pipe", true); }
  else if (a === "pweek") { pipeWeek = el.dataset.w; pipeStep = null; show("pipe"); }
  else if (a === "nextresearch") { const r = await api("/api/research/next", {}); toast(r.text); }
  else if (a === "voice") { await api("/api/voices", {who: el.dataset.who, engine: el.dataset.engine}); toast(`${el.dataset.who}: ${el.dataset.engine} voice`); show("team", true); }
  else if (a === "dismiss") $("#banner").innerHTML = "";
  else if (a === "reload") reload();
});
document.addEventListener("change", e => {
  const el = e.target;
  if (el.dataset.act === "rankday") { rankDay = el.value; show("swift", true); }
  if (el.dataset.act === "libf") { libF[el.dataset.k] = el.value; libRows(); }
});
document.addEventListener("input", e => { if (e.target.id === "libq") { libF.q = e.target.value; libRows(); } });
document.addEventListener("submit", async e => {
  if (e.target.id !== "comp") return; e.preventDefault();
  const i = $("#msg"), text = i.value.trim(); if (!text) return; i.value = "";
  const r = await api("/api/chat/send", {thread, text}); if (r.error) { toast(r.error); i.value = text; return; }
  await openThread(thread, true); chatData = await api("/api/chat/threads"); threadList();
});
document.addEventListener("keydown", e => {
  if (e.key === "Escape" && !modal.hidden) closeModal();
  if (e.metaKey && e.key.toLowerCase() === "r") { e.preventDefault(); reload(); }
});
setInterval(() => loadAlerts(), 60000);
setInterval(async () => { await loadShell(); if (!busy && modal.hidden && page !== "chat" && page !== "pitch") show(page, true); }, 60000);
setInterval(() => { const u = document.querySelector(".upd"); if (u) { const m = Math.round((Date.now() - lastLoad) / 60000); u.lastChild.textContent = "Updated " + (m < 1 ? "just now" : m + " min ago"); } }, 15000);
async function checkUpdate() {
  toast("Checking for updates…");
  const r = await api("/api/update", {});
  if (r.ok && r.changed) { if (r.restart_needed) return api("/api/restart", {}); return location.reload(); }
  await loadShell(); toast(r.text);
}
window.ssReload = reload; window.ssUpdate = checkUpdate;
(async () => { await loadShell(); await loadAlerts(); webV = shell.version_web; show("fund"); })();
})();
