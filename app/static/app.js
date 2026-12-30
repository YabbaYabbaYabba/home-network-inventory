"use strict";
/* Network Inventory front end: no frameworks, no third-party code. */

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const ICONS = {
  router: "M3 15a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v3a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2zM7 16.5h.01M11 16.5h.01M8 13 6 6M16 13l2-7",
  server: "M4 3.5h16v7H4zM4 13.5h16v7H4zM8 7h.01M8 17h.01",
  laptop: "M5 5h14v10H5zM2 19h20",
  phone: "M8 2h8a2 2 0 0 1 2 2v16a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2zM11 18h2",
  tv: "M3 5h18v12H3zM8 21h8M12 17v4",
  bulb: "M9 18h6M10 22h4M12 2a7 7 0 0 0-4 12.7V16h8v-1.3A7 7 0 0 0 12 2z",
  camera: "M3 7h4l2-3h6l2 3h4v12H3zM12 16.5a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7z",
  printer: "M6 9V3h12v6M6 18H4v-7h16v7h-2M6 14h12v7H6z",
  question: "M9.1 9a3 3 0 0 1 5.8 1c0 2-3 3-3 3M12 17h.01M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20z",
  globe: "M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM2 12h20M12 2a15 15 0 0 1 0 20M12 2a15 15 0 0 0 0 20",
  wifi: "M5 12.5a10 10 0 0 1 14 0M8.5 16a5 5 0 0 1 7 0M2 9a15 15 0 0 1 20 0M12 19.5h.01",
  bell: "M6 16V11a6 6 0 0 1 12 0v5l2 2H4zM10 21h4",
  open: "M14 4h6v6M20 4l-9 9M18 14v6H4V6h6",
  power: "M12 3v9M6.5 7a8 8 0 1 0 11 0",
  wired: "M4 4h16v11H4zM8 15v5h8v-5M8 8v3M12 8v3M16 8v3",
  box: "M3 7l9-4 9 4v10l-9 4-9-4zM3 7l9 4 9-4M12 11v10",
  washer: "M5 3h14v18H5zM8 6h.01M11 6h.01M12 18a4 4 0 1 0 0-8 4 4 0 0 0 0 8z",
  sofa: "M5 11V7a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v4M3 11a2 2 0 0 1 4 0v3h10v-3a2 2 0 0 1 4 0v7H3zM6 18v2M18 18v2",
  tool: "M14.5 6.5a4 4 0 0 1 5-3l-2.5 2.5 1 2 2 1L22.5 6.5a4 4 0 0 1-5.5 5L8 20.5a2 2 0 0 1-4-4L13 8a4 4 0 0 1 1.5-1.5z",
  cup: "M4 8h13v6a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5zM17 9h2a2 2 0 0 1 0 5h-2M8 2v3M12 2v3",
  leaf: "M5 19c0-9 5-14 15-14 0 10-5 15-13 13M5 21c1-5 4-8 9-10",
  bike: "M6 19a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM18 19a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM6 15l4-7h6l2 7M10 8l3 7H6M9 5h3M16 8l-1-3h3",
  gem: "M6 4h12l4 6-10 11L2 10zM2 10h20M9 10l3 11 3-11-3-6z",
  mesh: "M3 15a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v3a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2zM12 13V8M8.5 6.5a5 5 0 0 1 7 0M6 4a8.5 8.5 0 0 1 12 0",
};
const svgIcon = (k, color) => `<svg viewBox="0 0 24 24" stroke="${esc(color || "currentColor")}"><path d="${ICONS[k] || ICONS.question}"/></svg>`;

const S = {
  state: null, version: null, live: null, view: "home", from: "home", sel: null, edit: false, full: null, failed: new Set(), folds: {},
  filter: "all", groupBy: "type", layoutAs: "list", only: null, sort: { k: "name", dir: 1 }, allTodo: false, print: null,
  evFilter: "important", act: { q: "", mac: "", extra: [], more: null, token: 0 }, openRuns: new Set(), drafts: {},
  hidden: new Set(), showOffline: false, labels: true, ips: false, traffic: true, hover: null, wifi: null,
};
const byMac = () => Object.fromEntries((S.state?.devices || []).map((d) => [d.mac, d]));
const groupInfo = (id) => (S.state?.groups || []).find((g) => g.id === id) || { id, label: id, color: "#94a3b8", icon: "question" };
const iconFor = (d) => (d.is_router ? "router" : d.mesh_node ? "mesh" : groupInfo(d.group).icon);

// ------------------------------------------------------------------ formatting
function fmtRate(bps) {
  if (bps == null) return "–";
  const m = bps / 1e6;
  if (m >= 100) return m.toFixed(0);
  if (m >= 10) return m.toFixed(1);
  if (m >= 0.01) return m.toFixed(2);
  return "0";
}
const mbps = (bps) => (bps || 0) / 1e6;
function ago(ts) {
  if (!ts) return "never";
  const s = Date.now() / 1000 - ts;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  return `${Math.floor(s / 86400)} d ago`;
}
function when(ts) {
  if (!ts) return "–";
  const d = new Date(ts * 1000), now = new Date();
  if (d.toDateString() === now.toDateString()) return clock(ts);
  return `${d.toLocaleDateString("en-GB", { day: "numeric", month: "short" })} ${clock(ts)}`;
}
const clock = (ts) => new Date(ts * 1000).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
function dayName(ts) {
  const d = new Date(ts * 1000), y = new Date();
  if (d.toDateString() === y.toDateString()) return "Today";
  y.setDate(y.getDate() - 1);
  if (d.toDateString() === y.toDateString()) return "Yesterday";
  return d.toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" });
}
const connLabel = (c) => (c === "wired" ? "Wired" : c ? c + " Wi-Fi" : "–");
// How a device really connects: the router calls everything behind an extender "wired".
function linkLabel(d) {
  const p = d.via && byMac()[d.via];
  if (p) return `Through ${p.name}`;
  return d.indirect ? "Probably through an extender" : connLabel(d.conn);
}
const active = () => S.state.devices.filter((d) => !d.retired);
const macNow = (d) => d.active_mac || d.mac;
// Wi-Fi signal in dBm: closer to 0 is stronger. Below about -75 most devices start to struggle.
const WEAK = -75, VERY_WEAK = -85;
const signalOf = (d) => (d.online && d.conn !== "wired" && d.rssi < 0 ? d.rssi : null);
const isWeak = (d) => !d.retired && signalOf(d) !== null && signalOf(d) <= WEAK;
const plural = (n, one, many) => `${n} ${n === 1 ? one : many || one + "s"}`;
const GONE_DAYS = 14;
const isGone = (d) => !d.online && !d.retired && !d.is_router && Date.now() / 1000 - (d.last_seen || d.first_seen) > GONE_DAYS * 86400;
const ROOMS = ["Living room", "Kitchen", "Bedroom", "Bathroom", "Office", "Hall", "Garage", "Garden", "Loft"];
const used = (k) => [...new Set([...S.state.devices, ...S.state.items].map((d) => d[k]).filter(Boolean))].sort((a, b) => a.localeCompare(b));

// ------------------------------------------------------------------ API
async function api(path, body) {
  const opt = body === undefined ? {} : {
    method: "POST", body: JSON.stringify(body),
    headers: { "Content-Type": "application/json", "X-Requested-With": "inventory" },
  };
  const r = await fetch(path, opt);
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || `HTTP ${r.status}`);
  return j;
}

async function loadState(force) {
  try {
    const j = await api(`/api/state${S.version && !force ? `?v=${S.version}` : ""}`);
    if (j.unchanged) {
      S.state.router = j.router; S.state.scan = j.scan;
    } else {
      S.state = j; S.version = j.version;
    }
    render();
  } catch (e) {
    $("#banners").innerHTML = `<div class="banner">Can't reach the app on the NAS. Trying again…</div>`;
  }
}

async function loadLive() {
  if (!LIVE.includes(S.view) || document.hidden) return;
  try {
    S.live = await api("/api/live");
    recordHistory(S.live.ifaces);
    applyLive();
  } catch (e) { /* keep last */ }
}

// ------------------------------------------------------------------ top-level render
function render() {
  if (!S.state) return;
  renderBanners();
  renderChoices();
  ({ home: renderHome, check: renderCheck, things: renderThings, map: renderMap, tidy: renderReview, settings: renderRouter, labels: renderLabels, activity: () => {
    renderEvents();
    // keep a search current too, unless older pages have been opened
    if (filtered() && !S.act.paged && S.act.version !== S.version) fetchEvents().then(renderEvents, () => {});
  } })[S.view]();
  if (S.sel && !$("#sheet").hidden) refreshSheetHeader();
  $("#footer").textContent = `Updated ${when(S.state.now)}`;
}

function renderBanners() {
  const st = S.state, r = st.router, sc = st.scan;
  const out = [];
  if (r.cert_pending) {
    out.push(`<div class="banner"><b>The router's certificate changed.</b> New SHA-256 fingerprint:<div class="mono">${esc(r.cert_pending)}</div>
      ${r.cert_fixed ? "It is pinned with ROUTER_CERT_SHA256 in .env, so update that after checking." :
        `Check it in the router (Administration → System → HTTPS certificate) before trusting it.<br><button class="btn small" data-act="trust">Trust new certificate</button>`}</div>`);
  } else if (r.paused) {
    out.push(`<div class="banner warn">Router reading is paused until ${esc(when(r.paused_until))}, so you can log in to the router's web page. <button class="btn small" data-act="resume">Resume now</button></div>`);
  } else if (r.ok === false && r.error) {
    const retry = r.next_try > Date.now() / 1000 ? ` Next try ${esc(when(r.next_try))}.` : "";
    out.push(`<div class="banner">${esc(r.error)}${retry} <button class="btn small" data-act="resume">Retry now</button></div>`);
  }
  if (sc.error) out.push(`<div class="banner warn">${esc(sc.error)}</div>`);
  if (!st.baseline) out.push(`<div class="banner info">Building the first inventory. You can start naming devices already.</div>`);
  $("#banners").innerHTML = out.join("");
}

document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-act]");
  if (!b) return;
  const act = b.dataset.act;
  b.disabled = true;
  try {
    if (act === "trust") await api("/api/router", { action: "trust_cert" });
    if (act === "resume") await api("/api/router", { action: "resume" });
    if (act === "pause") await api("/api/router", { action: "pause", minutes: 15 });
    if (act === "alert-save") { await api("/api/settings", { alert_webhook: $("#hook").value }); $("#hook").value = ""; }
    if (act === "line-save") { await api("/api/settings", { line_monitor: $("#line-url").value }); $("#line-url").blur(); }
    if (act === "alert-remove" && confirm("Stop sending alerts to this address?")) await api("/api/settings", { alert_webhook: "" });
    if (act === "alert-test") { await api("/api/settings", { action: "test" }); b.textContent = "Sent"; await new Promise((r) => setTimeout(r, 1500)); }
    if (act === "settings-reset" && confirm("Go back to the settings in .env, including its alert address?")) await api("/api/settings", { action: "reset" });
    if (act === "unwatch") await api(`/api/device/${b.dataset.mac}`, { watch: false });
    if (act === "scan") await api("/api/router", { action: "scan" });
    if (act === "keep") await saveDraft(b.dataset.mac);
    if (act === "same") await api(`/api/device/${b.dataset.mac}/merge`, { into: b.dataset.into });
    if (act === "retire") await api(`/api/device/${b.dataset.mac}`, { retired: true });
    if (act === "older") await loadOlder();
    if (act === "approve-all" && confirm("Do you recognise every new device in this list?")) await api("/api/approve-all", {});
  } catch (err) { alert(err.message); }
  b.disabled = false;
  await loadState(true);
});

// ------------------------------------------------------------------ views
// Home, Things and Map are the tabs. The others open from one of them and have a Back button.
const TITLES = { home: "Home", things: "Things", map: "Map", check: "What's wrong?", tidy: "To sort out", activity: "Activity", settings: "Settings", labels: "Print labels" };
const TABS = ["home", "things", "map"];
const LIVE = ["things", "map"]; // views that show traffic

function showView(v) {
  if (!TABS.includes(v) && TABS.includes(S.view)) S.from = S.view;
  S.view = v;
  const tab = TABS.includes(v) ? v : S.from;
  $$("#tabs button").forEach((b) => { b.classList.toggle("on", b.dataset.view === tab); b.dataset.view === v ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current"); });
  $$(".view").forEach((el) => (el.hidden = el.id !== `view-${v}`));
  $("#title").textContent = TITLES[v];
  $("#back").hidden = TABS.includes(v);
  $("#gear").hidden = v === "settings";
  // a reload stays where you were, a new visit starts on Home
  try { sessionStorage.setItem("view", v); } catch (e) { /* private mode */ }
  if (v === "map") S.fitNext = true;
  render();
  if (LIVE.includes(v)) loadLive();
}
function goTo(v) { showView(v); scrollTo(0, 0); }
$("#tabs").addEventListener("click", (e) => {
  const b = e.target.closest("button");
  if (!b) return;
  if (b.dataset.view === "things") showOnly(null);
  goTo(b.dataset.view);
});
$("#back").onclick = () => goTo(S.from || "home");

// links between views: data-go = view, data-filter = what to show there, data-room / data-type = only that one, data-to = where to scroll
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-go]");
  if (!b) return;
  const { go, filter, room, type, to, device } = b.dataset;
  if (go === "things") {
    showOnly(room != null ? { k: "room", v: room, label: room || "No room yet" } : type ? { k: "type", v: type, label: groupInfo(type).label } : null);
    S.filter = filter || "all";
    $("#search").value = "";
  }
  if (go === "activity") setActivityFilter({ mac: device || "", q: "" });
  if (device) closeSheet();
  goTo(go);
  if (to) $(to).scrollIntoView({ behavior: "smooth" });
});

// ------------------------------------------------------------------ HOME
const names = (l, n = 3) => {
  const a = l.slice(0, n).map((d) => d.name), more = l.length - a.length;
  if (more) return `${a.join(", ")} and ${more} more`;
  return a.length > 1 ? `${a.slice(0, -1).join(", ")} and ${a[a.length - 1]}` : a.join("");
};
const isPoor = (d) => d.approved && d.poor_name && !isGone(d);

// What is worth doing something about, most important first. c: bad, warn or info (it can wait).
function todo() {
  const all = active(), out = [];
  for (const d of all.filter((d) => d.down && d.watch)) out.push({ icon: iconFor(d), c: "bad", t: `${d.name} is offline`, s: `Last seen ${ago(d.last_seen)}`, go: `data-open="${d.mac}"` });
  const fresh = all.filter((d) => !d.approved).sort((a, b) => b.first_seen - a.first_seen);
  if (fresh.length === 1) out.push({ icon: "question", c: "warn", t: `Do you know “${fresh[0].name}”?`, s: `New on your network, ${when(fresh[0].first_seen)}`, go: `data-open="${fresh[0].mac}"` });
  else if (fresh.length) out.push({ icon: "question", c: "warn", t: `${fresh.length} new devices`, s: names(fresh), go: 'data-go="tidy"' });
  for (const d of all.filter((d) => d.approved && maybeSame(d).length)) out.push({ icon: "question", c: "info", t: `Did you already have “${d.name}”?`, s: `It could be ${names(maybeSame(d))} with a new address`, go: `data-open="${d.mac}"` });
  for (const d of all.filter((d) => d.fix)) {
    const f = d.fix, [t, c] = f.on ? ["", "info"] : FIX_SAYS[f.result];
    out.push({ icon: "wifi", c, t: f.on ? `Checking a fix: ${d.name}` : `${d.name}: ${t.charAt(0).toLowerCase() + t.slice(1)}`, s: f.on ? soFar(f) : FIX_DID[f.kind], go: `data-open="${d.mac}"` });
  }
  // weak Wi-Fi is about a place more than a device, so a room gets one line
  const spots = new Map();
  for (const d of all.filter((d) => isWeak(d) && !d.fix).sort((a, b) => a.rssi - b.rssi)) spots.set(d.room || d.mac, [...(spots.get(d.room || d.mac) || []), d]);
  for (const l of spots.values()) {
    out.push(l.length > 1 ? { icon: "wifi", c: "warn", t: `Weak Wi-Fi: ${l[0].room}`, s: `Affects ${names(l)}`, go: `data-go="things" data-filter="weak" data-room="${esc(l[0].room)}"` }
      : { icon: "wifi", c: "warn", t: `${l[0].name} has weak Wi-Fi`, s: l[0].room || connLabel(l[0].conn), go: `data-open="${l[0].mac}"` });
  }
  for (const t of owned()) {
    const w = warranty(t.own);
    if (w && w.n >= 0 && w.n <= 30) out.push({ icon: "box", c: "info", t: `${t.name}: warranty ends ${w.n ? `in ${plural(w.n, "day")}` : "today"}`, s: "Worth a check before it runs out", go: `data-open="${t.ref}"` });
  }
  const odd = all.filter(isOdd);
  if (odd.length === 1) out.push({ icon: "wired", c: "info", t: `How does ${odd[0].name} connect?`, s: "It is probably on an extender or powerline adapter", go: `data-open="${odd[0].mac}" data-edit="1"` });
  else if (odd.length) out.push({ icon: "wired", c: "info", t: `${odd.length} devices are probably on an extender`, s: names(odd), go: 'data-go="things" data-filter="odd"' });
  const poor = all.filter(isPoor), gone = all.filter((d) => d.approved && isGone(d));
  if (poor.length + gone.length) out.push({ icon: "bulb", c: "info", t: `${plural(poor.length + gone.length, "device")} to tidy up`, s: [poor.length && `${poor.length} to name`, gone.length && `${gone.length} not seen for two weeks`].filter(Boolean).join(", "), go: `data-go="tidy" data-to="${poor.length ? "#names-card" : "#gone-card"}"` });
  return out;
}

