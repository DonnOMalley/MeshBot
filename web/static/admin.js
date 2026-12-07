// ── Admin dashboard — overview panels for Claude, Storage and Pi-hole ──
// Admin only: the server returns 403 to anyone not signed in as admin.
// Each panel loads on its own, so one slow or broken source never blanks the others.
// Every value shown here is set as text, never HTML.

"use strict";

const _AD_REFRESH_MS = 30_000;
const _AD_WEEK_MS = 7 * 24 * 60 * 60 * 1000;
let _adTimer = null;

document.addEventListener("DOMContentLoaded", () => {
  const label = document.getElementById("refresh-label");
  if (label) label.textContent = "Auto-refresh: 30s";
  _adLoadAll();
  _adTimer = setInterval(_adLoadAll, _AD_REFRESH_MS);
});

// Header "Refresh" button.
function refreshAll() {
  _adLoadAll();
}

function _adLoadAll() {
  _adLoadClaude();
  _adLoadStorage();
  if (document.getElementById("ad-pihole")) _adLoadPihole(); // the panel is left out when the Pi-hole is off
}

async function _adFetch(url) {
  const res = await fetch(url);
  const result = await res.json();
  if (res.status === 403 && result.auth_required) {
    clearInterval(_adTimer);
    window.location.href = "/admin/login";
    throw new Error(result.error);
  }
  if (!res.ok) throw new Error(result.error || "Request failed.");
  return result;
}

function _adShowError(prefix, message) {
  document.getElementById(`ad-${prefix}-tiles`).replaceChildren(_adEl("p", "ad-message cl-error", message));
  document.getElementById(`ad-${prefix}-foot`).textContent = "";
}

// ── Claude ──
async function _adLoadClaude() {
  try {
    // Usage is a nice-to-have and its request can be slow, so it is fetched on its own:
    // the other tiles show as soon as they are ready and the usage tiles fill in after.
    const usagePending = _adFetch("/api/claude/usage").catch(() => ({ available: false, error: "Usage could not be read." }));
    const [sessions, runs, options] = await Promise.all([
      _adFetch("/api/claude/sessions"),
      _adFetch("/api/claude/runs"),
      _adFetch("/api/claude/run-options"),
    ]);
    const list = sessions.sessions || [];
    const live = list.filter((s) => s.live).length;
    const running = (runs.runs || []).filter((r) => r.status === "running").length;
    const weekAgo = Date.now() - _AD_WEEK_MS;
    const recent = list.filter((s) => s.updated && new Date(s.updated).getTime() >= weekAgo);
    const cost = recent.reduce((sum, s) => sum + (Number(s.cost_usd) || 0), 0);
    const latest = list[0];
    const render = (usage) => document.getElementById("ad-claude-tiles").replaceChildren(
      _adUsageTile("Session usage", usage, usage.session),
      _adUsageTile("Weekly usage", usage, usage.week),
      _adTile("Sessions", list.length.toLocaleString(), `${recent.length.toLocaleString()} active this week`),
      _adTile("Running now", String(live + running), `${live} live session(s) · ${running} web request(s)`),
      // cost_usd is each session's lifetime total, so this is what this week's sessions cost overall.
      _adTile("Active-session cost", "$" + cost.toFixed(2), `lifetime cost of the ${recent.length} session(s) active this week`),
      _adTile("Last active", latest ? _adAgo(latest.updated) : "—", latest ? _adDate(latest.updated) : "no sessions yet"),
    );
    render({ available: false, error: "Loading…" });
    document.getElementById("ad-claude-note").textContent = options.available ? "" : "claude not found";
    document.getElementById("ad-claude-foot").textContent = latest
      ? "Latest: " + (latest.title || latest.first_prompt || latest.id)
      : "";
    render(await usagePending);
  } catch (ex) {
    _adShowError("claude", ex.message);
  }
}

// ── Storage ──
async function _adLoadStorage() {
  try {
    const s = await _adFetch("/api/storage");
    const tiles = [
      _adTile("Total stored", _adSize(s.total.size), `${s.total.files.toLocaleString()} files in ${s.total.folders.toLocaleString()} folders`),
    ];
    if (s.disk) {
      const tile = _adTile("Disk free", _adSize(s.disk.free), `of ${_adSize(s.disk.total)} · ${_adPct(s.disk.used, s.disk.total)} in use`);
      const meter = _adEl("div", "st-meter");
      const used = _adEl("div", "st-meter-used");
      used.style.width = _adWidth(s.disk.used, s.disk.total);
      meter.append(used);
      tile.append(meter);
      tiles.push(tile);
    } else {
      tiles.push(_adTile("Disk free", "—", "disk size unavailable"));
    }
    (s.drives || []).forEach((d) => tiles.push(_adDriveTile(d)));
    const biggest = [...(s.categories || [])].sort((a, b) => b.size - a.size)[0];
    tiles.push(_adTile("Largest type", biggest ? biggest.name : "—", biggest ? `${_adSize(biggest.size)} · ${_adPct(biggest.size, s.total.size)}` : ""));
    const nf = s.total.newest_file;
    tiles.push(_adTile("Last change", nf ? _adAgo(nf.modified) : "—", nf ? nf.path : ""));
    document.getElementById("ad-storage-tiles").replaceChildren(...tiles);
    document.getElementById("ad-storage-note").textContent = s.scanned_at ? `scanned ${_adAgo(s.scanned_at)}` : "";
    document.getElementById("ad-storage-foot").textContent = (s.tree || [])
      .map((r) => `${r.label || r.name}: ${_adSize(r.size)}`)
      .join(" · ");
  } catch (ex) {
    _adShowError("storage", ex.message);
  }
}

