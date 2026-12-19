"use strict";

// ── Constants ────────────────────────────────────────────────────────────────

const REFRESH_INTERVAL_MS = 60_000;

// http(s):// links and bare www. addresses in plain message text (see linkify()).
const _LINK_PATTERN = /\b(?:https?:\/\/|www\.)[^\s<>"']+/gi;
// A punctuation mark at the end of a link that usually ends the sentence instead.
const _LINK_TRAILING_PUNCT = /[.,;:!?'")\]}]$/;

// ── Shared state ─────────────────────────────────────────────────────────────

let _activeChannel = null;
let _chatChannels = [];
let _lastNodes = [];
let _favorites = new Set();
let _sortCol = "last_seen";
let _sortAsc = false;
let _nodeFilter = "";

// ── Refresh label ────────────────────────────────────────────────────────────

document.addEventListener("DOMContentLoaded", () => {
  const label = document.getElementById("refresh-label");
  if (label) label.textContent = "Auto-refresh: " + REFRESH_INTERVAL_MS / 1000 + "s";
});

// ── Nodes ─────────────────────────────────────────────────────────────────────

async function fetchNodes() {
  try {
    const res = await fetch("/api/nodes");
    if (!res.ok) return;
    renderNodes(await res.json());
  } catch (_) {
    /* network error — ignore */
  }
}

function renderNodes(nodes) {
  _lastNodes = nodes;
  const filter = _nodeFilter.toLowerCase().trim();
  const filtered = filter ? nodes.filter((n) => _matchesNodeFilter(n, filter)) : nodes;
  const sorted = sortAndGroup(filtered);
  const tbody = document.getElementById("node-tbody");
  const meshAdmin = window.MESH_ADMIN === true;
  const cols = meshAdmin ? 7 : 6;
  const known = nodes.filter((n) => n.long_name || n.short_name).length;
  const header = document.getElementById("node-panel-header");
  if (header) {
    const label = header.querySelector(".panel-header-text") || header;
    label.textContent = filter ? `Node List \u2014 ${filtered.length} of ${nodes.length} shown` : `Node List \u2014 ${nodes.length} total, ${known} known`;
  }
  if (!sorted.length) {
    tbody.innerHTML = filter ? `<tr><td colspan="${cols}" class="empty">No nodes match the filter.</td></tr>` : `<tr><td colspan="${cols}" class="empty">No nodes in database yet.</td></tr>`;
    return;
  }
  tbody.innerHTML = sorted
    .map((n) => {
      const isFav = _favorites.has(n.node_id);
      const star = isFav ? "\u2605" : "\u2606";
      const name = n.long_name ? (n.short_name ? `${esc(n.long_name)} (${esc(n.short_name)})` : esc(n.long_name)) : n.short_name ? esc(n.short_name) : "\u2014";
      const hasPos = n.latitude != null && n.longitude != null;
      const mapHref = hasPos ? `/map?node=${encodeURIComponent(n.node_id)}` : null;
      const posLink = hasPos
        ? `<a href="${mapHref}" title="${n.latitude.toFixed(5)}, ${n.longitude.toFixed(5)}" style="font-size:16px;text-decoration:none;">&#128205;</a>`
        : "\u2014";
      const posCell = posLink;
      const nameCellContent = hasPos
        ? `${name}&nbsp;<a class="pos-pin-mobile" href="${mapHref}" title="${n.latitude.toFixed(5)}, ${n.longitude.toFixed(5)}" style="font-size:15px;text-decoration:none;">&#128205;</a>`
        : name;
      return `
        <tr title="${esc(n.node_id)}">
            <td class="fav-cell"><button class="fav-btn${isFav ? " fav-active" : ""}" onclick="toggleFavorite(this.closest('tr').title, event)">${star}</button></td>
            <td>${nameCellContent}</td>
            <td>${esc(n.role || "\u2014")}</td>
            <td class="device-cell">${esc(n.hardware_model || "\u2014")}</td>
            <td class="last-seen-cell">${esc(fmtDate(n.last_seen))}${n.hops_away != null ? ` (${n.hops_away} ${n.hops_away === 1 ? "hop" : "hops"})` : ""}</td>
            <td class="position-cell" style="text-align:center">${posCell}</td>
            ${meshAdmin ? `<td class="purge-cell"><button type="button" class="purge-btn" onclick="purgeNode(this.closest('tr').title)">Purge</button></td>` : ""}
        </tr>`;
    })
    .join("");
}

// ── Node filter ───────────────────────────────────────────────────────────────

function _matchesNodeFilter(n, filter) {
  // String(): a field can be a number (e.g. a hardware model the radio library has no name for).
  return [n.long_name, n.short_name, n.hardware_model].some((v) => String(v ?? "").toLowerCase().includes(filter));
}

function applyNodeFilter(value) {
  _nodeFilter = value;
  renderNodes(_lastNodes);
  updateSortIndicators();
}

// ── Export ────────────────────────────────────────────────────────────────────

function exportNodesCsv() {
  const filter = _nodeFilter.toLowerCase().trim();
  const rows = filter ? _lastNodes.filter((n) => _matchesNodeFilter(n, filter)) : _lastNodes;
  const headers = ["Node ID", "Long Name", "Short Name", "Role", "Device", "Last Seen", "Latitude", "Longitude"];
  const csvRows = [
    headers.join(","),
    ...rows.map((n) =>
      [n.node_id, n.long_name || "", n.short_name || "", n.role || "", n.hardware_model || "", n.last_seen ? new Date(n.last_seen).toLocaleString() : "", n.latitude != null ? n.latitude : "", n.longitude != null ? n.longitude : ""]
        .map((v) => `"${String(v).replace(/"/g, '""')}"`)
        .join(",")
    )
  ];
  const blob = new Blob([csvRows.join("\r\n")], { type: "text/csv" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "nodes.csv";
  a.click();
  URL.revokeObjectURL(url);
}

function sortAndGroup(nodes) {
  const favs = nodes.filter((n) => _favorites.has(n.node_id));
  const rest = nodes.filter((n) => !_favorites.has(n.node_id));
  const cmp = makeComparator();
  return [...favs.sort(cmp), ...rest.sort(cmp)];
}

function makeComparator() {
  return (a, b) => {
    let va, vb;
    if (_sortCol === "long_name") {
      va = (a.long_name || a.short_name || "").toLowerCase();
      vb = (b.long_name || b.short_name || "").toLowerCase();
    } else {
      va = a.last_seen || "";
      vb = b.last_seen || "";
    }
    const cmp = va < vb ? -1 : va > vb ? 1 : 0;
    return _sortAsc ? cmp : -cmp;
  };
}

function handleSort(col) {
  if (_sortCol === col) {
    _sortAsc = !_sortAsc;
  } else {
    _sortCol = col;
    _sortAsc = true;
  }
  renderNodes(_lastNodes);
  updateSortIndicators();
}

function updateSortIndicators() {
  document.querySelectorAll("#node-table th[data-col]").forEach((th) => {
    th.classList.remove("sort-asc", "sort-desc");
    if (th.dataset.col === _sortCol) {
      th.classList.add(_sortAsc ? "sort-asc" : "sort-desc");
    }
  });
}

// ── Collapsible node panel (dashboard only) ───────────────────────────────────

function toggleNodePanel() {
  const header = document.getElementById("node-panel-header");
  const body = document.getElementById("node-panel-body");
  if (!header || !body) return;
  const collapsed = body.classList.toggle("collapsed");
  header.classList.toggle("collapsed", collapsed);
}

// ── Favourites ────────────────────────────────────────────────────────────────

async function fetchFavorites() {
  try {
    const res = await fetch("/api/favorites");
    if (res.ok) {
      _favorites = new Set(await res.json());
    }
  } catch (_) {
    /* ignore */
  }
}

async function toggleFavorite(nodeId, event) {
  event.stopPropagation();
  try {
    const res = await fetch("/api/favorites", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ node_id: nodeId })
    });
    if (res.ok) {
      _favorites = new Set(await res.json());
      renderNodes(_lastNodes);
      updateSortIndicators();
    }
  } catch (_) {
    /* ignore */
  }
}

// ── Channel tabs ──────────────────────────────────────────────────────────────

async function fetchChannels() {
  try {
    const res = await fetch("/api/chat-channels");
    if (!res.ok) return;
    _chatChannels = await res.json();
    renderChannelTabs(_chatChannels);
    // Keep the tab the visitor picked across refreshes; start on the public channel.
    const keep = _chatChannels.find((c) => c.key === _activeChannel) || _chatChannels[0];
    if (keep) selectChannel(keep.key);
  } catch (_) {
    /* ignore */
  }
}

function renderChannelTabs(channels) {
  const bar = document.getElementById("channel-tabs");
  if (!channels.length) {
    bar.innerHTML = '<span class="tab-empty">No channel history found.</span>';
    return;
  }
  bar.innerHTML = channels.map((ch) => `<button class="tab-btn" data-ch="${esc(ch.key)}" onclick="selectChannel(this.dataset.ch)">${ch.locked ? "&#128274; " : ""}${esc(ch.label)}</button>`).join("");
}

function selectChannel(channel) {
  _activeChannel = channel;
  document.querySelectorAll("#channel-tabs .tab-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.ch === channel);
  });
  const chanObj = _chatChannels.find((c) => c.key === channel);
  const canSend = chanObj ? chanObj.can_send : false;
  const sendSection = document.getElementById("send-section");
  if (sendSection) {
    sendSection.style.display = canSend ? "" : "none";
    if (canSend) {
      const nameEl = document.getElementById("send-channel-name");
      if (nameEl) nameEl.textContent = chanObj.label;
    }
  }
  fetchHistory(channel);
}