const SHOWN = 3;
function renderHome() {
  const st = S.state, all = active(), r = st.router, list = todo(), on = all.filter((d) => d.online).length;
  const down = all.filter((d) => d.down && d.watch), urgent = list.filter((i) => i.c === "bad" || i.c === "warn");
  const [cls, title] = r.ok === false && !r.paused ? ["bad", "Can't reach the router"]
    : down.length ? ["bad", down.length === 1 ? `${down[0].name} is offline` : `${down.length} important devices are offline`]
    : r.paused ? ["warn", "Paused for now"]
    : r.ok == null ? ["", "Connecting…"]
    : st.scan.error ? ["warn", "Some devices may be missing"]
    : urgent.length ? ["warn", list.length === 1 ? "One thing to look at" : "A few things to look at"] : ["ok", "Everything looks fine"];
  $("#hero").className = `hero ${cls}`;
  $("#hero").innerHTML = `<h2>${esc(title)}</h2><div class="hint"><i></i>${esc(plural(on, "device"))} online</div>`;
  const shown = S.allTodo ? list : list.slice(0, SHOWN), rest = list.length - shown.length;
  $("#actions").hidden = !list.length;
  $("#actions").innerHTML = shown.map((i) => `<button class="line" ${i.go}><span class="ico ${i.c}">${svgIcon(i.icon)}</span>
    <span class="main"><b>${esc(i.t)}</b><span class="hint">${esc(i.s)}</span></span><span class="chev">›</span></button>`).join("")
    + (rest ? `<button class="line more" id="todo-more">Show ${rest} more</button>` : "");
  // rooms once there are any, kinds of device until then
  const mine = allThings().filter((t) => !t.retired), rooms = used("room");
  const line = (label, l, go) => {
    const weak = l.some((t) => t.dev && isWeak(t.dev));
    return `<button class="line" data-go="things" ${go}><span class="main">${esc(label)}</span><span class="num">${weak ? '<span class="warn">Weak Wi-Fi</span>' : plural(l.length, "thing")}</span><span class="chev">›</span></button>`;
  };
  $("#rooms-h").textContent = rooms.length ? "Rooms" : "What you have";
  const none = mine.filter((t) => !t.room);
  $("#rooms").innerHTML = rooms.length
    ? rooms.map((v) => [v, mine.filter((t) => t.room === v)]).filter(([, l]) => l.length).map(([v, l]) => line(v, l, `data-room="${esc(v)}"`)).join("") + (none.length ? `<button class="line quiet" data-go="things" data-room=""><span class="main">No room yet</span><span class="num">${plural(none.length, "thing")}</span><span class="chev">›</span></button>` : "")
    : st.groups.map((g) => [g, mine.filter((t) => t.dev && t.dev.group === g.id)]).filter(([, l]) => l.length).map(([g, l]) => line(g.label, l, `data-type="${g.id}"`)).join("");
}
$("#actions").addEventListener("click", (e) => { if (e.target.closest("#todo-more")) { S.allTodo = true; renderHome(); } });

