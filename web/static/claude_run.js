// ── Claude page — Ask Claude: run a Claude Code request and stream its reply ──
// Admin only. The server runs `claude -p` on this computer; this file sends the
// request, then polls for new events until the run ends. Uses claude.js helpers
// (_clEl, _clMeta, _clNum, _clShortPath, _clLoadList, _clOpen).

"use strict";

const _CL_RUN_POLL_MS = 1000;
const _CL_RUN_STATUS_TEXT = {
  running: "● working",
  done: "✓ done",
  failed: "✕ failed",
  stopped: "■ stopped",
  timed_out: "■ timed out",
};

let _clRunModes = [];
let _clRunId = null; // run shown in the output area
let _clRunSession = null; // session of that run
let _clRunNext = 0; // events of that run already shown
let _clRunPoll = null;
let _clRunTools = {}; // tool_use id → its row, so results attach under their call
let _clResume = null; // { id, title, cwd } when the next request continues a session

// Shows or hides the Ask Claude panel body (it starts hidden).
function _clAskSetOpen(open) {
  document.getElementById("cl-ask-body").classList.toggle("collapsed", !open);
  const header = document.getElementById("cl-ask-header");
  header.classList.toggle("collapsed", !open);
  header.setAttribute("aria-expanded", String(open));
}

document.addEventListener("DOMContentLoaded", () => {
  const askHeader = document.getElementById("cl-ask-header");
  askHeader.addEventListener("click", () => _clAskSetOpen(askHeader.classList.contains("collapsed")));
  askHeader.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      _clAskSetOpen(askHeader.classList.contains("collapsed"));
    }
  });
  document.getElementById("cl-ask-form").addEventListener("submit", (e) => {
    e.preventDefault();
    _clRunSend();
  });
  document.getElementById("cl-prompt").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
      e.preventDefault();
      _clRunSend();
    }
  });
  document.getElementById("cl-stop").addEventListener("click", _clRunStop);
  document.getElementById("cl-ask-new").addEventListener("click", () => _clRunSetResume(null));
  document.getElementById("cl-mode").addEventListener("change", _clRunShowModeInfo);
  document.getElementById("cl-run-show-tools").addEventListener("change", (e) => {
    document.getElementById("cl-run-messages").classList.toggle("cl-hide-tools", !e.target.checked);
  });
  _clRunLoadOptions();
});

// Called by claude.js's "Continue this session" button.
function clAskContinue(id, title, cwd) {
  _clRunSetResume({ id, title, cwd });
  _clAskSetOpen(true);
  _clSetExpanded(false); // the expanded conversation would cover the Ask Claude form
  document.body.classList.remove("cl-reading");
  document.getElementById("cl-ask").scrollIntoView({ behavior: "smooth", block: "start" });
  document.getElementById("cl-prompt").focus();
}

// Called by claude.js after a session is deleted: drop whatever still shows it.
function clAskForget(sessionId) {
  if (_clResume && _clResume.id === sessionId) _clRunSetResume(null);
  if (_clRunSession === sessionId) {
    clearTimeout(_clRunPoll);
    _clRunId = null;
    _clRunSession = null;
    document.getElementById("cl-run-messages").replaceChildren();
    document.getElementById("cl-run-output").hidden = true;
  }
  _clRunLoadRuns(false);
}

// Like _clFetch, but for any method; sends JSON and sends a lapsed admin to sign in.
async function _clRunApi(url, method, body) {
  const opts = { method: method || "GET", headers: {} };
  if (body !== undefined) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(url, opts);
  const result = await res.json().catch(() => ({ error: "Unexpected reply from the server." }));
  if (res.status === 403 && result.auth_required) {
    window.location.href = "/admin/login?next=" + encodeURIComponent("/claude");
    throw new Error(result.error);
  }
  if (!res.ok) throw new Error(result.error || "Request failed.");
  return result;
}

async function _clRunLoadOptions() {
  try {
    const opts = await _clRunApi("/api/claude/run-options");
    _clRunModes = opts.modes;
    const select = document.getElementById("cl-mode");
    select.replaceChildren(
      ...opts.modes.map((m) => {
        const o = _clEl("option", null, m.label);
        o.value = m.value;
        return o;
      })
    );
    _clRunShowModeInfo();
    if (!opts.available) {
      _clRunError("Claude Code was not found on this computer. Install it, or set ClaudePath in meshbot.config.");
      document.getElementById("cl-send").disabled = true;
    }
    await _clRunLoadRuns(true);
  } catch (ex) {
    _clRunError(ex.message);
  }
}

function _clRunShowModeInfo() {
  const value = document.getElementById("cl-mode").value;
  const mode = _clRunModes.find((m) => m.value === value);
  const info = document.getElementById("cl-mode-info");
  info.textContent = mode ? mode.description : "";
  info.classList.toggle("cl-mode-danger", value === "bypassPermissions");
}