// ── History ───────────────────────────────────────────────────────────────────

async function fetchHistory(channel) {
  const box = document.getElementById("chat-messages");
  try {
    const res = await fetch("/api/history/" + encodeURIComponent(channel));
    // A slow reply for a tab the visitor has since left must not replace what they see now.
    if (channel !== _activeChannel) return;
    if (res.status === 403) {
      renderUnlockForm(channel);
      return;
    }
    if (!res.ok) {
      box.innerHTML = '<p class="empty">Failed to load history.</p>';
      return;
    }
    const messages = await res.json();
    if (channel === _activeChannel) renderMessages(messages);
  } catch (_) {
    if (channel !== _activeChannel) return;
    box.innerHTML = '<p class="empty">Network error.</p>';
  }
}

function renderMessages(messages) {
  const box = document.getElementById("chat-messages");
  if (!messages.length) {
    box.innerHTML = '<p class="empty">No messages recorded for this channel.</p>';
    return;
  }

  // messages arrive oldest-first from the API — iterate as-is so newest renders at the bottom
  // Each entry is a dict: { timestamp, sender, text, reply_to }
  // timestamp format: "YYYY-MM-DD HH:MM:SS UTC"

  let html = "";
  let lastDate = "";

  for (const entry of messages) {
    const { timestamp, sender, text, reply_to } = entry;
    // Parse "YYYY-MM-DD HH:MM:SS UTC" → ISO 8601 for Date constructor
    const localDate = new Date(timestamp.replace(" UTC", "Z").replace(" ", "T"));
    const localDateStr = localDate.toLocaleDateString(undefined, { year: "numeric", month: "long", day: "numeric" });
    const localTimeStr = localDate.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit", second: "2-digit" });

    if (localDateStr !== lastDate) {
      html += `<div class="msg-date-sep">${esc(localDateStr)}</div>`;
      lastDate = localDateStr;
    }

    const isBot = sender === "[BOT]";
    const senderSpan = isBot ? `<span class="msg-sender msg-sender-bot">BOT</span>` : `<span class="msg-sender">${esc(sender)}</span>`;
    const textHtml = linkify(text).replace(/\n/g, "<br>");

    let replyHtml = "";
    if (reply_to) {
      const replyTextShort = reply_to.text.length > 60 ? reply_to.text.slice(0, 60) + "\u2026" : reply_to.text;
      replyHtml = `<div class="msg-reply-preview">\u21A9 <span class="msg-reply-sender">${esc(reply_to.sender)}</span>: <span class="msg-reply-text">${esc(replyTextShort)}</span></div>`;
    }

    html += `<div class="message${reply_to ? " message-reply" : ""}">${replyHtml}<div class="msg-body"><span class="msg-time">${esc(localTimeStr)}</span> ${senderSpan}: ${textHtml}</div></div>`;
  }

  box.innerHTML = html;
  box.scrollTop = box.scrollHeight;
}