// ------------------------------------------------------------------ WI-FI FIXES
// Suggest something to try, then compare the signal with the day before. The measuring is done in app/fixes.py.
const FIX_DID = { band: "Using 2.4 GHz", move: "Moving it", router: "Moving the router", point: "Adding a Wi-Fi point", cable: "Using a cable" };
const FIX_SAYS = {
  fixed: ["It worked", "good"], better: ["Better, but still weak", "warn"], same: ["That made no difference", "warn"], worse: ["That made it worse", "warn"],
  undone: ["Its connection didn't change", "info"], hidden: ["The signal can't be seen any more", "info"], unknown: ["Not enough readings to tell", "info"],
};
const FIX_WAIT = {
  band: "It is still on the faster band. Choose the 2.4 GHz network on the device itself.", cable: "It is still on Wi-Fi. Turn its Wi-Fi off once the cable is in.",
  hidden: "It now connects through something your router doesn't manage, so its signal can't be seen from here.",
};
const SO_FAR = { fixed: "much better", better: "better, but still weak", same: "no real difference", worse: "worse" };
const soFar = (f) => (f.waiting ? { band: "Still on the faster band", cable: "Still on Wi-Fi", hidden: "Its signal can't be seen" }[f.waiting] : f.result ? `So far: ${SO_FAR[f.result]}` : "Collecting the first readings");
function fixCompare(f) {
  const row = (l, m) => fact(l, `${bars({ online: true, conn: "", rssi: Math.round(m.avg) })} ${signalWord(m.avg)} <span class="hint">${dbm(m.avg)} dBm</span>`);
  return `<div class="compare">${row("Before", f.before)}${f.after ? row(f.on ? "Now" : "After", f.after) : ""}</div>`;
}
function fixCard(d) {
  const f = d.fix, w = d.wifi || {}, out = [];
  if (f?.on) {
    return `<div class="card fix" id="fix-card"><h2>${f.waiting ? "Not done yet?" : f.result ? `So far: ${SO_FAR[f.result]}` : "Checking if it helps"}</h2>
      <div class="hint">${esc(FIX_DID[f.kind])}, since ${esc(when(f.at))}</div>${fixCompare(f)}
      <p>${f.waiting ? FIX_WAIT[f.waiting] : f.result ? `You get the final answer after ${esc(when(f.at + 86400))}. Signals change through the day, so one good hour isn't proof.` : "The first result takes about ten minutes. Leave the device switched on."}</p>
      <div class="actions"><button class="btn small" data-fix="cancel">Stop checking</button></div></div>`;
  }
  if (f) {
    const more = f.result !== "fixed" && w.needed && w.options.length;
    out.push(`<div class="card fix" id="fix-card"><h2>${FIX_SAYS[f.result][0]}</h2><div class="hint">${esc(FIX_DID[f.kind])}, checked until ${esc(when(f.end))}</div>${fixCompare(f)}
      ${more ? "<p>There is more you can try below.</p>" : ""}<div class="actions"><button class="btn small" data-fix="seen">OK</button></div></div>`);
  }
  if (!w.needed || !(w.options.length || w.tried.length)) return out.join("");
  const tried = w.tried.filter((x) => x !== f && x.end !== f?.end && !["undone", "unknown"].includes(x.result));
  out.push(`<div class="card list fix" ${f ? "" : 'id="fix-card"'}><h2>Improve its Wi-Fi</h2><div class="hint">${w.options.length ? "Try one, then tap “I've done this”. The app measures whether it helped." : "Everything here has been tried. A stronger router or a Wi-Fi point in another spot is what is left."}</div>
    ${w.options.map((o, i) => `<details class="fold" id="fix-${o.kind}" ${i ? "" : "open"}><summary>${esc(o.title)}</summary><p>${esc(o.do)}</p><ol>${o.steps.map((s) => `<li>${esc(s)}</li>`).join("")}</ol>
      <div class="actions"><button class="btn small ${i ? "" : "primary"}" data-fix="start" data-kind="${o.kind}">I've done this</button></div></details>`).join("")}
    ${tried.length ? `<div class="tried hint">Already tried: ${tried.slice(0, 4).map((x) => `${esc(FIX_DID[x.kind].toLowerCase())} (${esc(FIX_SAYS[x.result][0].toLowerCase())})`).join(", ")}</div>` : ""}</div>`);
  return out.join("");
}
function bindFix(d) {
  $$("#sh-body [data-fix]").forEach((b) => (b.onclick = async () => {
    b.disabled = true;
    try {
      const nd = await api(`/api/device/${d.mac}/fix`, { action: b.dataset.fix, kind: b.dataset.kind });
      await loadState(true);
      if (S.sel !== d.mac) return;
      S.full = nd;
      renderSheet();
      $("#sh-scroll").scrollTop = 0;
    } catch (err) { b.disabled = false; say(err.message, true); }
  }));
}

// ------------------------------------------------------------------ WHAT'S WRONG?
// S.check = the check on screen: mac ("" = the device you're holding, "home" = everything), busy, res, err.
const MARKS = { ok: "M5 12.5l4.5 4.5L19 7.5", warn: "M12 6v7M12 17.5h.01", bad: "M7 7l10 10M17 7L7 17", unknown: "M7 12h10" };
const STEP_ICON = { wifi: "wifi", router: "router", net: "globe" };
const STATE_WORD = { ok: "fine", warn: "needs a look", bad: "problem", unknown: "not checked" };
async function runCheck(mac) {
  const c = S.check = { mac, busy: true };
  closeSheet();
  goTo("check");
  try { c.res = await api("/api/check", { mac }); if (!mac) c.mac = c.res.about || "home"; }
  catch (e) { c.err = e instanceof TypeError ? "net" : e.message; }
  c.busy = false;
  if (S.check === c && S.view === "check") { checkKey = ""; renderCheck(); }
}
let checkKey = "";
function renderCheck() {
  const c = S.check;
  if (!c) { runCheck(""); return; } // the page was reloaded here
  const key = `${c.mac}|${c.busy}|${c.res?.checked}|${S.state.devices.length}`;
  if (key === checkKey || document.activeElement === $("#ck-what")) return; // the 15-second refresh must not redraw it
  checkKey = key;
  const r = c.res, one = byMac()[c.busy ? c.mac : r?.about], here = r?.here || S.here;
  S.here = here;
  const v = r?.verdict;
  $("#ck-head").className = `hero ${c.busy ? "" : !r ? "bad" : r.ok ? (r.steps.some((s) => s.state === "unknown") ? "" : "ok") : r.steps.some((s) => s.state === "bad") ? "bad" : "warn"}`;
  const about = c.busy ? (one ? `Checking ${one.name} and everything it depends on` : "This takes a few seconds")
    : one ? `${one.name}${one.mac === here ? ", the device you're using" : ""}` : "Your whole home";
  $("#ck-head").innerHTML = `<h2>${c.busy ? "Checking…" : esc(v ? v.title : "The check didn't finish")}</h2><div class="hint"><i></i>${esc(about)}</div>`;
  if (c.err) $("#ck-body").innerHTML = `<div class="card">${c.err === "net" ? "This device can't reach the app on your NAS. Check that it is on your home Wi-Fi, not a guest network or mobile data." : esc(c.err)}</div>`;
  else {
    const steps = r ? r.steps : [...(c.mac && c.mac !== "home" ? [{ key: "device", name: one?.name || "Device" }] : []), { key: "wifi", name: "Wi-Fi" }, { key: "router", name: "Router" }, { key: "net", name: "Broadband" }];
    const chain = `<div class="card list">${steps.map((s) => `<div class="line step ${s.state || "wait"}"><span class="ico">${svgIcon(s.key === "device" ? (one ? iconFor(one) : "box") : STEP_ICON[s.key])}</span>
      <span class="main"><b>${esc(s.name)}</b><span class="hint">${esc(s.text || "Checking…")}</span></span>${s.state ? `<span class="mark" role="img" aria-label="${STATE_WORD[s.state]}"><svg viewBox="0 0 24 24"><path d="${MARKS[s.state]}"/></svg></span>` : ""}</div>`).join("")}</div>`;
    const go = !v ? "" : [v.try_fix && byMac()[v.try_fix] && `<button class="btn primary" data-open="${v.try_fix}" data-to-fix="1">${byMac()[v.try_fix].fix?.on ? "See if it's helping" : "Fix it"}</button>`, v.wake && `<button class="btn primary" id="ck-wake">Wake it up</button>`,
      v.open && byMac()[v.open] && v.open !== r.about && `<button class="btn" data-open="${v.open}">Open ${esc(trunc(byMac()[v.open].name, 24))}</button>`,
      v.weak && `<button class="btn" data-go="things" data-filter="weak">Show them</button>`].filter(Boolean).join("");
    const line = S.state.settings.line_monitor;
    $("#ck-body").innerHTML = (v ? `<div class="card ck-say"><p>${esc(v.text)}</p>${v.fix.length ? `<h3>${r.ok ? "Still having trouble?" : "What to do"}</h3><ol>${v.fix.map((x) => `<li>${esc(x)}</li>`).join("")}</ol>` : ""}
        ${!r.ok && !v.sure ? '<div class="hint">This is the most likely cause, not a certain one.</div>' : ""}${go ? `<div class="actions">${go}</div>` : ""}<div class="hint" id="ck-msg" role="status"></div></div>` : "")
      + (r ? `<h2 class="list-h">What was checked</h2>` : "") + chain
      + (r?.also.length ? `<h2 class="list-h">Also found</h2><div class="card list">${r.also.map((a) => `<details class="fold"><summary>${esc(a.title)}</summary><p>${esc(a.text)}</p><ol>${a.fix.map((x) => `<li>${esc(x)}</li>`).join("")}</ol></details>`).join("")}</div>` : "")
      + (r && line ? `<a class="link ck-line" href="${esc(line)}" target="_blank" rel="noopener noreferrer">Open the line monitor</a>` : "");
    if ($("#ck-wake")) $("#ck-wake").onclick = async (e) => {
      e.currentTarget.disabled = true;
      try { await api(`/api/device/${v.wake}/wake`, {}); $("#ck-msg").textContent = "Signal sent. If the device allows it, it comes online in a minute or two."; }
      catch (err) { $("#ck-msg").textContent = err.message; }
    };
  }
  const list = active().filter((d) => !d.is_router).sort((a, b) => a.name.localeCompare(b.name));
  $("#ck-what").innerHTML = `<option value="home">The whole home</option>${here && byMac()[here] ? `<option value="${here}">This device (${esc(byMac()[here].name)})</option>` : ""}
    ${list.filter((d) => d.mac !== here).map((d) => `<option value="${d.mac}">${esc(d.name)}</option>`).join("")}`;
  $("#ck-what").value = c.mac || "home";
  $("#ck-what").disabled = $("#ck-run").disabled = c.busy;
}
$("#ck-what").onchange = (e) => { const m = e.target.value; e.target.blur(); runCheck(m); };
$("#ck-run").onclick = () => runCheck(S.check.mac);
document.addEventListener("click", (e) => { const b = e.target.closest("[data-check]"); if (b) runCheck(b.dataset.check); });

// ------------------------------------------------------------------ MAP
const HUB_ORDER = ["wired", "2.4 GHz", "5 GHz", "5 GHz-2", "6 GHz", "6 GHz-2"];
const VB = { x: -500, y: -500, w: 1000, h: 1000 };
let mapKey = "";

// What the map shows. Kept in this browser only.
const MAP_PREFS = ["labels", "ips", "traffic", "showOffline"];
try {
  const p = JSON.parse(localStorage.getItem("mapShow") || "{}");
  for (const k of MAP_PREFS) if (typeof p[k] === "boolean") S[k] = p[k];
} catch (e) { /* private mode */ }
function saveMapPrefs() {
  try { localStorage.setItem("mapShow", JSON.stringify(Object.fromEntries(MAP_PREFS.map((k) => [k, S[k]])))); } catch (e) { /* ignore */ }
}

// Each kind of link has its own colour (see .b-* in style.css).
const BANDS = [
  { cls: "b-wired", label: "Wired", test: (k) => k === "wired" },
  { cls: "b-24", label: "2.4 GHz", test: (k) => k.startsWith("2.4") },
  { cls: "b-5", label: "5 GHz", test: (k) => k.startsWith("5") },
  { cls: "b-6", label: "6 GHz", test: (k) => k.startsWith("6") },
  { cls: "b-mesh", label: "AiMesh", test: (k) => k.startsWith("mesh:") },
  { cls: "b-via", label: "Extender / powerline", test: (k) => k.startsWith("via:") },
];
const bandOf = (k) => BANDS.find((b) => b.test(k || "")) || { cls: "b-other", label: "Other" };

function hubOf(d, macs) {
  if (d.via && macs[d.via]) return `via:${d.via}`;
  if (d.mesh_parent && macs[d.mesh_parent]) return `mesh:${d.mesh_parent}`;
  return d.conn || "unknown";
}

function labelLines() {
  return (S.labels ? 1 : 0) + (S.ips ? 1 : 0) + (S.traffic ? 1 : 0);
}

function layout() {
  const st = S.state, macs = byMac();
  const devs = active().filter((d) => !d.is_router && (S.showOffline || d.online) && !S.hidden.has(d.group));
  const meshNodes = st.devices.filter((d) => d.mesh_node && (S.showOffline || d.online));
  const hubs = new Map();
  for (const m of meshNodes) hubs.set(`mesh:${m.mac}`, { key: `mesh:${m.mac}`, dev: m, items: [] });
  // extenders and powerline adapters that other visible devices connect through get a branch of their own
  for (const d of devs) {
    const p = d.via && macs[d.via];
    if (p && !p.mesh_node && !hubs.has(`via:${p.mac}`)) hubs.set(`via:${p.mac}`, { key: `via:${p.mac}`, dev: p, items: [] });
  }
  for (const d of devs) {
    if (d.mesh_node || hubs.has(`via:${d.mac}`)) continue;
    const k = hubOf(d, macs);
    if (!hubs.has(k)) hubs.set(k, { key: k, items: [] });
    hubs.get(k).items.push(d);
  }
  const rank = (k) => (k.startsWith("mesh:") ? 50 : k.startsWith("via:") ? 60 : HUB_ORDER.includes(k) ? HUB_ORDER.indexOf(k) : 90);
  const list = [...hubs.values()].filter((h) => h.items.length || h.dev).sort((a, b) => rank(a.key) - rank(b.key));
  const gorder = st.groups.map((g) => g.id);
  for (const h of list) h.items.sort((a, b) => gorder.indexOf(a.group) - gorder.indexOf(b.group) || (a.name || "").localeCompare(b.name || ""));

  // sectors around the router, leaving a gap at the top for the Internet
  const gap = (56 * Math.PI) / 180;
  const total = 2 * Math.PI - gap;
  const weights = list.map((h) => Math.max(h.items.length, 3));
  const wsum = weights.reduce((a, b) => a + b, 0) || 1;
  let a0 = -Math.PI / 2 + gap / 2;
  // more label lines need more room between devices and between rings
  const lines = labelLines();
  const RH = 175, R0 = 330, RING = 66 + 14 * lines, SP = 78 + (S.ips ? 22 : 0);
  const box = { x0: -60, x1: 60, y0: -300, y1: 80 };
  const grow = (x, y) => { box.x0 = Math.min(box.x0, x); box.x1 = Math.max(box.x1, x); box.y0 = Math.min(box.y0, y); box.y1 = Math.max(box.y1, y); };
  for (let i = 0; i < list.length; i++) {
    const h = list[i];
    const span = (total * weights[i]) / wsum;
    h.a0 = a0; h.a1 = a0 + span; h.mid = a0 + span / 2;
    h.x = RH * Math.cos(h.mid); h.y = RH * Math.sin(h.mid);
    grow(h.x, h.y);
    // rings of devices beyond the hub
    let r = R0, idx = 0;
    const pad = Math.min(0.08, span * 0.08);
    while (idx < h.items.length) {
      const usable = Math.max(span - 2 * pad, 0.05);
      const cap = Math.max(1, Math.floor((usable * r) / SP));
      const n = Math.min(cap, h.items.length - idx);
      const step = n > 1 ? Math.min(SP / r, usable / (n - 1)) : 0;
      const start = h.mid - (step * (n - 1)) / 2;
      for (let j = 0; j < n; j++) {
        const ang = start + j * step;
        const d = h.items[idx + j];
        d._x = r * Math.cos(ang); d._y = r * Math.sin(ang); d._hub = h;
        grow(d._x, d._y);
      }
      idx += n;
      r += RING;
    }
    a0 += span;
  }
  // room for the labels around the outermost nodes
  const lh = 30 + 14 * lines;
  box.x0 -= 70; box.x1 += 70; box.y0 -= lh; box.y1 += lh;
  return { hubs: list, box };
}

const hubLabel = (h) => (h.dev ? h.dev.name : h.key === "wired" ? "Wired" : h.key === "unknown" ? "Not connected" : h.key);
const hubIcon = (h) => (h.dev ? (h.dev.mesh_node ? "mesh" : iconFor(h.dev)) : h.key === "wired" ? "wired" : h.key === "unknown" ? "question" : "wifi");

function iconPath(k, x, y, s, cls, color) {
  return `<path class="ic ${cls || ""}" ${color ? `stroke="${esc(color)}"` : ""} d="${ICONS[k] || ICONS.question}" transform="translate(${(x - 12 * s).toFixed(1)} ${(y - 12 * s).toFixed(1)}) scale(${s})"/>`;
}

// A stack of text lines on a rounded background. sizeLabels() fits the background once the text is in the page.
// lines: [{ text, cls, attrs }]; below = stack grows down from y, otherwise it ends at y.
function label(x, y, below, lines) {
  if (!lines.length) return "";
  const first = below ? y : y - (lines.length - 1) * 14;
  return `<g class="lbl"><rect class="lbl-bg" rx="7"/>${lines.map((l, i) =>
    `<text class="${l.cls || ""}" x="${x.toFixed(1)}" y="${(first + i * 14).toFixed(1)}" ${l.attrs || ""}>${esc(l.text || "")}</text>`).join("")}</g>`;
}
function sizeLabels() {
  for (const g of $$("#map .lbl")) {
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const t of g.querySelectorAll("text")) {
      if (!t.textContent) continue;
      const b = t.getBBox();
      if (!b.width) continue;
      x0 = Math.min(x0, b.x); y0 = Math.min(y0, b.y); x1 = Math.max(x1, b.x + b.width); y1 = Math.max(y1, b.y + b.height);
    }
    const r = g.firstElementChild;
    if (x0 === Infinity) { r.setAttribute("width", 0); continue; }
    r.setAttribute("x", (x0 - 7).toFixed(1)); r.setAttribute("y", (y0 - 3).toFixed(1));
    r.setAttribute("width", (x1 - x0 + 14).toFixed(1)); r.setAttribute("height", (y1 - y0 + 6).toFixed(1));
  }
}

// Names start above or below their icon. Where that would cover another name or icon, move them to the clearest side.
// Room is kept for the traffic line even while it is empty, so names stay put as traffic comes and goes.
function placeLabels(L) {
  const circles = [{ x: 0, y: 0, r: 40 }, { x: 0, y: -245, r: 28 }];
  for (const h of L.hubs) {
    circles.push({ x: h.x, y: h.y, r: 22 });
    for (const d of h.items) circles.push({ x: d._x, y: d._y, r: 21 });
  }
  const solid = circles.map((c) => ({ x0: c.x - c.r, y0: c.y - c.r, x1: c.x + c.r, y1: c.y + c.r }));
  if (S.traffic) solid.push({ x0: -75, y0: -145, x1: 100, y1: -122 });
  const area = (a, b) => Math.max(0, Math.min(a.x1, b.x1) - Math.max(a.x0, b.x0)) * Math.max(0, Math.min(a.y1, b.y1) - Math.max(a.y0, b.y0));
  const all = [];
  for (const g of $$("#map .lbl")) {
    const texts = [...g.querySelectorAll("text")];
    if (!texts.length) continue;
    const w = Math.max(S.traffic ? 66 : 0, ...texts.map((t) => (t.textContent ? t.getBBox().width : 0))) + 8;
    const x = +texts[0].getAttribute("x"), top = +texts[0].getAttribute("y") - 13, bottom = +texts[texts.length - 1].getAttribute("y") + 5;
    const c = g.parentNode.querySelector("circle.bg"), cx = +c.getAttribute("cx"), cy = +c.getAttribute("cy"), r = +c.getAttribute("r") + 5;
    const h = bottom - top, fixed = !g.closest("[data-hub]");
    const spots = [[0, 0]];
    if (!fixed) {
      const under = cy + r - top, over = cy - r - bottom, level = cy - (top + bottom) / 2, side = r + w / 2;
      const back = top > cy ? over : under;
      spots.push([0, back], [side, level], [-side, level]);
      for (const sx of [1, -1]) for (const dy of [0, back]) spots.push([sx * w * 0.3, dy]);
      for (const sx of [1, -1]) for (const dy of [under, over]) spots.push([sx * (w / 2 + 6), dy + (dy === under ? -10 : 10)]);
      for (const sx of [1, -1]) for (const k of [-0.5, 0.5]) spots.push([sx * side, level + k * h]);
    }
    all.push({ g, spots, at: 0, own: { x: cx, y: cy }, box: (i) => ({ x0: x + spots[i][0] - w / 2, x1: x + spots[i][0] + w / 2, y0: top + spots[i][1], y1: bottom + spots[i][1] }) });
  }
  for (let pass = 0; pass < 6; pass++) {
    let changed = false;
    for (const l of all) {
      let best = l.at, low = Infinity;
      l.spots.forEach((_, i) => {
        const b = l.box(i);
        let cost = i * 4;   // earlier spots look tidier
        for (const s of solid) cost += area(b, s) * 2;
        for (const o of all) if (o !== l) cost += area(b, o.box(o.at)) * 2;
        if (cost < low - 0.01) { low = cost; best = i; }
      });
      if (best !== l.at) { l.at = best; changed = true; }
    }
    if (!changed) break;
  }
  for (const l of all) {
    const [dx, dy] = l.spots[l.at], b = l.box(l.at);
    if (l.at) l.g.setAttribute("transform", `translate(${dx.toFixed(1)} ${dy.toFixed(1)})`);
    L.box.x0 = Math.min(L.box.x0, b.x0 - 8); L.box.x1 = Math.max(L.box.x1, b.x1 + 8);
    L.box.y0 = Math.min(L.box.y0, b.y0 - 8); L.box.y1 = Math.max(L.box.y1, b.y1 + 8);
  }
}

function renderMap() {
  const st = S.state;
  renderLegend();
  renderToggles();
  const L = layout();
  S.layout = L;
  const rates = S.traffic && !["unavailable", "off"].includes(S.live?.device_traffic);
  const routerDev = st.devices.find((d) => d.is_router);
  const parts = [];
  // guide rings
  parts.push(`<circle class="ring" r="175"/><circle class="ring" r="330"/>`);
  // internet link
  parts.push(`<line class="link b-wan" id="ln-wan" x1="0" y1="-60" x2="0" y2="-215" stroke-width="3"/>`);
  parts.push(`<path class="flow down" id="fl-wan-d" d="M-4 -215 L-4 -60"/><path class="flow up" id="fl-wan-u" d="M4 -215 L4 -60"/>`);
  for (const h of L.hubs) {
    const band = bandOf(h.key), hk = esc(h.key);
    const wifi = band.cls !== "b-wired" && band.cls !== "b-mesh" && band.cls !== "b-via";
    parts.push(`<line class="link ${band.cls} ${wifi ? "wifi" : ""}" data-hub="${hk}" x1="0" y1="0" x2="${h.x.toFixed(1)}" y2="${h.y.toFixed(1)}" stroke-width="2.5"/>`);
    parts.push(`<path class="flow down ${band.cls}" data-hub="${hk}" data-flow="hub:${hk}:d" d="M0 0 L${h.x.toFixed(1)} ${h.y.toFixed(1)}"/>`);
    parts.push(`<path class="flow up ${band.cls}" data-hub="${hk}" data-flow="hub:${hk}:u" d="M0 0 L${h.x.toFixed(1)} ${h.y.toFixed(1)}"/>`);
    for (const d of h.items) {
      // under a mesh node, colour the last hop by how the device connects to that node
      const db = h.key.startsWith("mesh:") ? bandOf(d.conn) : band;
      const dwifi = db.cls !== "b-wired" && db.cls !== "b-other" && db.cls !== "b-via";
      parts.push(`<line class="link thin ${db.cls} ${dwifi ? "wifi" : ""} ${d.online ? "" : "offline"}" data-hub="${hk}" data-dev="${d.mac}" x1="${h.x.toFixed(1)}" y1="${h.y.toFixed(1)}" x2="${d._x.toFixed(1)}" y2="${d._y.toFixed(1)}" stroke-width="1.3"/>`);
      parts.push(`<path class="flow down ${db.cls}" data-hub="${hk}" data-dev="${d.mac}" data-flow="dev:${d.mac}:d" d="M${h.x.toFixed(1)} ${h.y.toFixed(1)} L${d._x.toFixed(1)} ${d._y.toFixed(1)}"/>`);
    }
  }
  // device nodes
  for (const h of L.hubs) {
    for (const d of h.items) {
      const ang = Math.atan2(d._y, d._x);
      const below = Math.sin(ang) > -0.35;
      const lines = [];
      if (S.labels) lines.push({ text: trunc(d.name, 18), cls: "name" });
      if (S.ips && d.ip) lines.push({ text: d.ip, cls: d.other_net ? "ip other" : "ip" });
      if (!d.online) lines.push({ text: d.last_seen ? `offline · ${ago(d.last_seen)}` : "offline", cls: "sm" });
      else if (rates) lines.push({ text: "", cls: "sm", attrs: `data-rate="${d.mac}"` });
      parts.push(`<g class="node ${d.online ? "" : "offline"} ${S.sel === d.mac ? "sel" : ""}" data-mac="${d.mac}" data-hub="${esc(h.key)}" data-dev="${d.mac}">
        <circle class="bg" cx="${d._x.toFixed(1)}" cy="${d._y.toFixed(1)}" r="19" />
        ${iconPath(iconFor(d), d._x, d._y, 0.85)}
        ${d.approved ? "" : `<circle class="unrev" cx="${(d._x + 14).toFixed(1)}" cy="${(d._y - 14).toFixed(1)}" r="4.5"><title>New</title></circle>`}
        ${label(d._x, below ? d._y + 37 : d._y - 31, below, lines)}
      </g>`);
    }
  }
  // hubs
  for (const h of L.hubs) {
    const band = bandOf(h.key);
    const tag = h.dev ? `class="node hub ${band.cls}" data-mac="${h.dev.mac}"` : `class="hub ${band.cls}"`;
    const below = Math.sin(h.mid) > -0.3;
    const lines = [{ text: `${trunc(hubLabel(h), 22)} · ${h.items.length}`, cls: "name" }];
    if (S.ips && h.dev?.ip) lines.push({ text: h.dev.ip, cls: "ip" });
    if (S.traffic) lines.push({ text: "", cls: "rate d", attrs: `data-hubrate="${esc(h.key)}:d"` });
    parts.push(`<g ${tag} data-hub="${esc(h.key)}"><circle class="bg" cx="${h.x.toFixed(1)}" cy="${h.y.toFixed(1)}" r="20"/>
      ${iconPath(hubIcon(h), h.x, h.y, 0.85, "hub-ic")}
      ${label(h.x, below ? h.y + 38 : h.y - 30, below, lines)}
    </g>`);
  }
  // internet + router
  parts.push(`<g class="hub b-wan"><circle class="bg" cx="0" cy="-245" r="26"/>${iconPath("globe", 0, -245, 1.05, "hub-ic")}
    ${label(0, -283, false, [{ text: "Internet", cls: "title" }])}</g>`);
  if (S.traffic) parts.push(`<text class="rate d" id="wan-d" x="-12" y="-130"></text><text class="rate u" id="wan-u" x="14" y="-130"></text>`);
  const rlines = [];
  if (S.labels) rlines.push({ text: routerDev ? routerDev.name : "Router", cls: "title" });
  if (S.ips) rlines.push({ text: routerDev?.ip || st.router.url.replace(/^https?:\/\//, "").replace(/:\d+$/, ""), cls: "ip" });
  parts.push(`<g class="core ${routerDev ? "node" : ""}" ${routerDev ? `data-mac="${routerDev.mac}"` : ""}>
    <circle class="halo" r="46"/><circle class="bg" r="38"/>${iconPath("router", 0, 0, 1.25, "core-ic")}
    ${label(0, 62, true, rlines)}</g>`);

  const svg = $("#map");
  svg.innerHTML = parts.join("");
  // the WAN text labels need explicit anchors (CSS sets middle)
  if (S.traffic) { $("#wan-d").style.textAnchor = "end"; $("#wan-u").style.textAnchor = "start"; }
  placeLabels(L);
  const key = L.hubs.map((h) => h.key + h.items.length).join("|") + labelLines();
  if (S.fitNext || key !== mapKey) { fit(L.box); S.fitNext = false; }
  mapKey = key;
  setVB();
  sizeLabels();
  applyLive();
  renderMapKey(L);
  highlight(S.sel && !$("#sheet").hidden ? S.sel : S.hover);
  const dt = S.live?.device_traffic;
  $("#map-note").textContent = dt === "unavailable"
    ? "Per-device traffic isn't available: turn on Traffic Analyzer (or Adaptive QoS) in the router to see each device's throughput. Interface totals are shown."
    : dt === "off" ? "Per-device traffic is off (DEVICE_TRAFFIC=off). Interface totals are shown." : "";
}

const trunc = (s, n) => ((s || "").length > n ? s.slice(0, n - 1) + "…" : s || "");

// Fade everything except the path from the router to one device (or one hub).
function highlight(target) {
  const svg = $("#map");
  if (!target) { svg.classList.remove("focus"); return; }
  const isDev = !target.startsWith("hub:");
  const hubKey = isDev ? $(`#map .node[data-dev="${CSS.escape(target)}"]`)?.dataset.hub : target.slice(4);
  if (isDev && hubKey == null) { svg.classList.remove("focus"); return; }
  svg.classList.add("focus");
  for (const el of $$("#map [data-hub]")) {
    const lit = isDev ? (el.dataset.dev ? el.dataset.dev === target : el.dataset.hub === hubKey) : el.dataset.hub === hubKey;
    el.classList.toggle("lit", lit);
  }
}
$("#map").addEventListener("pointerover", (e) => {
  if (e.pointerType !== "mouse") return;
  const n = e.target.closest(".node[data-dev], .hub[data-hub]");
  const t = n ? (n.dataset.dev || `hub:${n.dataset.hub}`) : null;
  if (t === S.hover) return;
  S.hover = t;
  if (!(S.sel && !$("#sheet").hidden)) highlight(t);
});
$("#map").addEventListener("pointerleave", () => { S.hover = null; if (!(S.sel && !$("#sheet").hidden)) highlight(null); });

function renderToggles() {
  for (const b of $$("#map-toggles .tg")) {
    const on = !!S[b.dataset.k];
    b.classList.toggle("on", on);
    b.setAttribute("aria-pressed", on);
  }
}
$("#map-toggles").addEventListener("click", (e) => {
  const b = e.target.closest(".tg");
  if (!b) return;
  S[b.dataset.k] = !S[b.dataset.k];
  saveMapPrefs();
  renderMap();
});

function renderMapKey(L) {
  const seen = new Set(L.hubs.map((h) => bandOf(h.key).cls));
  for (const h of L.hubs) if (h.key.startsWith("mesh:")) for (const d of h.items) seen.add(bandOf(d.conn).cls);
  const st = S.state;
  const items = BANDS.filter((b) => seen.has(b.cls)).map((b) =>
    `<span class="k"><svg viewBox="0 0 22 8"><line class="link ${b.cls} ${["b-wired", "b-mesh", "b-via"].includes(b.cls) ? "" : "wifi"}" x1="1" y1="4" x2="21" y2="4" stroke-width="2"/></svg>${esc(b.label)}</span>`);
  if (S.ips && st.devices.some((d) => d.other_net && d.online && !d.retired)) items.push(`<span class="k"><b class="other-k">IP</b>Other network (guest or IoT)</span>`);
  if (active().some((d) => !d.approved)) items.push(`<span class="k"><i class="unrev-k"></i>New</span>`);
  if (S.showOffline && active().some((d) => !d.online)) items.push(`<span class="k"><i class="off-k"></i>Offline</span>`);
  items.push(`<span class="k hint-k">Point at a device to trace its path</span>`);
  $("#map-key").innerHTML = items.join("");
}

function renderLegend() {
  const counts = {};
  for (const d of active()) if (S.showOffline || d.online) counts[d.group] = (counts[d.group] || 0) + 1;
  $("#map-legend").innerHTML = S.state.groups.filter((g) => counts[g.id]).map((g) =>
    `<button class="tg ${S.hidden.has(g.id) ? "" : "on"}" data-g="${g.id}" aria-pressed="${!S.hidden.has(g.id)}">${esc(g.label)}</button>`).join("");
}
$("#map-legend").addEventListener("click", (e) => {
  const g = e.target.closest("[data-g]")?.dataset.g;
  if (!g) return;
  S.hidden.has(g) ? S.hidden.delete(g) : S.hidden.add(g);
  renderMap();
  $(`#map-legend [data-g="${g}"]`)?.focus();
});
$("#map-opt").onclick = (e) => {
  const box = $("#map-options");
  box.hidden = !box.hidden;
  e.currentTarget.setAttribute("aria-expanded", !box.hidden);
};

function styleFlow(el, bps, maxW) {
  if (!el) return;
  const m = mbps(bps);
  if (!S.traffic || m < 0.02) { el.style.display = "none"; return; }
  el.style.display = "";
  el.style.strokeWidth = (1 + Math.min(maxW, Math.log2(1 + m) * 1.25)).toFixed(2);
  el.style.animationDuration = Math.max(0.3, 2.4 - Math.log10(1 + m) * 0.85).toFixed(2) + "s";
}

// last ~2 minutes of each interface, for the small graph above the map
const HIST_LEN = 40;
const HIST = {};
function recordHistory(ifs) {
  if (!ifs) return;
  for (const [k, r] of Object.entries(ifs)) {
    const h = (HIST[k] ||= []);
    h.push(mbps(r.down));
    if (h.length > HIST_LEN) h.shift();
  }
}

function applyLive() {
  const lv = S.live;
  if (!lv) return;
  if (S.view === "things") return applyRates();
  if (S.view !== "map" || !S.layout) return;
  const ifs = lv.ifaces || {}, dv = lv.devices || {};
  const wan = ifs.wan;
  $("#wan-d") && ($("#wan-d").textContent = wan ? `↓ ${fmtRate(wan.down)}` : "");
  $("#wan-u") && ($("#wan-u").textContent = wan ? `↑ ${fmtRate(wan.up)} Mbps` : "");
  styleFlow($("#fl-wan-d"), wan?.down, 8);
  styleFlow($("#fl-wan-u"), wan?.up, 6);
  const macs = byMac();
  for (const h of S.layout.hubs) {
    let r = ifs[h.key];
    if (!r && h.dev) {
      r = { down: 0, up: 0 };
      for (const d of h.items) { r.down += dv[d.mac]?.down || 0; r.up += dv[d.mac]?.up || 0; }
      if (!Object.keys(dv).length) r = null;
    }
    styleFlow($(`[data-flow="hub:${CSS.escape(h.key)}:d"]`), r?.down, 7);
    styleFlow($(`[data-flow="hub:${CSS.escape(h.key)}:u"]`), r?.up, 5);
    const t = $(`[data-hubrate="${CSS.escape(h.key)}:d"]`);
    if (t) t.textContent = r ? `↓${fmtRate(r.down)} ↑${fmtRate(r.up)}` : "";
  }
  for (const mac of Object.keys(macs)) {
    const r = dv[mac];
    styleFlow($(`[data-flow="dev:${mac}:d"]`), r ? r.down + r.up : 0, 5);
    const t = $(`[data-rate="${mac}"]`);
    if (t) t.textContent = r && mbps(r.down + r.up) >= 0.05 ? `${fmtRate(r.down + r.up)} Mbps` : "";
  }
  sizeLabels();
  renderNet();
}

function spark(k) {
  const h = HIST[k] || [];
  if (h.length < 2) return `<svg class="spark" viewBox="0 0 100 22" preserveAspectRatio="none"></svg>`;
  const max = Math.max(...h, 0.1);
  // newest reading on the right edge; the line grows leftwards until it has HIST_LEN readings
  const xs = h.map((v, i) => 100 - ((h.length - 1 - i) / (HIST_LEN - 1)) * 100);
  const pts = h.map((v, i) => `${xs[i].toFixed(1)},${(20 - (v / max) * 18).toFixed(1)}`);
  const x0 = xs[0].toFixed(1), xe = "100";
  const c = "var(--accent)";
  return `<svg class="spark" viewBox="0 0 100 22" preserveAspectRatio="none">
    <polygon points="${x0},22 ${pts.join(" ")} ${xe},22" fill="${c}" fill-opacity=".14"/>
    <polyline points="${pts.join(" ")}" fill="none" stroke="${c}" stroke-width="1.6" vector-effect="non-scaling-stroke" stroke-linejoin="round"/></svg>`;
}

function renderNet() {
  const w = S.live?.ifaces?.wan;
  $("#net").innerHTML = `<b>Internet</b> <span>↓ ${fmtRate(w?.down)}</span> <span>↑ ${fmtRate(w?.up)} Mbps</span>${spark("wan")}`;
}

// pan & zoom
function fit(box) {
  const wrap = $("#map-wrap").getBoundingClientRect();
  const aspect = wrap.width / Math.max(wrap.height, 1) || 1;
  const b = box || { x0: -400, x1: 400, y0: -400, y1: 400 };
  let w = b.x1 - b.x0, h = b.y1 - b.y0;
  const cx = (b.x0 + b.x1) / 2, cy = (b.y0 + b.y1) / 2;
  if (w / h < aspect) w = h * aspect; else h = w / aspect;
  Object.assign(VB, { x: cx - w / 2, y: cy - h / 2, w, h });
}
const setVB = () => $("#map").setAttribute("viewBox", `${VB.x.toFixed(1)} ${VB.y.toFixed(1)} ${VB.w.toFixed(1)} ${VB.h.toFixed(1)}`);
function zoom(f, cx, cy) {
  const rect = $("#map").getBoundingClientRect();
  const px = cx == null ? 0.5 : (cx - rect.left) / rect.width, py = cy == null ? 0.5 : (cy - rect.top) / rect.height;
  const nw = Math.min(Math.max(VB.w * f, 250), 6000), nh = VB.h * (nw / VB.w);
  VB.x += (VB.w - nw) * px; VB.y += (VB.h - nh) * py; VB.w = nw; VB.h = nh;
  setVB();
}
$("#zoom-in").onclick = () => zoom(0.8);
$("#zoom-out").onclick = () => zoom(1.25);
$("#zoom-reset").onclick = () => { fit(S.layout?.box); setVB(); };
(() => {
  const wrap = $("#map-wrap");
  const pts = new Map();
  let moved = 0, pinch = null;
  wrap.addEventListener("wheel", (e) => { e.preventDefault(); zoom(e.deltaY > 0 ? 1.12 : 0.89, e.clientX, e.clientY); }, { passive: false });
  wrap.addEventListener("pointerdown", (e) => {
    pts.set(e.pointerId, { x: e.clientX, y: e.clientY });
    moved = 0;
    if (pts.size === 2) { const [a, b] = [...pts.values()]; pinch = Math.hypot(a.x - b.x, a.y - b.y); }
  });
  wrap.addEventListener("pointermove", (e) => {
    const p = pts.get(e.pointerId);
    if (!p) return;
    const rect = $("#map").getBoundingClientRect();
    if (pts.size === 1) {
      const dx = e.clientX - p.x, dy = e.clientY - p.y;
      moved += Math.abs(dx) + Math.abs(dy);
      if (moved > 4) {
        wrap.classList.add("dragging");
        try { wrap.setPointerCapture(e.pointerId); } catch (err) { /* ignore */ }
      }
      VB.x -= (dx * VB.w) / rect.width; VB.y -= (dy * VB.h) / rect.height;
      setVB();
    } else if (pts.size === 2 && pinch) {
      pts.set(e.pointerId, { x: e.clientX, y: e.clientY });
      const [a, b] = [...pts.values()];
      const d = Math.hypot(a.x - b.x, a.y - b.y);
      zoom(pinch / d, (a.x + b.x) / 2, (a.y + b.y) / 2);
      pinch = d; moved = 99;
      return;
    }
    pts.set(e.pointerId, { x: e.clientX, y: e.clientY });
  });
  const up = (e) => { pts.delete(e.pointerId); if (pts.size < 2) pinch = null; wrap.classList.remove("dragging"); };
  wrap.addEventListener("pointerup", up);
  wrap.addEventListener("pointercancel", up);
  $("#map").addEventListener("click", (e) => {
    if (moved > 6) return;
    const n = e.target.closest("[data-mac]");
    if (n) openSheet(n.dataset.mac);
  });
})();
window.addEventListener("resize", () => { if (S.view === "map" && S.layout) { fit(S.layout.box); setVB(); } });

// ------------------------------------------------------------------ THINGS
// Everything in one list: devices on the network and items that aren't.
const wide = matchMedia("(min-width: 900px)");
wide.addEventListener("change", () => S.view === "things" && renderThings());

function signalWord(v) {
  return v > -60 ? "Strong signal" : v > WEAK ? "Good signal" : v > VERY_WEAK ? "Weak signal" : "Very weak signal";
}
function bars(d, text) {
  const v = signalOf(d);
  if (v === null) return "";
  const n = v > -55 ? 4 : v > -67 ? 3 : v > WEAK ? 2 : 1;
  const c = v <= VERY_WEAK ? "bad" : v <= WEAK ? "warn" : "";
  return `<span class="sig ${c}" title="${dbm(v)} dBm"><svg viewBox="0 0 18 14" aria-hidden="true">${[0, 1, 2, 3].map((i) =>
    `<rect class="${i < n ? "on" : ""}" x="${i * 4.6}" y="${10 - i * 3}" width="3.4" height="${4 + i * 3}" rx="1"/>`).join("")}</svg>${text ? `${dbm(v)} dBm` : `<span class="sr">${signalWord(v)}</span>`}</span>`;
}
const netTag = (d) => (d.other_net ? ` <span class="tag">${d.guest ? "guest network" : "other network"}</span>` : "");
const isOdd = (d) => !d.retired && d.indirect && d.online;

const isOwned = (t) => !t.dev || hasOwn(t.own) || filesOf(t.ref).length > 0;
// [key, label, test, about purchases, only offered when there are some]
const FILTERS = [
  ["all", "Everything", (t) => !t.retired],
  ["online", "Online now", (t) => !t.retired && t.dev?.online],
  ["weak", "Weak Wi-Fi", (t) => t.dev && isWeak(t.dev), false, true],
  ["odd", "Probably on an extender", (t) => t.dev && isOdd(t.dev), false, true],
  ["signal", "Wi-Fi signal", (t) => !t.retired && t.dev && signalOf(t.dev) !== null],
  ["home", "Not on the network", (t) => !t.dev, true],
  ["own", "Purchases", isOwned, true],
  ["warranty", "Under warranty", (t) => warranty(t.own)?.n >= 0, true],
  ["noreceipt", "No receipt", (t) => isOwned(t) && !filesOf(t.ref).length, true],
  ["retired", "Retired", (t) => t.retired, false, true],
];
const haystack = (t) => [t.name, t.kind, t.owner, t.room, t.notes, ...Object.values(t.own).filter((v) => typeof v === "string"),
  ...(t.dev ? [t.dev.ip, t.dev.mac, t.dev.active_mac, t.dev.vendor, t.dev.model, groupInfo(t.dev.group).label] : [])].join(" ").toLowerCase();
const matches = (t, q) => q.toLowerCase().split(/\s+/).every((w) => haystack(t).includes(w));
const onlyThis = (t) => !S.only || (S.only.k === "room" ? (t.room || "") === S.only.v : t.dev?.group === S.only.v);
function showOnly(o) { S.only = o; }

const status = (d) => (d.online ? '<span class="dot on"></span> Online' : esc(d.last_seen ? ago(d.last_seen) : "Offline"));
const NONE = '<span class="none">–</span>';
const nameCell = (t) => `<div class="cell"><span class="ico">${svgIcon(t.icon)}</span><button class="n">${esc(t.name)}</button>${t.dev && !t.dev.approved ? ' <span class="tag warn">new</span>' : ""}</div>`;
// The table's columns. v = what to sort by (blanks go last), cell = what to show.
const col = (k, label, v, cell) => ({ k, label, v, cell: cell || ((t) => esc(v(t)) || NONE) });
const ipNum = (ip) => ip.split(".").reduce((n, p) => n * 256 + (+p || 0), 0);
const NAME = col("name", "Name", (t) => t.name, nameCell), OWNER = col("owner", "Person", (t) => t.owner || ""), ROOM = col("room", "Room", (t) => t.room || "");
const NET_COLS = [NAME, OWNER, ROOM, col("kind", "Type", (t) => t.kind),
  col("ip", "IP address", (t) => (t.dev?.ip ? ipNum(t.dev.ip) : ""), (t) => (t.dev?.ip ? `<span class="mono">${esc(t.dev.ip)}</span>` : NONE)),
  col("conn", "Connection", (t) => (t.dev ? linkLabel(t.dev) : "")),
  col("signal", "Signal", (t) => (t.dev && signalOf(t.dev)) ?? "", (t) => (t.dev && bars(t.dev, true)) || NONE),
  col("seen", "Last seen", (t) => (t.dev ? (t.dev.online ? 0 : Date.now() / 1000 - t.dev.last_seen) : ""), (t) => (t.dev ? `${status(t.dev)} <span class="rate" data-lr="${t.ref}"></span>` : NONE))];
const OWN_COLS = [NAME, ROOM, OWNER, col("bought", "Bought", (t) => t.own.bought || "", (t) => esc(day(t.own.bought)) || NONE),
  col("price", "Price", (t) => t.own.price ?? "", (t) => (t.own.price != null ? esc(money(t.own.price)) : NONE)),
  col("warranty", "Warranty", (t) => t.own.warranty || "", (t) => warrantyTag(t.own) || NONE),
  col("files", "Files", (t) => filesOf(t.ref).length || "")];

function sorted(list, cols) {
  const c = cols.find((x) => x.k === S.sort.k) || NAME, dir = c.k === S.sort.k ? S.sort.dir : 1;
  return list.map((t) => [c.v(t), t]).sort(([a, x], [b, y]) => {
    const n = a === b ? 0 : a === "" ? 1 : b === "" ? -1 : (typeof a === "string" ? a.localeCompare(b) : a - b) * dir;
    return n || x.name.localeCompare(y.name);
  }).map(([, t]) => t);
}
function table(sections, cols) {
  const head = cols.map((c) => { const on = S.sort.k === c.k; return `<th scope="col" ${on ? `aria-sort="${S.sort.dir > 0 ? "ascending" : "descending"}"` : ""}><button data-sort="${c.k}">${c.label}<i>${on ? (S.sort.dir > 0 ? "▲" : "▼") : ""}</i></button></th>`; }).join("");
  return `<div class="card table-card"><table class="devs"><thead><tr>${head}</tr></thead>${sections.map((s) => `<tbody>
    ${s.label ? `<tr class="sec"><th colspan="${cols.length}" scope="rowgroup">${esc(s.label)}</th></tr>` : ""}
    ${sorted(s.list, cols).map((t) => `<tr data-open="${t.ref}" class="${t.dev && !t.dev.online ? "off" : ""}">${cols.map((c) => `<td>${c.cell(t)}</td>`).join("")}</tr>`).join("")}</tbody>`).join("")}</table></div>`;
}
function thingRow(t, by, money_) {
  const d = t.dev, sub = [by !== "room" && t.room, by !== "owner" && t.owner, (by !== "type" || !d) && t.kind].filter(Boolean);
  const right = money_ ? `${t.own.price != null ? esc(money(t.own.price)) : ""} ${warrantyTag(t.own)}`
    : !d ? "" : !d.approved ? '<span class="tag warn">new</span>' : isWeak(d) ? '<span class="warn">Weak Wi-Fi</span>' : d.online ? '<span class="dot on"></span><span class="sr">Online</span>' : status(d);
  return `<div class="line ${d && !d.online ? "off" : ""}" data-open="${t.ref}"><span class="ico">${svgIcon(t.icon)}</span>
    <span class="main"><button class="n">${esc(t.name)}</button>${sub.length ? `<span class="hint">${esc(sub.join(" · "))}</span>` : ""}</span><span class="num">${right}</span><span class="chev">›</span></div>`;
}

function renderThings() {
  const all = allThings(), q = $("#search").value.trim(), st = S.state;
  const pick = $("#filter");
  const opts = FILTERS.filter(([k, , has, , some]) => !some || k === S.filter || all.some(has)).map(([k, l]) => `<option value="${k}">${l}</option>`).join("");
  if (pick._opts !== opts && document.activeElement !== pick) { pick.innerHTML = opts; pick._opts = opts; }
  pick.value = S.filter;
  $("#group").value = S.groupBy;
  $("#only").hidden = !S.only;
  if (S.only) $("#only").innerHTML = `${esc(S.only.label)} <span aria-hidden="true">×</span><span class="sr">Show everything again</span>`;
  const [, , has, buying] = FILTERS.find(([k]) => k === S.filter);
  $("#layout").hidden = $("#group").hidden = S.filter === "signal";
  if (!wide.matches) $("#layout").hidden = true;
  $("#item-lock").hidden = !buying || st.settings.password;
  $$("#layout button").forEach((b) => { b.classList.toggle("on", b.dataset.l === S.layoutAs); b.setAttribute("aria-pressed", b.dataset.l === S.layoutAs); });
  const isTable = wide.matches && (S.layoutAs === "table" || S.filter === "signal");
  $("#view-things").classList.toggle("wide", isTable);
  const list = all.filter((t) => has(t) && onlyThis(t) && (!q || matches(t, q)));
  if (S.filter === "signal") { $("#count").textContent = ""; return renderWifi(list.map((t) => t.dev)); }
  const paid = list.reduce((s, t) => s + (t.own.price || 0), 0);
  $("#count").textContent = [plural(list.length, "thing"), buying && paid ? `${money(paid, true)} paid` : ""].filter(Boolean).join(" · ");
  const by = S.only?.k === S.groupBy ? "none" : S.groupBy;
  const kinds = [...st.groups.map((g) => ({ label: g.label, has: (t) => t.dev?.group === g.id })), { label: "Not on the network", has: (t) => !t.dev }];
  const sections = (by === "none" ? [{ label: "", has: () => true }] : by === "type" ? kinds
    : [...used(by).map((v) => ({ label: v, has: (t) => t[by] === v })), { label: by === "room" ? "No room yet" : "Nobody's in particular", has: (t) => !t[by] }])
    .map((s) => ({ ...s, list: list.filter(s.has) })).filter((s) => s.list.length);
  $("#list").innerHTML = !sections.length ? `<div class="empty">${q ? "Nothing matches." : S.filter === "home" || buying ? "Nothing here yet. Add an item with +, or open a device and add what you paid." : "Nothing here."}</div>`
    : isTable ? table(sections, buying ? OWN_COLS : NET_COLS)
    : sections.map((s) => `${s.label ? `<h2 class="list-h">${esc(s.label)}</h2>` : ""}<div class="card list">${s.list.sort((a, b) => a.name.localeCompare(b.name)).map((t) => thingRow(t, by, buying)).join("")}</div>`).join("");
  applyRates();
}
function applyRates() {
  const dv = S.live?.devices || {};
  for (const el of $$("[data-lr]")) {
    const r = dv[el.dataset.lr];
    el.textContent = r && mbps(r.down + r.up) >= 0.05 ? `${fmtRate(r.down + r.up)} Mbps` : "";
  }
}
$("#list").addEventListener("click", (e) => {
  const b = e.target.closest("[data-sort]");
  if (!b) return;
  const k = b.dataset.sort;
  S.sort = { k, dir: S.sort.k === k ? -S.sort.dir : ["price", "bought", "files"].includes(k) ? -1 : 1 };
  renderThings();
  $(`[data-sort="${k}"]`).focus();
});
$("#search").addEventListener("input", renderThings);
$("#filter").addEventListener("change", (e) => { S.filter = e.target.value; e.target.blur(); renderThings(); });
$("#only").onclick = () => { showOnly(null); renderThings(); };
function keep(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* private mode */ } }
$("#group").addEventListener("change", (e) => { S.groupBy = e.target.value; keep("groupBy", S.groupBy); renderThings(); });
$("#layout").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) { S.layoutAs = b.dataset.l; keep("layoutAs", S.layoutAs); renderThings(); } });
$("#item-new").onclick = () => openSheet("new");
$("#item-print").onclick = () => { $("#more").open = false; startLabels(owned().map((t) => t.ref)); };
document.addEventListener("click", (e) => { if (!e.target.closest("#more")) $("#more").open = false; });
document.addEventListener("click", (e) => {
  const r = e.target.closest("[data-open]");
  if (r && !e.target.closest("[data-act], a")) openSheet(r.dataset.open, { edit: !!r.dataset.edit, fix: !!r.dataset.toFix });
});