function _clRunSetResume(target) {
  _clResume = target;
  const box = document.getElementById("cl-ask-target");
  box.hidden = !target;
  if (target) document.getElementById("cl-ask-target-text").textContent = `Continuing: ${target.title} (${_clShortPath(target.cwd)})`;
}

function _clRunError(message) {
  const el = document.getElementById("cl-ask-error");
  el.textContent = message || "";
  el.hidden = !message;
}

async function _clRunSend() {
  const prompt = document.getElementById("cl-prompt").value.trim();
  if (!prompt) {
    _clRunError("Type a request for Claude.");
    return;
  }
  _clRunError("");
  const send = document.getElementById("cl-send");
  send.disabled = true;
  try {
    const run = await _clRunApi("/api/claude/runs", "POST", {
      prompt,
      mode: document.getElementById("cl-mode").value,
      resume_id: _clResume ? _clResume.id : null,
    });
    document.getElementById("cl-prompt").value = "";
    _clRunShow(run);
    _clRunLoadRuns(false);
  } catch (ex) {
    _clRunError(ex.message);
  } finally {
    send.disabled = false;
  }
}

async function _clRunStop() {
  if (!_clRunId) return;
  try {
    await _clRunApi(`/api/claude/runs/${encodeURIComponent(_clRunId)}/stop`, "POST", {});
  } catch (ex) {
    _clRunError(ex.message);
  }
}

// Lists the runs the server keeps; on page load, reopens the newest one still running.
async function _clRunLoadRuns(attach) {
  const box = document.getElementById("cl-runs");
  try {
    const runs = (await _clRunApi("/api/claude/runs")).runs;
    box.hidden = !runs.length;
    box.replaceChildren(
      _clEl("span", "cl-runs-label", "Requests:"),
      ...runs.map((r) => {
        const btn = _clEl("button", "cl-run-chip cl-run-" + r.status + (r.id === _clRunId ? " selected" : ""));
        btn.type = "button";
        btn.title = r.prompt;
        btn.append(_clEl("span", "cl-run-chip-status", _CL_RUN_STATUS_TEXT[r.status] || r.status), _clEl("span", "cl-run-chip-text", r.prompt));
        btn.addEventListener("click", () => _clRunOpen(r.id));
        return btn;
      })
    );
    const running = runs.find((r) => r.status === "running");
    if (attach && running) _clRunOpen(running.id);
  } catch (ex) {
    box.hidden = true;
  }
}

// Shows a run from the start, then keeps polling while it runs.
async function _clRunOpen(id) {
  try {
    _clRunShow(await _clRunApi(`/api/claude/runs/${encodeURIComponent(id)}?after=0`));
    _clRunLoadRuns(false);
  } catch (ex) {
    _clRunError(ex.message);
  }
}

function _clRunShow(snapshot) {
  clearTimeout(_clRunPoll);
  _clRunId = snapshot.id;
  _clRunNext = 0;
  _clRunTools = {};
  document.getElementById("cl-run-output").hidden = false;
  const box = document.getElementById("cl-run-messages");
  const you = _clEl("div", "cl-msg cl-msg-user");
  you.append(_clEl("div", "cl-msg-who", "You · " + _clRunClock(snapshot.started)), _clEl("div", "cl-msg-text", snapshot.prompt));
  box.replaceChildren(you);
  _clRunApply(snapshot);
}

// Adds a snapshot's new events and status; polls again while the run is going.
function _clRunApply(snapshot) {
  if (snapshot.id !== _clRunId) return;
  const box = document.getElementById("cl-run-messages");
  const wasAtBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 60;
  snapshot.events.forEach((e) => _clRunRender(box, e));
  _clRunNext = snapshot.next;
  _clRunSession = snapshot.session_id;
  if (wasAtBottom) box.scrollTop = box.scrollHeight;
  _clRunHead(snapshot);

  const running = snapshot.status === "running";
  document.getElementById("cl-stop").hidden = !running;
  document.getElementById("cl-ask-state").textContent = running ? "Claude is working…" : "";
  if (running) {
    _clRunPoll = setTimeout(_clRunTick, _CL_RUN_POLL_MS);
  } else {
    _clRunFinished(snapshot);
  }
}

async function _clRunTick() {
  const id = _clRunId;
  try {
    _clRunApply(await _clRunApi(`/api/claude/runs/${encodeURIComponent(id)}?after=${_clRunNext}`));
  } catch (ex) {
    if (id === _clRunId) {
      _clRunError(ex.message);
      document.getElementById("cl-stop").hidden = true;
    }
  }
}