// ── Locked channels ──────────────────────────────────────────────────────────

function renderUnlockForm(channel) {
  const box = document.getElementById("chat-messages");
  // A refresh must not wipe a password that is being typed.
  const open = box.querySelector(".chat-unlock");
  if (open && open.dataset.ch === channel) return;

  box.innerHTML = `<form class="chat-unlock" data-ch="${esc(channel)}">
      <p>&#128274; Enter the password to read this channel.</p>
      <div class="chat-unlock-row">
        <input type="password" aria-label="Channel password" autocomplete="current-password" required />
        <button type="submit" class="tab-btn">Unlock</button>
      </div>
      <p class="chat-unlock-error status-err" role="alert"></p>
    </form>`;
  box.querySelector(".chat-unlock").addEventListener("submit", unlockChannel);
  box.querySelector("input").focus();
}

async function unlockChannel(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const error = form.querySelector(".chat-unlock-error");
  try {
    const res = await fetch("/api/chat-unlock", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ password: form.querySelector("input").value })
    });
    if (res.ok) {
      form.remove();
      await fetchChannels();
    } else {
      error.textContent = (await res.json()).error;
    }
  } catch (_) {
    error.textContent = "Network error.";
  }
}

// ── Refresh ───────────────────────────────────────────────────────────────────