// ------------------------------------------------------------------ WI-FI SIGNAL
// Charts share one fixed scale, so two devices can be compared at a glance.
const SIG_LO = -95, SIG_HI = -35;
const sigY = (v, h) => h - ((Math.min(Math.max(v, SIG_LO), SIG_HI) - SIG_LO) / (SIG_HI - SIG_LO)) * h;
// Split where readings are missing (the device or the NAS was off), so no line is drawn across the gap.
function runsOf(points, step) {
  const out = [];
  points.forEach((p, i) => { if (!i || p[0] - points[i - 1][0] > step * 1.5) out.push([]); out[out.length - 1].push(p); });
  return out;
}
const dbm = (v) => `${v < 0 ? "−" : ""}${Math.abs(Math.round(v))}`;

function sigSpark(w) {
  const W = 120, Ht = 26, t0 = S.wifi.now - 86400, x = (t) => Math.max(0, ((t + 1800 - t0) / 86400) * W);
  return `<svg class="sig-spark" viewBox="0 0 ${W} ${Ht}" aria-hidden="true"><line class="lim" x1="0" x2="${W}" y1="${sigY(WEAK, Ht)}" y2="${sigY(WEAK, Ht)}"/>
    ${runsOf(w.points, 3600).map((r) => (r.length > 1 ? `<polyline points="${r.map(([t, v]) => `${x(t).toFixed(1)},${sigY(v, Ht).toFixed(1)}`).join(" ")}"/>`
      : `<circle cx="${x(r[0][0]).toFixed(1)}" cy="${sigY(r[0][1], Ht).toFixed(1)}" r="1.8"/>`)).join("")}</svg>`;
}
function verdict(w) {
  const pct = Math.round(w.weak * 100);
  if (w.weak >= 0.5) return ["bad", `Weak ${pct}% of the time`];
  if (w.weak >= 0.1) return ["warn", `Weak ${pct}% of the time`];
  return ["good", "Good"];
}