function _adDriveTile(d) {
  if (!d.connected) return _adTile(`Drive ${d.name}`, "Not connected", d.path);
  const tile = _adTile(`Drive ${d.name}`, _adSize(d.free) + " free", `of ${_adSize(d.total)} · ${_adPct(d.used, d.total)} in use`);
  const meter = _adEl("div", "st-meter");
  const used = _adEl("div", "st-meter-used");
  used.style.width = _adWidth(d.used, d.total);
  meter.append(used);
  tile.append(meter);
  return tile;
}

// ── Pi-hole ──
async function _adLoadPihole() {
  const note = document.getElementById("ad-pihole-note");
  try {
    const p = await _adFetch("/api/pihole");
    if (!p.ok) {
      note.textContent = p.configured ? "unreachable" : "not set up";
      _adShowError("pihole", p.error || "No Pi-hole data.");
      return;
    }
    const on = p.blocking === "enabled";
    const status = _adTile("Blocking", p.blocking ? p.blocking[0].toUpperCase() + p.blocking.slice(1) : "—", `${p.domains_blocked.toLocaleString()} domains on the blocklist`);
    status.querySelector(".cl-tile-value").classList.add(on ? "ad-status-on" : "ad-status-off");
    document.getElementById("ad-pihole-tiles").replaceChildren(
      status,
      _adTile("Queries (24 h)", p.queries.toLocaleString(), `${p.unique_domains.toLocaleString()} unique domains`),
      _adTile("Blocked (24 h)", p.blocked.toLocaleString(), `${p.percent_blocked.toFixed(1)}% of queries`),
      _adTile("Active clients", p.clients_active.toLocaleString(), `of ${p.clients_total.toLocaleString()} seen`),
    );
    note.textContent = "";
    document.getElementById("ad-pihole-foot").textContent = p.gravity_updated
      ? `Blocklist updated ${_adAgo(p.gravity_updated)} (${_adDate(p.gravity_updated)})`
      : "";
  } catch (ex) {
    note.textContent = "";
    _adShowError("pihole", ex.message);
  }
}

// ── Helpers ──
function _adEl(tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text != null) el.textContent = text;
  return el;
}

function _adTile(label, value, sub) {
  const tile = _adEl("div", "cl-tile");
  tile.append(_adEl("div", "cl-tile-label", label), _adEl("div", "cl-tile-value st-tile-value", value), _adEl("div", "cl-tile-sub", sub));
  return tile;
}

// Percent used and reset time of one plan limit, with a bar that turns amber, then red, near the limit.
function _adUsageTile(label, usage, limit) {
  if (!usage.available || !limit) return _adTile(label, "—", usage.available ? "not reported" : usage.error || "unavailable");
  const tile = _adTile(label, `${Math.round(limit.percent)}% used`, limit.resets_at ? `resets ${_adReset(limit.resets_at)}` : "reset time unknown");
  const meter = _adEl("div", "cl-meter");
  const used = _adEl("div", "cl-meter-used" + (limit.percent >= 90 ? " cl-meter-hot" : limit.percent >= 75 ? " cl-meter-warn" : ""));
  used.style.width = `${Math.min(100, Math.max(0, limit.percent))}%`;
  meter.append(used);
  tile.append(meter);
  return tile;
}

// "Mon, Dec 7, 3:50 AM (in 2 h 10 min)" in the browser's time zone.
function _adReset(iso) {
  const at = new Date(iso);
  const mins = Math.max(0, Math.round((at - Date.now()) / 60000));
  const left = mins >= 1440 ? `${Math.floor(mins / 1440)} d ${Math.floor((mins % 1440) / 60)} h` : mins >= 60 ? `${Math.floor(mins / 60)} h ${mins % 60} min` : `${mins} min`;
  return `${at.toLocaleString([], { weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" })} (in ${left})`;
}

function _adSize(n) {
  if (n == null) return "—";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let i = 0;
  let v = n;
  while (v >= 1024 && i < units.length - 1) {
    v /= 1024;
    i++;
  }
  return (i === 0 ? String(v) : v >= 100 ? v.toFixed(0) : v.toFixed(1)) + " " + units[i];
}

// A valid CSS width (never "<0.1%"), for meters.
function _adWidth(part, whole) {
  return (whole ? Math.min(100, (100 * part) / whole) : 0).toFixed(2) + "%";
}

function _adPct(part, whole) {
  if (!whole) return "0%";
  const p = (100 * part) / whole;
  return (p > 0 && p < 0.1 ? "<0.1" : p < 10 ? p.toFixed(1) : Math.round(p)) + "%";
}

function _adDate(iso) {
  return iso ? new Date(iso).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "—";
}

function _adAgo(iso) {
  if (!iso) return "—";
  const mins = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins} min ago`;
  const hours = Math.round(mins / 60);
  if (hours < 24) return `${hours} h ago`;
  const days = Math.round(hours / 24);
  return days < 60 ? `${days} d ago` : _adDate(iso).split(",")[0];
}