function refreshAll() {
  if (document.getElementById("node-tbody")) fetchNodes();
  if (_activeChannel) fetchHistory(_activeChannel);
  if (typeof meshDashboardRefresh === "function") meshDashboardRefresh();
}

// ── Helpers ───────────────────────────────────────────────────────────────────

function fmtDate(iso) {
  if (!iso) return "\u2014";
  try {
    return new Date(iso).toLocaleString();
  } catch (_) {
    return iso;
  }
}

function esc(s) {
  if (s == null) return "";
  return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#x27;");
}

// Escapes plain text for HTML and turns any URLs in it into links that open in
// a new tab. Everything that isn't a link is escaped exactly like esc().
function linkify(s) {
  if (s == null) return "";
  const text = String(s);
  let html = "";
  let last = 0;
  for (const match of text.matchAll(_LINK_PATTERN)) {
    let url = match[0];
    // Drop trailing punctuation one character at a time, but keep every ")" that
    // closes a "(" inside the URL, at any depth (Wikipedia: Foo_(bar_(baz))).
    while (_LINK_TRAILING_PUNCT.test(url)) {
      if (url.endsWith(")") && _countChar(url, "(") >= _countChar(url, ")")) break;
      url = url.slice(0, -1);
    }
    // Skip a bare scheme or "www." with nothing usable after it.
    if (!/^(?:https?:\/\/|www\.)[^.]/i.test(url)) continue;
    const href = /^www\./i.test(url) ? "https://" + url : url;
    html += esc(text.slice(last, match.index));
    html += `<a class="msg-link" href="${esc(href)}" target="_blank" rel="noopener noreferrer">${esc(url)}</a>`;
    last = match.index + url.length;
  }
  html += esc(text.slice(last));
  return html;
}

// How many times the single character *ch* appears in *s*.
function _countChar(s, ch) {
  return s.split(ch).length - 1;
}