async function loadWifi() {
  if (S.wifi && Date.now() / 1000 - S.wifi.now < 60) return;
  S.wifi = await api("/api/wifi");
  if (S.view === "things" && S.filter === "signal") renderThings();
}
function renderWifi(devs) {
  const box = $("#list");
  loadWifi().catch(() => {});
  if (!S.wifi) { box.innerHTML = `<div class="card empty">Loading…</div>`; return; }
  const all = devs.map((d) => ({ d, w: S.wifi.devices[d.mac] }));
  const list = [...all].sort((a, b) => (b.w?.weak || 0) - (a.w?.weak || 0) || (a.w?.avg ?? a.d.rssi) - (b.w?.avg ?? b.d.rssi));
  // rooms, once at least two have a Wi-Fi device in them
  const rooms = used("room").map((r) => { const l = all.filter(({ d, w }) => w && d.room === r); return { r, n: l.length, avg: l.reduce((s, { w }) => s + w.avg, 0) / l.length }; })
    .filter((x) => x.n).sort((a, b) => a.avg - b.avg);
  const row = ({ d, w }) => {
    const [c, text] = w ? verdict(w) : ["", "Collecting…"];
    const tag = `<span class="tag ${c}">${esc(text)}</span>`, now = bars(d, true) || `<span class="none">offline</span>`;
    const ico = `<span class="ico">${svgIcon(iconFor(d))}</span>`;
    const nm = `<button class="n">${esc(d.name)}</button>`;
    return wide.matches ? `<tr data-open="${d.mac}"><td><div class="cell">${ico}<div class="main">${nm}</div></div></td><td>${esc(d.room) || '<span class="none">–</span>'}</td>
      <td>${esc((d.conn || "").replace(/ GHz.*/, " GHz")) || "–"}</td><td>${now}</td><td>${w ? `${dbm(w.avg)} dBm` : "–"}</td><td>${w ? `${dbm(w.lo)} dBm` : "–"}</td><td>${tag}</td><td>${w ? sigSpark(w) : ""}</td></tr>`
      : `<div class="line" data-open="${d.mac}">${ico}<div class="main">${nm}<div class="hint">${w ? `avg ${dbm(w.avg)}, low ${dbm(w.lo)}` : "no history yet"}</div>${w ? sigSpark(w) : ""}</div>
      <div class="num">${now}<br>${tag}</div></div>`;
  };
  box.innerHTML = `<div class="card table-card wifi-card"><h2>Wi-Fi signal, last 24 hours</h2>
    <div class="hint">Weakest first, for what is online now. Closer to zero is stronger; below −75 dBm (the dashed line) most devices struggle. Gaps mean the device or the NAS was off.</div>
    ${rooms.length > 1 ? `<div class="rooms">${rooms.map((x) => `<span class="room ${x.avg <= WEAK ? "warn" : ""}"><b>${esc(x.r)}</b> ${dbm(x.avg)} dBm</span>`).join("")}</div>` : ""}
    ${!list.length ? `<div class="empty">No Wi-Fi devices online.</div>` : wide.matches ? `<table class="devs"><thead><tr>${["Name", "Room", "Band", "Now", "Average", "Lowest", "Verdict", "24 hours"].map((h) => `<th scope="col">${h}</th>`).join("")}</tr></thead>
    <tbody>${list.map(row).join("")}</tbody></table>` : list.map(row).join("")}</div>`;
}

// The chart in the device panel: average line, lowest-to-highest band, crosshair with the exact values.
async function loadSignal(d, days) {
  const el = $("#sig-box");
  if (!el) return;
  const j = await api(`/api/device/${d.mac}/wifi?days=${days}`);
  if (S.sel !== d.mac || !el.isConnected) return;
  if (!j.points.length && days === 1 && (d.conn === "wired" || !d.conn)) { el.hidden = true; return; }
  el.hidden = false;
  $$("[data-days]", el).forEach((b) => b.classList.toggle("on", +b.dataset.days === days));
  const plot = $("#sig-plot"), W = Math.max(plot.clientWidth, 260), H = 130, L = 34, B = 20, w = W - L - 4, h = H - B - 6;
  if (!j.points.length) { plot.innerHTML = `<div class="hint">No readings yet. The app checks once a minute, so the first ones appear shortly after the device joins Wi-Fi.</div>`; $("#sig-read").textContent = ""; return; }
  const t0 = j.now - days * 86400, x = (t) => L + Math.min(Math.max((t + j.step / 2 - t0) / (days * 86400), 0), 1) * w, y = (v) => 6 + sigY(v, h);
  const P = ([t, v]) => `${x(t).toFixed(1)},${y(v).toFixed(1)}`;
  const label = (t) => (days === 1 ? clock(t) : new Date(t * 1000).toLocaleDateString("en-GB", { day: "numeric", month: "short" }));
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((f) => `<text x="${(L + f * w).toFixed(1)}" y="${H - 4}" class="${f === 0 ? "a-s" : f === 1 ? "a-e" : "a-m"}">${f === 1 ? "now" : esc(label(t0 + f * days * 86400))}</text>`).join("");
  plot.innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Signal strength over time">
    ${[-40, -60, -90].map((v) => `<line class="grid" x1="${L}" x2="${W - 4}" y1="${y(v)}" y2="${y(v)}"/><text class="a-e" x="${L - 6}" y="${y(v) + 4}">${dbm(v)}</text>`).join("")}
    <line class="lim" x1="${L}" x2="${W - 4}" y1="${y(WEAK)}" y2="${y(WEAK)}"/><text class="a-e" x="${L - 6}" y="${y(WEAK) + 4}">${dbm(WEAK)}</text>
    ${runsOf(j.points, j.step).map((r) => (r.length > 1 ? `<polygon class="band" points="${r.map((p) => P([p[0], p[3]])).join(" ")} ${[...r].reverse().map((p) => P([p[0], p[2]])).join(" ")}"/><polyline class="avg" points="${r.map(P).join(" ")}"/>`
      : `<circle class="pt" cx="${x(r[0][0]).toFixed(1)}" cy="${y(r[0][1]).toFixed(1)}" r="2.5"/>`)).join("")}
    ${ticks}<g class="cross" visibility="hidden"><line y1="6" y2="${6 + h}"/><circle r="4"/></g></svg>`;
  const all = j.points, avg = all.reduce((s, p) => s + p[1], 0) / all.length, weak = all.filter((p) => p[1] <= WEAK).length / all.length;
  const summary = `Average ${dbm(avg)} dBm, lowest ${dbm(Math.min(...all.map((p) => p[2])))}. ${weak ? `Weak ${Math.max(1, Math.round(weak * 100))}% of the time.` : "Never weak."}`;
  $("#sig-read").textContent = summary;
  const cross = $(".cross", plot);
  plot.onpointermove = (e) => {
    const box = plot.getBoundingClientRect(), px = ((e.clientX - box.left) / box.width) * W;
    const p = all.reduce((a, b) => (Math.abs(x(b[0]) - px) < Math.abs(x(a[0]) - px) ? b : a));
    cross.setAttribute("visibility", "visible");
    cross.setAttribute("transform", `translate(${x(p[0]).toFixed(1)} 0)`);
    $("circle", cross).setAttribute("cy", y(p[1]).toFixed(1));
    $("#sig-read").textContent = `${days === 1 ? "" : label(p[0]) + " "}${clock(p[0])}: ${dbm(p[1])} dBm (from ${dbm(p[2])} to ${dbm(p[3])})`;
  };
  plot.onpointerleave = () => { cross.setAttribute("visibility", "hidden"); $("#sig-read").textContent = summary; };
}

// ------------------------------------------------------------------ ITEMS
// Things you own: items that aren't on the network, and devices with purchase details or receipts.
// A "ref" names one: a MAC address, or "item-7".
const CATS = {
  appliance: ["Appliance", "washer"], electronics: ["Electronics", "tv"], furniture: ["Furniture", "sofa"],
  tools: ["Tools", "tool"], kitchen: ["Kitchen", "cup"], garden: ["Garden", "leaf"],
  sport: ["Bikes & sport", "bike"], valuables: ["Jewellery & valuables", "gem"], other: ["Other", "box"],
};
const isItem = (ref) => /^item-\d+$/.test(ref || "");
const filesOf = (ref) => S.state.files[ref] || [];
const hasOwn = (o) => !!o && Object.keys(o).length > 0;
function itemThing(it) {
  const [kind, icon] = CATS[it.category] || CATS.other;
  return { ...it, own: it.own || {}, kind, icon };
}
function deviceThing(d) {
  const g = groupInfo(d.group);
  return { ref: d.mac, name: d.name, owner: d.owner, room: d.room, notes: d.notes, own: d.own || {}, kind: d.auto?.kind || g.label, icon: iconFor(d), retired: !!d.retired, dev: d };
}
const allThings = () => [...S.state.items.map(itemThing), ...S.state.devices.map(deviceThing)];
// what you have purchase details or receipts for, and every item
const owned = () => [...S.state.items.map(itemThing), ...S.state.devices.filter((d) => hasOwn(d.own) || filesOf(d.mac).length).map(deviceThing)];
function thingOf(ref) {
  if (isItem(ref)) { const it = S.state.items.find((x) => x.ref === ref); return it && itemThing(it); }
  const d = byMac()[ref];
  return d && deviceThing(d);
}

function money(v, whole) {
  const o = { style: "currency", currency: S.state.settings.currency };
  if (whole) o.maximumFractionDigits = 0;
  try { return new Intl.NumberFormat(undefined, o).format(v); } catch (e) { return `${v} ${o.currency}`; }
}
const isoDate = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const parseDay = (s) => { const [y, m, d] = s.split("-").map(Number); return new Date(y, m - 1, d); };
const day = (s) => (s ? parseDay(s).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : "");
const daysTo = (s) => Math.round((parseDay(s) - parseDay(isoDate(new Date()))) / 86400000);
function addYears(iso, n) {
  const d = parseDay(iso), m = d.getMonth();
  d.setFullYear(d.getFullYear() + n);
  if (d.getMonth() !== m) d.setDate(0); // 29 February
  return isoDate(d);
}
const SOON = 60;
function warranty(o) {
  if (!o?.warranty) return null;
  const n = daysTo(o.warranty);
  if (n < 0) return { n, c: "", text: `ended ${day(o.warranty)}` };
  if (n === 0) return { n, c: "warn", text: "ends today" };
  return n <= SOON ? { n, c: "warn", text: `${plural(n, "day")} left` } : { n, c: "good", text: `until ${day(o.warranty)}` };
}
const warrantyTag = (o) => { const w = warranty(o); return w ? `<span class="tag ${w.c}">${esc(w.text)}</span>` : ""; };

// "1,299.50", "1.299,50", "€ 80" and "80 EUR" are all prices
function parsePrice(text) {
  if (!text.trim()) return null;
  let s = text.replace(/[\s€£$'’]/g, "").replace(/^[a-z]{2,3}|[a-z]{2,3}$/gi, "");
  const last = Math.max(s.lastIndexOf("."), s.lastIndexOf(","));
  if (last >= 0 && s.length - last - 1 !== 3) s = s.slice(0, last).replace(/[.,]/g, "") + "." + s.slice(last + 1);
  else s = s.replace(/[.,]/g, "");
  if (!/^(\d+\.?\d*|\.\d+)$/.test(s)) throw new Error("The price should be a number, such as 249.99");
  return Number(s);
}

// ---- printable labels: a QR code that opens the thing in this page
function startLabels(refs) {
  S.print = refs;
  closeSheet();
  goTo("labels");
}
let labelsKey = "";
function renderLabels() {
  const refs = S.print || [], key = refs.join();
  if (labelsKey === key && $("#labels").children.length) return; // keep the ticks while the page refreshes
  labelsKey = key;
  const list = refs.map(thingOf).filter(Boolean).sort((a, b) => a.name.localeCompare(b.name));
  $("#labels").innerHTML = list.map((t) => `<label class="lab"><input type="checkbox" checked aria-label="Print the label for ${esc(t.name)}">
    <img src="/api/qr/${t.ref}" alt="" width="96" height="96"><span><b>${esc(t.name)}</b><small>${esc([t.room, t.owner].filter(Boolean).join(" · "))}</small><small>${isItem(t.ref) ? `No. ${t.ref.slice(5)}` : esc(t.ref)}</small></span></label>`).join("")
    || `<div class="empty">Nothing to print yet. Add an item first, or open a device and choose Print a label.</div>`;
  $("#labels-host").textContent = location.origin;
  countLabels();
}
function countLabels() {
  const boxes = $$("#labels input"), n = boxes.filter((b) => b.checked).length;
  boxes.forEach((b) => b.parentElement.classList.toggle("off", !b.checked));
  $("#labels-print").disabled = !n;
  $("#labels-print").textContent = n ? `Print ${plural(n, "label")}` : "Print";
  $("#labels-all").hidden = !boxes.length;
  $("#labels-all").textContent = n === boxes.length ? "Untick all" : "Tick all";
}
$("#labels").addEventListener("change", countLabels);
$("#labels-all").onclick = () => { const b = $$("#labels input"), on = b.some((x) => !x.checked); b.forEach((x) => (x.checked = on)); countLabels(); };
$("#labels-print").onclick = () => print();

// ---- receipts, photos and manuals
const filesBox = () => `<h2 class="list-h">Receipts, photos and manuals</h2><div class="card list"><div id="files"></div>
  <div class="actions"><label class="btn small file-btn">Add a photo or PDF<input type="file" id="f-files" class="sr" multiple accept="image/jpeg,image/png,image/webp,application/pdf"></label><span class="hint" id="files-msg" role="status"></span></div></div>`;
function renderFiles(ref) {
  const size = (n) => (n < 1e6 ? `${Math.max(1, Math.round(n / 1024))} KB` : `${(n / 1048576).toFixed(1)} MB`);
  $("#files").innerHTML = filesOf(ref).map((f) => `<div class="file"><a href="/api/file/${f.id}" target="_blank" rel="noopener">${f.type.startsWith("image/") ? `<img src="/api/file/${f.id}" alt="" loading="lazy">` : '<span class="pdf">PDF</span>'}
    <span class="main"><b>${esc(f.name)}</b><span class="hint">${size(f.size)} · added ${esc(when(f.added))}</span></span></a>
    ${S.edit ? `<button class="btn small danger" data-delfile="${f.id}" aria-label="Delete ${esc(f.name)}">Delete</button>` : ""}</div>`).join("") || ``;
}
// Photos are made smaller here first. That also drops the place where they were taken.
async function shrink(file) {
  if (!file.type.startsWith("image/")) return file;
  try {
    const im = await createImageBitmap(file), k = Math.min(1, 2200 / Math.max(im.width, im.height));
    if (k === 1 && file.type === "image/png" && file.size < 2e6) return file; // a screenshot: leave it sharp
    const c = document.createElement("canvas");
    c.width = Math.round(im.width * k);
    c.height = Math.round(im.height * k);
    const g = c.getContext("2d");
    g.fillStyle = "#fff";
    g.fillRect(0, 0, c.width, c.height);
    g.drawImage(im, 0, 0, c.width, c.height);
    return (await new Promise((r) => c.toBlob(r, "image/jpeg", 0.86))) || file;
  } catch (e) { return file; }
}
function bindFiles(ref) {
  renderFiles(ref);
  const msg = (t) => { if (S.sel === ref && $("#files-msg")) $("#files-msg").textContent = t; };
  const refresh = async () => { await loadState(true); if (S.sel === ref && $("#files")) renderFiles(ref); };
  $("#f-files").onchange = async (e) => {
    const list = [...e.target.files], bad = [];
    for (const [n, file] of list.entries()) {
      msg(list.length > 1 ? `Adding ${n + 1} of ${list.length}…` : "Adding…");
      try {
        const r = await fetch(`/api/files/${ref}?name=${encodeURIComponent(file.name)}`, { method: "POST", body: await shrink(file), headers: { "X-Requested-With": "inventory" } });
        if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || `HTTP ${r.status}`);
      } catch (err) { bad.push(`${file.name}: ${err.message}`); }
    }
    e.target.value = "";
    await refresh();
    msg(bad.join(" "));
  };
  $("#files").onclick = async (e) => {
    const b = e.target.closest("[data-delfile]");
    if (!b || !confirm("Delete this file? It can't be undone.")) return;
    try { await api(`/api/file/${b.dataset.delfile}/delete`, {}); await refresh(); } catch (err) { msg(err.message); }
  };
}

// A label's QR code opens this page with the thing's ref after the #.
function openFromHash() {
  let ref = "";
  try { ref = decodeURIComponent(location.hash.slice(1)); } catch (e) { /* not ours */ }
  if (!isItem(ref) && !/^([0-9A-F]{2}:){5}[0-9A-F]{2}$/i.test(ref)) return;
  history.replaceState(null, "", location.pathname); // so a reload doesn't open it again
  if (!isItem(ref)) ref = devOf(ref.toUpperCase())?.mac;
  if (ref) { showOnly(null); goTo("things"); openSheet(ref); }
}
addEventListener("hashchange", () => { if (S.state) openFromHash(); });

// ------------------------------------------------------------------ TO SORT OUT
// What is typed but not saved yet lives in S.drafts, so the 15-second refresh never loses it.
const draft = (d) => ({ label: d.label || "", owner: d.owner || "", room: d.room || "", ...S.drafts[d.mac] });

function nameIdeas(d) {
  const v = draft(d), noun = d.noun || "device";
  const lower = /^i[A-Z]|^[A-Z]{2}/.test(noun) ? noun : noun[0].toLowerCase() + noun.slice(1);
  const own = v.owner.trim() && `${v.owner.trim()}'s ${lower}`;
  const room = v.room.trim() && `${v.room.trim()} ${lower}`;
  return [...new Set([own, room, ...(d.suggest || [])].filter((n) => n && n !== v.label.trim()))].slice(0, 4);
}
const ideaChips = (d) => nameIdeas(d).map((n) => `<button class="idea" data-idea="${esc(n)}">${esc(n)}</button>`).join("");