// When a run ends: refresh the lists, and send the next request into its session.
function _clRunFinished(snapshot) {
  if (_clRunFinished.last === snapshot.id) return; // once per run
  _clRunFinished.last = snapshot.id;
  _clRunLoadRuns(false);
  if (typeof _clLoadList === "function") _clLoadList();
  // Any ended run with a session can be continued, including one stopped or timed out.
  if (snapshot.session_id) {
    _clRunSetResume({ id: snapshot.session_id, title: "this conversation", cwd: snapshot.cwd });
  }
}

function _clRunHead(s) {
  const mode = _clRunModes.find((m) => m.value === s.mode);
  const head = document.getElementById("cl-run-head");
  head.replaceChildren(
    _clEl("span", "cl-live cl-run-status-" + s.status, _CL_RUN_STATUS_TEXT[s.status] || s.status),
    _clEl("span", "cl-run-head-text", `${_clShortPath(s.cwd)} · ${mode ? mode.label : s.mode}` + (s.resume_id ? " · continued session" : ""))
  );
  if (s.session_id) {
    const open = _clEl("button", "cl-chip-btn", "Open session");
    open.type = "button";
    open.title = s.session_id;
    open.addEventListener("click", () => _clOpen(s.session_id));
    head.append(open);
  }
}

function _clRunRender(box, e) {
  if (e.kind === "init") {
    box.append(_clEl("p", "cl-muted cl-run-init", `Started · ${(e.model || "").replace(/^claude-/, "")} · session ${e.session_id.slice(0, 8)}`));
  } else if (e.kind === "text") {
    const row = _clEl("div", "cl-msg cl-msg-assistant");
    row.append(_clEl("div", "cl-msg-who", "Claude"), _clEl("div", "cl-msg-text", e.text));
    box.append(row);
  } else if (e.kind === "tool") {
    const row = _clEl("div", "cl-msg cl-msg-tool cl-run-tool");
    const line = _clEl("div", "cl-run-tool-line");
    line.append(_clEl("span", "cl-tool-name", e.name), _clEl("span", "cl-tool-text", e.summary));
    const input = _clEl("details", "cl-run-detail");
    input.append(_clEl("summary", null, "Input"), _clEl("pre", null, e.input));
    row.append(line, input);
    _clRunTools[e.id] = row;
    box.append(row);
  } else if (e.kind === "tool_result") {
    const detail = _clEl("details", "cl-run-detail" + (e.is_error ? " cl-run-detail-error" : ""));
    detail.append(_clEl("summary", null, e.is_error ? "Error / denied" : "Result"), _clEl("pre", null, e.text || "(no output)"));
    const owner = _clRunTools[e.tool_use_id];
    if (owner) {
      owner.append(detail);
    } else {
      const row = _clEl("div", "cl-msg cl-msg-tool");
      row.append(detail);
      box.append(row);
    }
  } else if (e.kind === "result") {
    box.append(_clRunResult(e));
  } else if (e.kind === "error") {
    box.append(_clEl("pre", "cl-error cl-run-error", e.text));
  } else {
    box.append(_clEl("p", "cl-muted", e.text || ""));
  }
}

// Final summary box: outcome, cost, time, turns, tokens and any denied tools.
function _clRunResult(e) {
  const card = _clEl("div", "cl-run-result" + (e.is_error ? " cl-run-result-error" : ""));
  card.append(_clEl("div", "cl-run-result-title", e.is_error ? `Finished with an error (${e.subtype})` : "Finished"));
  const u = e.usage || {};
  const tokensIn = (u.input_tokens || 0) + (u.cache_creation_input_tokens || 0);
  const parts = [];
  if (e.cost_usd != null) parts.push(`$${e.cost_usd.toFixed(4)}`);
  if (e.duration_ms != null) parts.push(`${(e.duration_ms / 1000).toFixed(1)} s`);
  if (e.num_turns != null) parts.push(`${e.num_turns} turn${e.num_turns === 1 ? "" : "s"}`);
  parts.push(`${_clNum(tokensIn)} in · ${_clNum(u.cache_read_input_tokens || 0)} cache reads · ${_clNum(u.output_tokens || 0)} out`);
  card.append(_clEl("div", "cl-run-result-stats", parts.join(" · ")));
  if (e.is_error && e.text) card.append(_clEl("div", "cl-msg-text", e.text));
  if (e.denials && e.denials.length) {
    card.append(_clEl("div", "cl-run-denied-title", "Denied by the permission mode:"));
    const list = _clEl("ul", "cl-run-denied");
    e.denials.forEach((d) => {
      const li = _clEl("li");
      li.append(_clEl("span", "cl-tool-name", d.tool), _clEl("span", "cl-tool-text", d.summary));
      list.append(li);
    });
    card.append(list);
  }
  return card;
}

function _clRunClock(epochSeconds) {
  return new Date(epochSeconds * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
}