const maybeSame = (d) => [].concat(d.maybe_same || []).map((m) => byMac()[m]).filter(Boolean);

function reviewCard(d) {
  const g = groupInfo(d.group), v = draft(d);
  const same = maybeSame(d).map((o) => `<div class="same">Could be <b>${esc(o.name)}</b> (last seen ${esc(ago(o.last_seen))}) with a new address.
    <button class="btn small" data-act="same" data-mac="${d.mac}" data-into="${o.mac}">Yes, same device</button></div>`).join("");
  const facts = [d.vendor || (d.random_mac ? "Hides its maker, as most phones do" : "Unknown maker"), d.model, linkLabel(d)];
  const field = (k, ph, list) => `<input type="text" data-f="${k}" value="${esc(v[k])}" placeholder="${esc(ph)}" aria-label="${k === "label" ? "Name" : k === "owner" ? "Person" : "Room"}" ${list ? `list="${list}"` : ""} maxlength="${k === "label" ? 80 : 40}" autocomplete="off">`;
  return `<div class="rev" data-rev="${d.mac}"><span class="ico">${svgIcon(iconFor(d))}</span>
    <div class="main"><div class="n click" data-open="${d.mac}"><b>${esc(d.name)}</b> <span class="tag">${esc(d.auto?.kind || g.label)}</span>${netTag(d)}</div>
    <div class="hint">${esc(facts.filter(Boolean).join(" · "))}</div>
    <div class="hint">First seen ${esc(when(d.first_seen))} · ${d.online ? "online now" : "last seen " + esc(ago(d.last_seen))}</div>${same}
    <div class="quick">${field("label", `Name (now “${d.name}”)`)}${field("owner", "Person", "owners")}${field("room", "Room", "rooms")}
      <button class="btn small ${d.approved ? "" : "primary"}" data-act="keep" data-mac="${d.mac}">${d.approved ? "Save" : "I know it"}</button></div>
    <div class="ideas">${ideaChips(d)}</div></div></div>`;
}

async function saveDraft(mac) {
  const d = byMac()[mac], v = draft(d);
  // saving without typing a name means "this name is fine", so it stops asking
  await api(`/api/device/${mac}`, { ...v, label: v.label.trim() || (d.approved ? d.name : ""), approved: true });
  delete S.drafts[mac];
}

function renderReview() {
  // don't rebuild the list under someone's cursor
  if ($("#view-tidy").contains(document.activeElement) && document.activeElement.matches("input")) return;
  const all = active();
  const fresh = all.filter((d) => !d.approved).sort((a, b) => b.first_seen - a.first_seen);
  const gone = all.filter((d) => d.approved && isGone(d)).sort((a, b) => a.last_seen - b.last_seen);
  const poor = all.filter(isPoor).sort((a, b) => b.online - a.online || a.name.localeCompare(b.name));
  $("#approve-all").hidden = fresh.length < 2;
  $("#new-card").hidden = !fresh.length;
  $("#tidy-none").hidden = !!(fresh.length || gone.length || poor.length);
  $("#review-list").innerHTML = fresh.map(reviewCard).join("");
  $("#names-card").hidden = !poor.length;
  $("#names-list").innerHTML = poor.map(reviewCard).join("");
  $("#gone-card").hidden = !gone.length;
  $("#gone-list").innerHTML = gone.map((d) => {
    const now = d.ip && all.find((o) => o.online && o.ip === d.ip);
    return `<div class="rev"><span class="ico">${svgIcon(iconFor(d))}</span>
      <div class="main click" data-open="${d.mac}"><div class="n"><b>${esc(d.name)}</b></div>
      <div class="hint">Last seen ${esc(ago(d.last_seen))}${now ? ` · ${esc(now.name)} now has its address` : ""}</div></div>
      <button class="btn small" data-act="retire" data-mac="${d.mac}">Retire</button></div>`;
  }).join("");
}
$("#view-tidy").addEventListener("input", (e) => {
  const mac = e.target.closest("[data-rev]")?.dataset.rev;
  if (!mac || !e.target.dataset.f) return;
  (S.drafts[mac] ||= {})[e.target.dataset.f] = e.target.value;
  $(".ideas", e.target.closest("[data-rev]")).innerHTML = ideaChips(byMac()[mac]);
});
$("#view-tidy").addEventListener("keydown", (e) => {
  if (e.key !== "Enter" || !e.target.matches("input[data-f]")) return;
  const row = e.target.closest("[data-rev]");
  e.target.blur();
  $("[data-act=keep]", row).click();
});
$("#view-tidy").addEventListener("click", (e) => {
  const c = e.target.closest("[data-idea]");
  if (!c) return;
  const row = c.closest("[data-rev]"), mac = row.dataset.rev;
  (S.drafts[mac] ||= {}).label = c.dataset.idea;
  $("[data-f=label]", row).value = c.dataset.idea;
  $(".ideas", row).innerHTML = ideaChips(byMac()[mac]);
});

// choices offered while typing an owner or a room
let choicesKey = "";
function renderChoices() {
  const owners = used("owner"), rooms = [...new Set([...used("room"), ...ROOMS])];
  const key = JSON.stringify([owners, rooms]);
  if (key === choicesKey) return;
  choicesKey = key;
  const opts = (l) => l.map((v) => `<option value="${esc(v)}"></option>`).join("");
  $("#owners").innerHTML = opts(owners);
  $("#rooms").innerHTML = opts(rooms);
}

// ------------------------------------------------------------------ ACTIVITY
// A merged device's older events carry its other address.
function devOf(mac) {
  return mac && (byMac()[mac] || S.state.devices.find((d) => (d.merged || []).some((m) => m.mac === mac)));
}
function evRow(e, time) {
  const d = devOf(e.mac);
  return `<div class="ev ${esc(e.kind)}"><time>${esc(time)}</time><span class="k ${esc(e.kind)}"></span>
    ${d ? `<button class="t" data-open="${d.mac}">${esc(e.text)}</button>` : `<span class="t">${esc(e.text)}</span>`}</div>`;
}

// The newest events come with the page state. Searches and older pages are fetched and kept in act.extra.
const filtered = () => !!(S.act.q || S.act.mac);
function shownEvents() {
  const latest = filtered() ? [] : S.state.events[S.evFilter];
  const last = latest.length ? latest[latest.length - 1].id : Infinity;
  return [...latest, ...S.act.extra.filter((e) => e.id < last)];
}
async function fetchEvents(older) {
  const a = S.act, token = ++a.token, shown = older ? shownEvents() : [];
  const p = new URLSearchParams({ filter: S.evFilter });
  if (a.q) p.set("q", a.q);
  if (a.mac) p.set("mac", a.mac);
  if (shown.length) p.set("before", shown[shown.length - 1].id);
  const j = await api(`/api/events?${p}`);
  if (token !== a.token) return; // the search changed meanwhile
  a.extra = [...shown, ...j.events];
  a.more = j.more;
  a.version = S.version;
  a.paged = !!older;
}
const loadOlder = () => fetchEvents(true);
async function setActivityFilter(o) {
  Object.assign(S.act, { extra: [], more: null, paged: false, token: S.act.token + 1 }, o);
  $("#ev-search").value = S.act.q;
  try { if (filtered()) await fetchEvents(); } catch (e) { S.act.more = false; }
  if (S.view === "activity") renderEvents();
}

// One day's events, newest first, with a device's many on/off events folded into one line.
function foldDay(evs) {
  const runs = {};
  for (const e of evs) if (e.mac && (e.kind === "online" || e.kind === "offline")) (runs[(devOf(e.mac) || e).mac] ||= []).push(e);
  const out = [], done = new Set();
  for (const e of evs) {
    const mac = e.kind === "online" || e.kind === "offline" ? (devOf(e.mac) || e).mac : null, run = mac && runs[mac];
    if (!run || run.length < 3) out.push({ e });
    else if (!done.has(mac)) { done.add(mac); out.push({ e, run, mac }); }
  }
  return out;
}
function renderEvents() {
  const evs = shownEvents(), a = S.act;
  const devs = [...S.state.devices].sort((x, y) => (x.name || "").localeCompare(y.name || ""));
  const opts = `<option value="">Every device</option>` + devs.map((d) => `<option value="${d.mac}" ${a.mac === d.mac ? "selected" : ""}>${esc(d.name)}</option>`).join("");
  const sel = $("#ev-device");
  if (sel !== document.activeElement && sel._opts !== opts) { sel.innerHTML = opts; sel._opts = opts; }
  sel.value = a.mac;
  $("#older").hidden = !(a.more ?? (!filtered() && evs.length >= PAGE));
  const days = [];
  for (const e of evs) {
    const day = new Date(e.ts * 1000).toDateString();
    if (days[days.length - 1]?.day !== day) days.push({ day, evs: [] });
    days[days.length - 1].evs.push(e);
  }
  $("#events").innerHTML = days.map(({ day, evs: l }) => `<h3 class="day">${esc(dayName(l[0].ts))}</h3>` + foldDay(l).map(({ e, run, mac }) => {
    if (!run) return evRow(e, clock(e.ts));
    const key = `${day}|${mac}`, open = S.openRuns.has(key), d = devOf(mac), name = d ? d.name : e.text.replace(/ (came online|went offline).*$/, "");
    return `<div class="ev run"><time>${esc(clock(e.ts))}</time><span class="k ${esc(e.kind)}"></span>
      <button class="t" data-run="${esc(key)}" aria-expanded="${open}"><b>${esc(name)}</b> came and went <span class="hint">${run.length} changes, ${esc(clock(run[run.length - 1].ts))}–${esc(clock(run[0].ts))} · ${open ? "hide" : "show"}</span></button></div>
      ${open ? `<div class="run-list">${run.map((x) => evRow(x, clock(x.ts))).join("")}</div>` : ""}`;
  }).join("")).join("") || `<div class="empty">${filtered() ? "Nothing matches." : "Nothing yet."}</div>`;
}
const PAGE = 150;
$("#events").addEventListener("click", (e) => {
  const b = e.target.closest("[data-run]");
  if (!b) return;
  const k = b.dataset.run;
  S.openRuns.has(k) ? S.openRuns.delete(k) : S.openRuns.add(k);
  renderEvents();
  $(`[data-run="${CSS.escape(k)}"]`)?.focus();
});
$("#ev-filter").addEventListener("click", (e) => {
  const b = e.target.closest("button"); if (!b) return;
  S.evFilter = b.dataset.f;
  $$("#ev-filter button").forEach((x) => x.classList.toggle("on", x === b));
  setActivityFilter({});
});
let searchTimer = null;
$("#ev-search").addEventListener("input", (e) => {
  clearTimeout(searchTimer);
  const q = e.target.value;
  searchTimer = setTimeout(() => setActivityFilter({ q: q.trim() ? q : "" }), 250);
});
$("#ev-device").addEventListener("change", (e) => setActivityFilter({ mac: e.target.value }));

// ------------------------------------------------------------------ SETTINGS
function renderRouter() {
  const st = S.state, r = st.router, se = st.settings;
  $("#router-card").innerHTML = `<div class="row between"><h2>Router</h2>
    ${r.paused ? '<button class="btn small" data-act="resume">Resume</button>' : '<button class="btn small" data-act="pause">Pause 15 min</button>'}</div>
    <div class="hint">Pause frees the router's single admin session so you can log in to its web page.</div>
    <dl class="kv">
      <dt>Model</dt><dd>${esc(r.model ? "ASUS " + r.model : "–")}</dd>
      <dt>Firmware</dt><dd>${esc(r.firmware || "–")}</dd>
      <dt>Address</dt><dd>${esc(r.url)}</dd>
      <dt>Status</dt><dd>${r.paused ? "Paused" : r.ok ? '<span class="tag good">connected</span>' : r.ok === false ? `<span class="tag bad">error</span> ${esc(r.error || "")}` : "connecting"}</dd>
      <dt>Client list</dt><dd>${esc(ago(r.last_clients))}</dd>
      <dt>Certificate</dt><dd class="mono">${esc(r.cert || "plain HTTP")}<br><span class="hint">${r.cert ? (r.cert_fixed ? "Pinned in .env (ROUTER_CERT_SHA256)" : "Pinned on first connection") : ""}</span></dd>
      <dt>Per-device traffic</dt><dd>${esc({ on: "On (Traffic Analyzer)", unavailable: "Not available. Turn on Traffic Analyzer", off: "Off", auto: "Checking…" }[S.live?.device_traffic || se.device_traffic] || "–")}</dd>
    </dl>`;
  renderSettings();
}

const EVERY = { scan_seconds: [60, 120, 300, 600, 1800], clients_seconds: [30, 60, 120, 300], offline_after: [180, 300, 600, 900, 1800, 3600] };
const dur = (s) => (s % 60 ? `${s} seconds` : plural(s / 60, "minute"));
function renderSettings() {
  // leave the cards alone while someone is using them
  const st = S.state, sc = st.scan, se = st.settings, a = document.activeElement;
  const busy = (id) => $(id).contains(a) && a.matches("input[type=text], input[type=url], select") || (id === "#alerts-card" && $("#hook")?.value);
  const sw = (k, label, hint = "") => `<label class="set"><span class="main"><b>${label}</b>${hint ? `<span class="hint">${hint}</span>` : ""}</span><input type="checkbox" class="switch" data-set="${k}" ${se[k] ? "checked" : ""}></label>`;
  const every = (k, label, hint = "") => `<label class="set"><span class="main"><b>${label}</b>${hint ? `<span class="hint">${hint}</span>` : ""}</span><select data-set="${k}">${
    [...new Set([...EVERY[k], se[k]])].sort((x, y) => x - y).map((v) => `<option value="${v}" ${v === se[k] ? "selected" : ""}>${dur(v)}</option>`).join("")}</select></label>`;
  if (!busy("#alerts-card")) {
    const watched = active().filter((d) => d.watch), rest = active().filter((d) => !d.watch && !d.is_self).sort((x, y) => x.name.localeCompare(y.name)), al = se.alert_state || {};
    $("#alerts-card").innerHTML = `<h2>Alerts</h2>
      <div class="hint">Alerts always show on Home and in Activity. Add an address to get them on your phone too: a topic from the free ntfy app, or a Slack, Discord or Home Assistant webhook.</div>
      ${se.alerts ? `<div class="set"><span class="main"><b>Sending to ${esc(se.alerts)}</b><span class="hint">${al.error ? `<span class="tag bad">problem</span> ${esc(al.error)}` : al.last ? `Last one sent ${esc(ago(al.last))}` : "Nothing sent since the app started"}</span></span>
        <button class="btn small" data-act="alert-test">Send a test</button><button class="btn small danger" data-act="alert-remove">Remove</button></div>` : ""}
      <div class="row hook"><input type="text" id="hook" inputmode="url" placeholder="${se.alerts ? "Replace with another address…" : "https://ntfy.sh/your-secret-topic"}" aria-label="Alert address" autocomplete="off" maxlength="500">
        <button class="btn small primary" data-act="alert-save">Save</button></div>
      ${sw("alert_new", "New devices", "Something joins for the first time, or a retired device returns")}
      ${sw("alert_watch", "Chosen devices going offline", `Sent about ${dur(se.offline_after)} after a device drops, and again when it's back`)}
      <h3>Devices you're watching</h3>
      ${watched.map((d) => `<div class="set"><span class="ico">${svgIcon(iconFor(d))}</span><span class="main click" data-open="${d.mac}"><b>${esc(d.name)}</b><span class="hint">${d.online ? "online" : `offline, last seen ${esc(ago(d.last_seen))}`}</span></span>
        <button class="btn small" data-act="unwatch" data-mac="${d.mac}">Stop</button></div>`).join("") || `<div class="hint">None yet. Choose things that should always be on: a camera, a powerline adapter, a smart hub. Phones come and go, so leave those out.</div>`}
      <select id="watch-add" aria-label="Watch another device"><option value="">Watch another device…</option>${rest.map((d) => `<option value="${d.mac}">${esc(d.name)}${d.ip ? ` (${esc(d.ip)})` : ""}</option>`).join("")}</select>`;
  }
  if (!busy("#items-card")) $("#items-card").innerHTML = `<h2>Purchases</h2><label class="set"><span class="main"><b>Currency</b><span class="hint">Used for every price</span></span>
    <select data-set="currency">${se.currencies.map((c) => `<option ${c === se.currency ? "selected" : ""}>${c}</option>`).join("")}</select></label>`;
  if (!busy("#line-card")) $("#line-card").innerHTML = `<h2>Broadband line</h2>
    <div class="hint">If you run a line monitor such as Huawei Line Monitor, <b>What's wrong?</b> can tell a line fault from a fault at home. Leave this empty if you don't.</div>
    <div class="row hook"><input type="text" id="line-url" inputmode="url" placeholder="http://192.168.50.10:8087" value="${esc(se.line_monitor || "")}" aria-label="Line monitor address" autocomplete="off" maxlength="500">
      <button class="btn small primary" data-act="line-save">Save</button></div>`;
  if (!busy("#scan-card")) $("#scan-card").innerHTML = `<div class="row between"><h2>Finding devices</h2>
    <button class="btn small" data-act="scan" ${!sc.enabled || sc.running ? "disabled" : ""}>${sc.running ? "Scanning…" : "Scan now"}</button></div>
    <div class="hint">${sc.enabled ? `Scanning ${esc(sc.subnet || "")}. Last scan ${esc(ago(sc.last))}${sc.last ? `, ${sc.found} answered` : ""}.` : `The network scan is off. ${esc(sc.error || "")}`}</div>
    ${every("scan_seconds", "Scan the network every")}
    ${every("clients_seconds", "Read the router's list every", "Wi-Fi signal history is recorded at the same time")}
    ${every("offline_after", "Call a device offline after")}
    ${sw("mdns", "Bonjour names", "Apple devices, Chromecasts, printers")}
    ${sw("ssdp", "UPnP names", "TVs, NAS, consoles")}
    ${sw("netbios", "Windows names")}
    ${sw("port_probe", "Check common ports on new devices", "Recognises more devices and finds their web pages. Some security software notices it")}
    <div class="actions">${se.changed.length ? '<button class="btn small" data-act="settings-reset">Back to the .env settings</button>' : ""}
      <a class="link" href="/api/export.csv">Export CSV</a><a class="link" href="/api/export.json">Export JSON</a></div>`;
}
$("#view-settings").addEventListener("change", async (e) => {
  const el = e.target;
  try {
    if (el.id === "watch-add" && el.value) { const mac = el.value; el.blur(); await api(`/api/device/${mac}`, { watch: true }); }
    else if (el.dataset.set) { el.blur(); await api("/api/settings", { [el.dataset.set]: el.type === "checkbox" ? el.checked : el.dataset.set === "currency" ? el.value : +el.value }); }
    else return;
  } catch (err) { alert(err.message); }
  loadState(true);
});
$("#view-settings").addEventListener("keydown", (e) => { if (e.key === "Enter" && e.target.id === "hook") $("[data-act=alert-save]").click(); if (e.key === "Enter" && e.target.id === "line-url") $("[data-act=line-save]").click(); });

// ------------------------------------------------------------------ ONE THING
// The panel for a device or an item. It opens for reading; Edit turns it into a form that saves each field as you leave it.
// S.sel = its ref, or "new" for an item that hasn't been added yet. S.full = the device's details from the server.
async function openSheet(ref, o = {}) {
  leaveField();
  if ($("#sheet").hidden) S.opener = document.activeElement;
  Object.assign(S, { sel: ref, edit: ref === "new" || !!o.edit, full: null, folds: {}, failed: new Set() });
  $("#sheet").hidden = $("#sheet-bg").hidden = false;
  $("#f-msg").textContent = "";
  $("#sh-body").innerHTML = "";
  $("#sh-scroll").scrollTop = 0;
  refreshSheetHeader();
  $("#sh-close").focus();
  $$("#map .node").forEach((n) => n.classList.toggle("sel", n.dataset.mac === ref));
  highlight(ref);
  if (ref !== "new" && !isItem(ref)) {
    try {
      const d = await api(`/api/device/${ref}`);
      if (S.sel !== ref) return;
      S.full = d;
    } catch (e) { if (S.sel === ref) $("#sh-body").innerHTML = `<div class="empty">${esc(e.message)}</div>`; return; }
  }
  renderSheet();
  if (o.fix) $("#fix-card")?.scrollIntoView({ block: "center" });
}
function refreshSheetHeader() {
  const t = S.sel === "new" ? { name: "New item", icon: "box" } : thingOf(S.sel);
  $("#sh-icon").innerHTML = svgIcon(t?.icon || "box");
  $("#sh-name").textContent = t ? t.name : "Not found";
  $("#sh-sub").innerHTML = !t ? "" : S.sel === "new" ? "Something that isn't on the network"
    : [esc(t.kind), t.room && esc(t.room), t.dev && (t.dev.online ? '<span class="nowrap"><span class="dot on"></span> Online</span>' : `Last seen ${esc(ago(t.dev.last_seen))}`)].filter(Boolean).join(" · ");
  $("#sh-edit").hidden = !t || S.sel === "new";
  $("#sh-edit").textContent = S.edit ? "Done" : "Edit";
}
function closeSheet() {
  if ($("#sheet").hidden) return;
  leaveField();
  $("#sheet").hidden = $("#sheet-bg").hidden = true;
  S.sel = null;
  $$("#map .node.sel").forEach((n) => n.classList.remove("sel"));
  highlight(S.hover);
  if (S.opener?.isConnected) S.opener.focus({ preventScroll: true });
}
$("#sh-close").onclick = closeSheet;
$("#sheet-bg").onclick = closeSheet;
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") closeSheet();
  if (e.key !== "Tab" || $("#sheet").hidden) return; // keep the keyboard inside the panel
  const f = $$("button, a[href], input, select, textarea, summary", $("#sheet")).filter((el) => !el.disabled && el.offsetParent);
  const [a, z] = [f[0], f[f.length - 1]];
  if (!$("#sheet").contains(document.activeElement)) { e.preventDefault(); a.focus(); }
  else if (e.shiftKey ? document.activeElement === a : document.activeElement === z) { e.preventDefault(); (e.shiftKey ? z : a).focus(); }
});

// ---- saving. A field saves when it changes and you leave it, one request at a time, in order.
let saving = Promise.resolve();
const leaveField = () => { if ($("#sheet").contains(document.activeElement)) document.activeElement.blur(); };
document.addEventListener("visibilitychange", () => { if (document.hidden) leaveField(); });
function valueOf(el) {
  const k = el.dataset.k, v = el.type === "checkbox" ? el.checked : k === "own.price" ? parsePrice(el.value) : el.value;
  return k.startsWith("own.") ? { own: { [k.slice(4)]: v === "" ? null : v } } : { [k]: v };
}
const say = (text, bad) => { $("#f-msg").textContent = text; $("#f-msg").classList.toggle("bad", !!bad); };
function saveField(el) {
  const ref = S.sel, k = el.dataset.k, name = thingOf(ref)?.name;
  saving = saving.then(async () => {
    try {
      const j = await api(isItem(ref) ? `/api/items/${ref}` : `/api/device/${ref}`, valueOf(el));
      if (S.sel === ref) { S.failed.delete(k); if (!isItem(ref)) S.full = j; }
      delete S.drafts[ref];
      await loadState(true);
      if (S.sel === ref && !S.failed.size) say("Saved");
    } catch (e) {
      if (S.sel === ref) { S.failed.add(k); if (el.type === "checkbox") el.checked = !el.checked; say(e.message, true); }
      else alert(`${name}: a change wasn't saved. ${e.message}`);
    }
  });
  return saving;
}
$("#sh-body").addEventListener("change", (e) => { if (e.target.dataset.k && S.sel !== "new") saveField(e.target); });
$("#sh-edit").onclick = async () => {
  if (!S.edit) { S.edit = true; say(""); renderSheet(); $("#sh-scroll").scrollTop = 0; return; }
  const ref = S.sel;
  leaveField();
  await saving;
  if (S.sel !== ref || S.failed.size) return; // the message says what is wrong
  S.edit = false;
  say("");
  renderSheet();
  $("#sh-scroll").scrollTop = 0;
};
async function addItem() {
  const body = { own: {} };
  try {
    for (const el of $$("#sh-body [data-k]")) { const { own, ...o } = valueOf(el); Object.assign(body, o); Object.assign(body.own, own); }
    const j = await api("/api/items", body);
    await loadState(true);
    openSheet(j.ref);
  } catch (err) { say(err.message, true); }
}

// Anything that can have devices behind it. Network gear first.
function parents(d) {
  return active().filter((p) => p.mac !== d.mac && !p.is_router && !p.via && (p.group === "network" || p.mac === d.via));
}
function mergeTargets(d) {
  return S.state.devices.filter((o) => o.mac !== d.mac && !o.is_router && !o.mesh_node)
    .sort((a, b) => (b.group === d.group) - (a.group === d.group) || a.name.localeCompare(b.name));
}

function renderSheet() {
  const t = S.sel === "new" ? { ...itemThing({ name: "", category: "appliance" }), ref: "new" } : thingOf(S.sel);
  refreshSheetHeader();
  if (!t) { $("#sh-body").innerHTML = `<div class="empty">This has been deleted.</div>`; return; }
  const d = S.full;
  $("#sh-body").innerHTML = S.edit ? editForm(t, d) : readView(t, d);
  for (const el of $$("#sh-body .fold")) {
    el.open = S.folds[el.id] ?? el.open;
    el.ontoggle = () => { S.folds[el.id] = el.open; if (el.id === "sig-box" && el.open) loadSignal(d, 1).catch(() => {}); };
  }
  if ($("#files")) bindFiles(t.ref);
  if (S.edit) bindEdit(t);
  else bindRead(t, d);
}

// ---- reading
const fact = (k, v) => (v ? `<div class="fact"><span>${esc(k)}</span><span>${v}</span></div>` : "");
function readView(t, d) {
  const o = t.own, sig = signalOf(d || {});
  const act = [];
  if (d?.page) act.push(`<a class="btn" href="${esc(d.page)}" target="_blank" rel="noopener noreferrer">${svgIcon("open")}Open its page</a>`);
  else if (d?.online && d.ip && !d.signals?.ports) act.push(`<button class="btn" id="f-page">${svgIcon("open")}Find its page</button>`);
  if (d && !d.online && d.can_wake) act.push(`<button class="btn" id="f-wake">${svgIcon("power")}Wake it up</button>`);
  const facts = [
    fact("Person", esc(t.owner || "")),
    d ? fact("Connection", esc(linkLabel(d)) + (d.mesh_parent ? `, through ${esc(byMac()[d.mesh_parent]?.name || d.mesh_parent)}` : "") + netTag(d)) : "",
    sig !== null ? fact("Wi-Fi", `${bars(d)} ${signalWord(sig)}`) : "",
    fact("Model", esc([o.maker, o.model || d?.model].filter(Boolean).join(" "))),
    fact("Serial number", o.serial ? `<span class="mono">${esc(o.serial)}</span>` : ""),
    fact("Bought", esc([day(o.bought), o.shop].filter(Boolean).join(", "))),
    fact("Price", o.price != null ? esc(money(o.price)) : ""),
    fact("Warranty", warrantyTag(o)),
    fact("Notes", t.notes ? `<span class="notes">${esc(t.notes)}</span>` : ""),
  ].join("");
  if (d && !d.is_router && !d.retired) act.push(`<button class="btn" data-check="${d.mac}">${svgIcon("question")}What's wrong?</button>`);
  return `${d && (!d.approved || maybeSame(d).length) ? newCard(d) : ""}
    ${act.length ? `<div class="actions main-actions">${act.join("")}</div>` : ""}<div class="hint center" id="f-top" role="status"></div>
    ${d ? fixCard(d) : ""}
    ${facts ? `<div class="card list">${facts}</div>` : ""}
    ${d && !d.is_self ? `<div class="card list"><label class="set"><span class="main">Tell me if it goes offline</span><input type="checkbox" class="switch" data-k="watch" ${d.watch ? "checked" : ""}></label></div>` : ""}
    ${filesBox()}
    <div class="card list">
      ${d ? `<details class="fold" id="sig-box" hidden><summary>Wi-Fi signal</summary><div class="seg small">${[[1, "24 h"], [7, "7 days"], [30, "30 days"]].map(([n, l]) => `<button data-days="${n}">${l}</button>`).join("")}</div>
        <div id="sig-plot"></div><div class="hint" id="sig-read"></div></details>
      <details class="fold" id="fold-hist"><summary>History</summary>${(d.events || []).slice(0, 8).map((e) => `<div class="ev"><time>${esc(when(e.ts))}</time><span class="k ${esc(e.kind)}"></span><span class="t">${esc(e.text)}</span></div>`).join("") || '<div class="hint">Nothing yet.</div>'}
        ${(d.events || []).length > 8 ? `<div class="actions"><button class="btn small" data-go="activity" data-device="${d.mac}">See all</button></div>` : ""}</details>
      <details class="fold" id="fold-net"><summary>Network details</summary>${netDetails(d)}</details>` : ""}
      <details class="fold" id="fold-more"><summary>${d && !d.is_router ? "Label, merge or remove" : d ? "Label" : "Label or delete"}</summary>${d ? manage(d) : `<div class="actions"><button class="btn small" id="f-print">Print a label</button><button class="btn small danger" id="i-del">Delete item</button></div>`}</details>
    </div>`;
}
function newCard(d) {
  const old = maybeSame(d);
  return `<div class="card ask"><b>${d.approved ? "Did you already have this device?" : "Do you know this device?"}</b>
    <div class="hint"${d.approved ? " hidden" : ""}>It first joined ${esc(when(d.first_seen))}.${d.vendor ? ` Made by ${esc(d.vendor)}.` : d.random_mac ? " It hides its maker, as most phones do." : ""} If it isn't yours, block it in your router's app and change the Wi-Fi password.</div>
    ${old.map((o) => `<div class="same">It could be <b>${esc(o.name)}</b>, last seen ${esc(ago(o.last_seen))}, with a new address.
      <button class="btn small" data-same="${o.mac}">Yes, same device</button></div>`).join("")}
    <div class="actions">${old.length ? '<button class="btn" id="f-know">Another one of ours</button>' : '<button class="btn primary" id="f-know">Yes, I know it</button>'}</div></div>`;
}
function netDetails(d) {
  const sig = d.signals || {}, md = sig.mdns || {}, sd = sig.ssdp || {}, auto = d.auto || {};
  const live = LIVE.includes(S.view) && S.live?.devices?.[d.mac];
  const kv = (k, v) => (v ? `<dt>${esc(k)}</dt><dd>${v}</dd>` : "");
  const found = [["Router", sig.router?.name], ["DNS", sig.ptr], ["Bonjour", md.hostname], ["NetBIOS", sig.netbios], ["UPnP", sd.friendlyName]]
    .filter(([, v]) => v).map(([k, v]) => `${esc(v)} <span class="tag">${k}</span>`).join("<br>");
  return `<dl class="kv">
      ${kv("IP address", esc(d.ip || "–"))}
      ${kv("MAC", `<span class="mono">${esc(macNow(d))}</span>${d.random_mac ? ' <span class="tag">private</span>' : ""}`)}
      ${kv("Maker", esc(d.vendor || (d.random_mac ? "Hidden by a private MAC" : "Unknown")))}
      ${kv("Signal", signalOf(d) !== null ? `${dbm(d.rssi)} dBm` : "")}
      ${kv("Link rate", d.link_tx ? `${d.link_tx} / ${d.link_rx ?? "–"} Mbps` : "")}
      ${kv("Traffic now", live ? `↓ ${fmtRate(live.down)} · ↑ ${fmtRate(live.up)} Mbps` : "")}
      ${kv("First seen", esc(when(d.first_seen)))}
      ${kv("Seen by", Object.entries(d.seen || {}).map(([k, v]) => `${esc(k)} ${esc(ago(v))}`).join(", "))}
      ${kv("Names", found)}
      ${kv("Bonjour", (md.services || []).map(esc).join(", "))}
      ${kv("Bonjour names", (md.instances || []).map(esc).join(", "))}
      ${kv("Bonjour info", Object.entries(md.txt || {}).map(([k, v]) => `${esc(k)}=${esc(v)}`).join(", "))}
      ${kv("UPnP", esc([sd.manufacturer, sd.modelName, sd.modelDescription].filter(Boolean).join(" ")))}
      ${kv("UPnP server", esc(sd.server || ""))}
      ${kv("Open ports", sig.ports ? sig.ports.map((p) => `<span class="tag">${p}</span>`).join(" ") || "None of the common ones" : "Not checked")}
    </dl>
    <div class="actions"><button class="btn small" id="f-probe" ${d.online && d.ip ? "" : "disabled"}>Check common ports</button></div>
    <h3>Why “${esc(groupInfo(auto.group).label)}”</h3>
    <ul class="why">${(auto.why || []).map((w) => `<li>${esc(w)}</li>`).join("")}</ul>
    <div class="hint">Confidence: ${esc(auto.confidence || "–")}${d.group_manual ? ". You chose the type yourself" : ""}</div>
    <h3>Addresses used</h3>
    <dl class="kv">${(d.ips || []).map((i) => `<dt class="mono">${esc(i.ip)}</dt><dd>${esc(when(i.first_seen))} to ${esc(when(i.last_seen))}</dd>`).join("") || "<dd>–</dd>"}</dl>`;
}
function manage(d) {
  return `<div class="actions"><button class="btn small" id="f-print">Print a label</button></div>
    ${d.is_router ? "" : `<h3>Same device?</h3>
    <div class="hint">Phones sometimes return with a new private address, and laptops have separate Wi-Fi and wired cards. Merging keeps one entry with both histories. You can split it again.</div>
    ${(d.merged || []).map((m) => `<div class="merged"><span class="mono">${esc(m.mac)}</span> <span class="hint">${esc(m.name || "")}</span><button class="btn small" data-split="${m.mac}">Split</button></div>`).join("")}
    ${d.is_self || d.mesh_node ? "" : `<div class="row merge-row"><select id="f-into" aria-label="Merge into"><option value="">Merge into…</option>${mergeTargets(d).map((o) =>
      `<option value="${o.mac}">${esc(o.name)} (${esc(o.ip || "")}, ${o.online ? "online" : esc(ago(o.last_seen))})</option>`).join("")}</select>
      <button class="btn small" id="f-merge">Merge</button></div>`}
    <h3>No longer in use?</h3>
    <div class="hint">${d.retired ? "Retired: hidden from the lists and the map, with its history kept." : "Retiring hides a device but keeps its details and history. You're told if it ever comes back."}${!d.retired && d.online ? " It has to be offline first." : ""}</div>
    <div class="actions">${d.retired ? '<button class="btn small" id="f-retire">Bring back</button>' : `<button class="btn small" id="f-retire" ${d.online ? "disabled" : ""}>Retire</button>`}
      <button class="btn danger small" id="f-forget">Remove for good</button></div>`}`;
}

function bindRead(t, d) {
  $("#f-print").onclick = () => startLabels([t.ref]);
  if ($("#i-del")) $("#i-del").onclick = async () => {
    const n = filesOf(t.ref).length;
    if (!confirm(`Delete ${t.name}${n ? ` and its ${plural(n, "file")}` : ""}? It can't be undone.`)) return;
    try { await api(`/api/items/${t.ref}/delete`, {}); closeSheet(); loadState(true); } catch (err) { say(err.message, true); }
  };
  if (!d) return;
  const reload = async () => { const nd = await api(`/api/device/${d.mac}`); if (S.sel !== d.mac) return false; S.full = nd; renderSheet(); return true; };
  bindFix(d);
  loadSignal(d, 1).catch(() => {});
  $$("#sig-box [data-days]").forEach((b) => (b.onclick = () => loadSignal(d, +b.dataset.days).catch(() => {})));
  if ($("#f-know")) $("#f-know").onclick = async (e) => {
    e.currentTarget.disabled = true;
    try {
      const nd = await api(`/api/device/${d.mac}`, { approved: true, other: true });
      await loadState(true);
      if (S.sel !== d.mac) return;
      S.full = nd;
      S.edit = !nd.label; // no name of its own yet: ask for one now
      renderSheet();
      if (S.edit) $("#f-label").focus();
    } catch (err) { say(err.message, true); }
  };
  if ($("#f-page")) $("#f-page").onclick = async (e) => {
    e.currentTarget.disabled = true;
    $("#f-top").textContent = "Looking…";
    try {
      await api(`/api/device/${d.mac}/probe`, {});
      if (await reload() && !S.full.page) $("#f-top").textContent = "It doesn't seem to have a page of its own.";
    } catch (err) { if ($("#f-top")) $("#f-top").textContent = err.message; }
  };
  if ($("#f-wake")) $("#f-wake").onclick = async (e) => {
    e.currentTarget.disabled = true;
    try { await api(`/api/device/${d.mac}/wake`, {}); $("#f-top").textContent = "Signal sent. If the device allows it, it comes online in a minute or two."; }
    catch (err) { $("#f-top").textContent = err.message; }
  };
  $("#f-probe").onclick = async (e) => {
    e.target.disabled = true; e.target.textContent = "Checking…";
    try { await api(`/api/device/${d.mac}/probe`, {}); await reload(); } catch (err) { say(err.message, true); }
  };
  const act = async (path, body, next) => {
    try {
      const nd = await api(path, body);
      delete S.drafts[d.mac];
      await loadState(true);
      if (next) openSheet(next); else if (S.sel === d.mac) { S.full = nd; renderSheet(); }
    } catch (err) { say(err.message, true); }
  };
  $$("#sh-body [data-same]").forEach((b) => (b.onclick = () => act(`/api/device/${d.mac}/merge`, { into: b.dataset.same }, b.dataset.same)));
  if ($("#f-merge")) $("#f-merge").onclick = () => {
    const into = $("#f-into").value, o = byMac()[into];
    if (o && confirm(`Merge ${d.name} into ${o.name}? One entry stays, called ${o.name}.`)) act(`/api/device/${d.mac}/merge`, { into }, into);
  };
  $$("[data-split]", $("#sh-body")).forEach((b) => (b.onclick = () => act(`/api/device/${d.mac}/split`, { mac: b.dataset.split })));
  if ($("#f-retire")) $("#f-retire").onclick = () => act(`/api/device/${d.mac}`, { retired: !d.retired });
  if ($("#f-forget")) $("#f-forget").onclick = async () => {
    if (!confirm(`Remove ${d.name} from the inventory? ${hasOwn(d.own) || filesOf(d.mac).length ? "Its purchase details and receipts are deleted too, for good. " : ""}If it is still on the network it will come back as a new device.`)) return;
    try { await api(`/api/device/${d.mac}/forget`, {}); closeSheet(); loadState(true); } catch (err) { say(err.message, true); }
  };
}

// ---- editing. data-k names the field for the server; own.* are purchase details.
function editForm(t, d) {
  const o = t.own, isNew = t.ref === "new";
  const f = (k, label, v, extra = "") => `<div class="form-row"><label for="f-${k.replace("own.", "o-")}">${label}</label><input type="text" id="f-${k.replace("own.", "o-")}" data-k="${k}" value="${esc(v ?? "")}" autocomplete="off" ${extra}></div>`;
  const kinds = d ? [`<option value="auto">Automatic (${esc(groupInfo(d.auto?.group).label)})</option>`].concat(S.state.groups.map((g) => `<option value="${g.id}" ${d.group_manual === g.id ? "selected" : ""}>${esc(g.label)}</option>`))
    : Object.entries(CATS).map(([k, [l]]) => `<option value="${k}" ${t.category === k ? "selected" : ""}>${l}</option>`);
  return `<div class="card">
      ${d ? f("label", "Name", d.label, `placeholder="${esc(d.name)}" maxlength="80"`) : f("name", "Name", t.name, 'placeholder="Washing machine" maxlength="80"')}
      ${d && !d.label && d.suggest?.length ? `<div class="ideas" id="f-ideas">${d.suggest.slice(0, 4).map((n) => `<button type="button" class="idea" data-idea="${esc(n)}">${esc(n)}</button>`).join("")}</div>` : ""}
      <div class="two">${f("owner", "Person", t.owner, 'list="owners" placeholder="Whose is it?" maxlength="40"')}${f("room", "Room", t.room, 'list="rooms" placeholder="Where is it?" maxlength="40"')}</div>
      <div class="form-row"><label for="f-kind">Type</label><select id="f-kind" data-k="${d ? "group" : "category"}">${kinds.join("")}</select></div>
      ${!d || d.is_router || d.mesh_node ? "" : `<div class="form-row"><label for="f-via">Connected through</label><select id="f-via" data-k="via">
        <option value="">The router directly</option>${parents(d).map((p) => `<option value="${p.mac}" ${d.via === p.mac ? "selected" : ""}>${esc(p.name)}</option>`).join("")}</select>
        ${d.indirect ? '<div class="hint">The router says “wired”, but this kind of device only has Wi-Fi. It is probably on an extender or powerline adapter: choose which one.</div>' : ""}</div>`}
      <div class="form-row"><label for="f-notes">Notes</label><textarea id="f-notes" data-k="notes" maxlength="2000">${esc(t.notes || "")}</textarea></div>
    </div>
    <h2 class="list-h">Purchase and warranty</h2>
    <div class="card">
      ${S.state.settings.password ? "" : '<div class="hint">This page has no password, so anyone on your Wi-Fi can see what you add here.</div>'}
      <div class="two">${f("own.maker", "Maker", o.maker, 'maxlength="60"')}${f("own.model", "Model", o.model, 'maxlength="80"')}</div>
      ${f("own.serial", "Serial number", o.serial, 'maxlength="80"')}
      <div class="two">${f("own.shop", "Bought from", o.shop, 'maxlength="80"')}${f("own.price", `Price (${esc(S.state.settings.currency)})`, o.price, 'inputmode="decimal" maxlength="20"')}</div>
      <div class="two"><div class="form-row"><label for="f-o-bought">Bought on</label><input type="date" id="f-o-bought" data-k="own.bought" value="${esc(o.bought || "")}"></div>
        <div class="form-row"><label for="f-o-warranty">Warranty until</label><input type="date" id="f-o-warranty" data-k="own.warranty" value="${esc(o.warranty || "")}"></div></div>
      <div class="ideas" id="o-years"><span class="hint">Warranty length</span>${[1, 2, 3, 5].map((n) => `<button type="button" class="idea" data-y="${n}">${plural(n, "year")}</button>`).join("")}</div>
    </div>
    ${isNew ? '<div class="hint">You can add receipts and photos once it is added.</div><div class="actions"><button class="btn primary" id="i-add">Add item</button></div>' : filesBox()}
    ${d ? `<h2 class="list-h">Network</h2><div class="card">${f("url", "Its web page", d.url, `inputmode="url" placeholder="${esc(d.page || "http://…")}" maxlength="300"`)}
      <label class="set"><span class="main">I know this device</span><input type="checkbox" class="switch" data-k="approved" ${d.approved ? "checked" : ""}></label></div>` : ""}`;
}
function bindEdit(t) {
  if (t.ref === "new") {
    $("#i-add").onclick = async (e) => { const b = e.currentTarget; b.disabled = true; await addItem(); b.disabled = false; };
    if (matchMedia("(hover: hover)").matches) $("#f-name").focus();
  }
  const set = (el, v) => { el.value = v; el.dispatchEvent(new Event("change", { bubbles: true })); };
  if ($("#f-ideas")) $("#f-ideas").onclick = (e) => { const b = e.target.closest("[data-idea]"); if (b) set($("#f-label"), b.dataset.idea); };
  $("#o-years").onclick = (e) => {
    const b = e.target.closest("[data-y]");
    if (!b) return;
    if (!$("#f-o-bought").value) { say("Choose the day you bought it first", true); $("#f-o-bought").focus(); return; }
    set($("#f-o-warranty"), addYears($("#f-o-bought").value, +b.dataset.y));
  };
}

// ------------------------------------------------------------------ start
let liveTimer = null;
function startLive() {
  clearInterval(liveTimer);
  const ms = Math.max(2, S.state?.settings?.live_seconds || 3) * 1000;
  liveTimer = setInterval(loadLive, ms);
}
(async () => {
  let v = "home";
  try { v = sessionStorage.getItem("view") || "home"; } catch (e) { /* ignore */ }
  try {
    const g = localStorage.getItem("groupBy"), l = localStorage.getItem("layoutAs");
    if (["type", "room", "owner", "none"].includes(g)) S.groupBy = g;
    if (l === "table") S.layoutAs = l;
  } catch (e) { /* private mode */ }
  await loadState(true);
  if (!S.state) { setTimeout(() => location.reload(), 10000); return; } // the app is still starting
  showView(v !== "labels" && TITLES[v] ? v : "home");
  openFromHash();
  startLive();
  setInterval(() => loadState(false), 15000);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) { loadState(false); loadLive(); } });
})();
