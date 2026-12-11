// ── Files page — browse, upload, rename, delete and download the personal files on the external drive ──
// Admin only: the server returns 403 to anyone not signed in as admin.
// Every name shown here comes from the file system, so it is set as text, never HTML.

"use strict";

const _FL_SEARCH_DELAY_MS = 300;
const _FL_SEARCH_MIN_CHARS = 2;
const _FL_TEXT_PREVIEW_MAX_BYTES = 1_000_000;
// Must match _FILES_UPLOAD_CHUNK_BYTES and _FILES_WRITE_HEADER on the server.
const _FL_CHUNK_BYTES = 16 * 1024 * 1024;
const _FL_WRITE_HEADER = "X-MeshBot-Files";
const _FL_UPLOAD_RETRIES = 5;
const _FL_RETRY_DELAY_MS = 2000;
// Must match _FILES_INLINE_TYPES on the server: only these may open in the browser.
const _FL_PREVIEW_KINDS = {
  jpg: "image", jpeg: "image", png: "image", gif: "image", webp: "image", bmp: "image",
  mp4: "video", m4v: "video", webm: "video", mov: "video",
  mp3: "audio", m4a: "audio", ogg: "audio", wav: "audio",
  pdf: "pdf",
  txt: "text", md: "text", csv: "text", log: "text", json: "text",
};
const _FL_ICONS = {
  image: "🖼️", video: "🎞️", audio: "🎵", pdf: "📕", text: "📄",
  zip: "🗜️", "7z": "🗜️", rar: "🗜️", gz: "🗜️",
  doc: "📝", docx: "📝", odt: "📝", rtf: "📝",
  xls: "📊", xlsx: "📊", ods: "📊",
  ppt: "📽️", pptx: "📽️", odp: "📽️",
  stl: "🧊", "3mf": "🧊", obj: "🧊", gcode: "🧊",
  exe: "⚙️", msi: "⚙️",
  avi: "🎞️", mpg: "🎞️", mpeg: "🎞️", mkv: "🎞️",
};

let _flPath = "";
let _flEntries = [];
let _flSort = { key: "name", dir: 1 };
let _flSearchTimer = null;
let _flSearchSeq = 0;
let _flNavSeq = 0; // the newest folder request; older replies are ignored
let _flResults = null; // search results while a search is showing, else null
const _flUploadQueue = []; // {file, folder, item} waiting to upload, one at a time
let _flUploading = false;

document.addEventListener("DOMContentLoaded", () => {
  const label = document.getElementById("refresh-label");
  if (label) label.textContent = "";
  document.getElementById("fl-search").addEventListener("input", _flOnSearchInput);
  document.querySelectorAll(".fl-sort").forEach((btn) => btn.addEventListener("click", () => _flSetSort(btn.dataset.sort)));
  document.getElementById("fl-preview-close").addEventListener("click", _flClosePreview);
  const preview = document.getElementById("fl-preview");
  preview.addEventListener("close", _flClearPreview);
  preview.addEventListener("click", (e) => {
    if (e.target === preview) _flClosePreview(); // click on the backdrop
  });
  window.addEventListener("popstate", () => _flOpenFolder(_flPathFromUrl(), false));
  document.getElementById("fl-new-folder").addEventListener("click", _flNewFolder);
  const input = document.getElementById("fl-upload-input");
  document.getElementById("fl-upload").addEventListener("click", () => input.click());
  input.addEventListener("change", () => {
    _flQueueUploads([...input.files]);
    input.value = "";
  });
  document.getElementById("fl-uploads-clear").addEventListener("click", _flClearFinishedUploads);
  _flSetUpDrop();
  window.addEventListener("beforeunload", (e) => {
    if (_flUploading) e.preventDefault(); // ask before leaving mid-upload
  });
  _flOpenFolder(_flPathFromUrl(), false);
});

// Header "Refresh" button.
function refreshAll() {
  if (_flResults) _flRunSearch();
  else _flOpenFolder(_flPath, false);
}

function _flPathFromUrl() {
  return new URLSearchParams(window.location.search).get("path") || "";
}

function _flDownloadUrl(path, inline) {
  return "/api/files/download?path=" + encodeURIComponent(path) + (inline ? "&inline=1" : "");
}

async function _flFetch(url) {
  const res = await fetch(url);
  const result = await res.json();
  if (res.status === 403 && result.auth_required) {
    window.location.href = "/admin/login?next=" + encodeURIComponent("/files");
    throw new Error(result.error);
  }
  if (!res.ok) throw new Error(result.error || "Request failed.");
  return result;
}

// ── Folder view ──

async function _flOpenFolder(path, push) {
  const seq = ++_flNavSeq;
  try {
    const listing = await _flFetch("/api/files?path=" + encodeURIComponent(path));
    if (seq !== _flNavSeq) return; // the user has opened another folder since
    _flPath = listing.path;
    _flEntries = listing.entries;
    _flResults = null;
    document.getElementById("fl-search").value = "";
    if (push) history.pushState(null, "", _flPath ? "/files?path=" + encodeURIComponent(_flPath) : "/files");
    _flShowMessage("");
    _flRenderCrumbs();
    _flRender();
  } catch (err) {
    if (seq !== _flNavSeq) return;
    _flPath = path;
    _flEntries = [];
    _flRenderCrumbs();
    _flRender();
    _flShowMessage(err.message, true);
  }
}

function _flRenderCrumbs() {
  const nav = document.getElementById("fl-crumbs");
  nav.replaceChildren();
  const parts = _flPath ? _flPath.split("/") : [];
  const names = ["📁 Files", ...parts];
  names.forEach((name, i) => {
    if (i > 0) {
      const sep = document.createElement("span");
      sep.className = "fl-crumb-sep";
      sep.textContent = "›";
      nav.append(sep);
    }
    const target = parts.slice(0, i).join("/");
    if (i === names.length - 1 && !_flResults) {
      const here = document.createElement("span");
      here.className = "fl-crumb-here";
      here.textContent = name;
      nav.append(here);
    } else {
      const link = document.createElement("a");
      link.href = target ? "/files?path=" + encodeURIComponent(target) : "/files";
      link.textContent = name;
      link.addEventListener("click", (e) => {
        e.preventDefault();
        _flOpenFolder(target, true);
      });
      nav.append(link);
    }
  });
}

// ── Search (whole drive, by name) ──

function _flOnSearchInput() {
  clearTimeout(_flSearchTimer);
  _flSearchTimer = setTimeout(_flRunSearch, _FL_SEARCH_DELAY_MS);
}

async function _flRunSearch() {
  const query = document.getElementById("fl-search").value.trim();
  const seq = ++_flSearchSeq;
  if (query.length < _FL_SEARCH_MIN_CHARS) {
    if (_flResults) {
      _flResults = null;
      _flShowMessage("");
      _flRenderCrumbs();
      _flRender();
    }
    return;
  }
  _flShowMessage("Searching…");
  try {
    const found = await _flFetch("/api/files/search?q=" + encodeURIComponent(query));
    if (seq !== _flSearchSeq) return; // a newer search has started
    _flResults = found.results;
    const shown = found.truncated ? `first ${found.results.length} of ${found.total}` : String(found.total);
    _flShowMessage(`${shown} match${found.total === 1 ? "" : "es"} for “${query}” across all files.`);
    _flRenderCrumbs();
    _flRender();
  } catch (err) {
    if (seq === _flSearchSeq) _flShowMessage(err.message, true);
  }
}

// ── Table ──

function _flSetSort(key) {
  _flSort = _flSort.key === key ? { key, dir: -_flSort.dir } : { key, dir: key === "name" ? 1 : -1 };
  _flRender();
}

function _flSorted(entries) {
  const { key, dir } = _flSort;
  return [...entries].sort((a, b) => {
    if (a.dir !== b.dir) return a.dir ? -1 : 1; // folders first
    const diff = key === "name" ? a.name.localeCompare(b.name, undefined, { sensitivity: "base", numeric: true }) : a[key] - b[key];
    return diff * dir;
  });
}

function _flRender() {
  const entries = _flSorted(_flResults || _flEntries);
  const body = document.getElementById("fl-rows");
  body.replaceChildren();
  document.querySelectorAll(".fl-sort").forEach((btn) => {
    if (btn.dataset.sort === _flSort.key) btn.setAttribute("aria-sort", _flSort.dir > 0 ? "ascending" : "descending");
    else btn.removeAttribute("aria-sort");
  });
  const folders = entries.filter((e) => e.dir).length;
  const files = entries.length - folders;
  document.getElementById("fl-count").textContent = `${folders} folder${folders === 1 ? "" : "s"} · ${files} file${files === 1 ? "" : "s"}`;
  if (!entries.length) {
    const row = body.insertRow();
    const cell = row.insertCell();
    cell.colSpan = 4;
    cell.className = "cl-muted";
    cell.textContent = _flResults ? "Nothing matches." : "This folder is empty.";
    return;
  }
  for (const entry of entries) body.append(_flRow(entry));
}

function _flRow(entry) {
  const row = document.createElement("tr");
  const nameCell = row.insertCell();
  const button = document.createElement("button");
  button.type = "button";
  button.className = "fl-name";
  const icon = document.createElement("span");
  icon.className = "fl-icon";
  icon.setAttribute("aria-hidden", "true");
  icon.textContent = entry.dir ? "📁" : _flIcon(entry.name);
  const text = document.createElement("span");
  text.className = "fl-name-text";
  text.textContent = entry.name;
  button.append(icon, text);
  button.addEventListener("click", () => (entry.dir ? _flOpenFolder(entry.path, true) : _flOpenFile(entry)));
  nameCell.append(button);
  if (_flResults) {
    const where = document.createElement("span");
    where.className = "fl-where";
    const parent = entry.path.split("/").slice(0, -1).join("/");
    where.textContent = "in " + (parent ? "Files/" + parent : "Files");
    nameCell.append(where);
  }

  const size = row.insertCell();
  size.className = "fl-col-size";
  size.textContent = entry.dir ? "—" : _flSize(entry.size);

  const date = row.insertCell();
  date.className = "fl-col-date";
  date.textContent = _flDate(entry.modified);

  const act = row.insertCell();
  act.className = "fl-col-act";
  const actions = document.createElement("div");
  actions.className = "fl-row-actions";
  if (!entry.dir) {
    const dl = document.createElement("a");
    dl.className = "fl-dl";
    dl.href = _flDownloadUrl(entry.path, false);
    dl.title = "Download";
    dl.setAttribute("aria-label", "Download " + entry.name);
    dl.textContent = "⬇️";
    actions.append(dl);
  }
  actions.append(
    _flRowButton("✏️", "Rename " + entry.name, () => _flRename(entry)),
    _flRowButton("🗑️", "Delete " + entry.name, () => _flDelete(entry)),
  );
  act.append(actions);
  return row;
}

function _flRowButton(icon, label, onClick) {
  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = "fl-dl fl-icon-button";
  btn.title = label;
  btn.setAttribute("aria-label", label);
  btn.textContent = icon;
  btn.addEventListener("click", onClick);
  return btn;
}

// ── Changes: new folder, rename, delete ──

async function _flChange(url, body) {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json", [_FL_WRITE_HEADER]: "1" },
    body: JSON.stringify(body),
  });
  const result = await res.json();
  if (res.status === 403 && result.auth_required) {
    window.location.href = "/admin/login?next=" + encodeURIComponent("/files");
    throw new Error(result.error);
  }
  if (!res.ok) throw new Error(result.error || "Request failed.");
  return result;
}

// Shows the current folder (or search) again after a change.
function _flReload() {
  if (_flResults) _flRunSearch();
  else _flOpenFolder(_flPath, false);
}

async function _flNewFolder() {
  const name = window.prompt("Name for the new folder:");
  if (name === null || !name.trim()) return;
  try {
    await _flChange("/api/files/folder", { path: _flPath, name });
    _flReload();
  } catch (err) {
    _flShowMessage(err.message, true);
  }
}

async function _flRename(entry) {
  const name = window.prompt(`New name for “${entry.name}”:`, entry.name);
  if (name === null || name.trim() === entry.name) return;
  try {
    await _flChange("/api/files/rename", { path: entry.path, name });
    _flReload();
  } catch (err) {
    _flShowMessage(err.message, true);
  }
}

async function _flDelete(entry) {
  const what = entry.dir ? `the folder “${entry.name}” and everything in it` : `“${entry.name}”`;
  if (!window.confirm(`Delete ${what}?\n\nIt is moved to the drive's .files-trash folder, so it can still be put back by hand.`)) return;
  try {
    await _flChange("/api/files/delete", { path: entry.path });
    _flReload();
    _flShowMessage(`Deleted “${entry.name}”. It is in .files-trash on the drive if you need it back.`);
  } catch (err) {
    _flShowMessage(err.message, true);
  }
}

// ── Uploads (in chunks, one file at a time, resumable after a dropped connection) ──

function _flSetUpDrop() {
  const panel = document.getElementById("fl-panel");
  let depth = 0; // dragenter/dragleave fire for every child element
  panel.addEventListener("dragenter", (e) => {
    if (!e.dataTransfer.types.includes("Files")) return;
    e.preventDefault();
    depth++;
    panel.classList.add("fl-dragging");
  });
  panel.addEventListener("dragover", (e) => {
    if (e.dataTransfer.types.includes("Files")) e.preventDefault();
  });
  panel.addEventListener("dragleave", () => {
    depth = Math.max(0, depth - 1);
    if (!depth) panel.classList.remove("fl-dragging");
  });
  panel.addEventListener("drop", (e) => {
    e.preventDefault();
    depth = 0;
    panel.classList.remove("fl-dragging");
    const files = [];
    let skipped = 0;
    for (const item of e.dataTransfer.items) {
      const entry = item.webkitGetAsEntry ? item.webkitGetAsEntry() : null;
      if (entry && entry.isDirectory) skipped++;
      else if (item.kind === "file") files.push(item.getAsFile());
    }
    if (skipped) _flShowMessage("Folders can't be uploaded yet. Make the folder with New folder, open it, and drop its files there.", true);
    _flQueueUploads(files);
  });
}

function _flQueueUploads(files) {
  if (!files.length) return;
  document.getElementById("fl-uploads").hidden = false;
  for (const file of files) {
    _flUploadQueue.push({ file, folder: _flPath, item: _flUploadItem(file, _flPath) });
  }
  _flUpdateUploadTitle();
  if (!_flUploading) _flRunUploads();
}

function _flUploadItem(file, folder) {
  const li = document.createElement("li");
  li.className = "fl-upload-item";
  const line = document.createElement("div");
  line.className = "fl-upload-line";
  const name = document.createElement("span");
  name.className = "fl-upload-name";
  name.textContent = file.name;
  name.title = (folder ? "Files/" + folder : "Files") + "/" + file.name;
  const status = document.createElement("span");
  status.className = "fl-upload-status";
  status.textContent = "Waiting · " + _flSize(file.size);
  line.append(name, status);
  const bar = document.createElement("div");
  bar.className = "fl-upload-bar";
  const fill = document.createElement("div");
  fill.className = "fl-upload-fill";
  bar.append(fill);
  li.append(line, bar);
  document.getElementById("fl-upload-list").append(li);
  return { li, status, fill };
}

async function _flRunUploads() {
  _flUploading = true;
  while (_flUploadQueue.length) {
    const job = _flUploadQueue.shift();
    _flUpdateUploadTitle();
    try {
      const path = await _flUploadFile(job);
      job.item.li.classList.add("fl-upload-done");
      const saved = path.split("/").pop();
      job.item.status.textContent = saved === job.file.name ? "✓ Done" : `✓ Saved as “${saved}”`;
      if (!_flResults && job.folder === _flPath) _flOpenFolder(_flPath, false);
    } catch (err) {
      job.item.li.classList.add("fl-upload-failed");
      job.item.status.textContent = err.message;
    }
  }
  _flUploading = false;
  _flUpdateUploadTitle();
}

function _flUpdateUploadTitle() {
  const waiting = _flUploadQueue.length + (_flUploading ? 1 : 0);
  document.getElementById("fl-uploads-title").textContent = waiting ? `Uploading · ${waiting} left` : "Uploads";
}

function _flUploadId() {
  const bytes = crypto.getRandomValues(new Uint8Array(16)); // works on plain http too, unlike randomUUID
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}

async function _flUploadFile(job) {
  const { file, folder, item } = job;
  const id = _flUploadId();
  let offset = 0;
  let failures = 0;
  for (;;) {
    const end = Math.min(offset + _FL_CHUNK_BYTES, file.size);
    const url = "/api/files/upload?" + new URLSearchParams({ path: folder, name: file.name, id, offset, size: file.size });
    let res;
    let result;
    try {
      res = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/octet-stream", [_FL_WRITE_HEADER]: "1" },
        body: file.slice(offset, end),
      });
      result = await res.json();
    } catch {
      if (++failures > _FL_UPLOAD_RETRIES) throw new Error("Upload failed: the connection kept dropping.");
      item.status.textContent = "Connection lost, retrying…";
      await new Promise((resolve) => setTimeout(resolve, _FL_RETRY_DELAY_MS * failures));
      continue; // the server says where to carry on from (409 with "received")
    }
    if (res.status === 403 && result.auth_required) {
      window.location.href = "/admin/login?next=" + encodeURIComponent("/files");
      throw new Error(result.error);
    }
    if (res.status === 409 && typeof result.received === "number") {
      if (++failures > _FL_UPLOAD_RETRIES) throw new Error(result.error);
      offset = result.received;
      continue;
    }
    if (!res.ok) throw new Error(result.error || "Upload failed.");
    failures = 0;
    offset = result.received;
    const percent = file.size ? (100 * offset) / file.size : 100;
    item.fill.style.width = percent.toFixed(1) + "%";
    item.status.textContent = `${_flSize(offset)} of ${_flSize(file.size)}`;
    if (result.done) return result.path;
  }
}

function _flClearFinishedUploads() {
  document.querySelectorAll(".fl-upload-done, .fl-upload-failed").forEach((li) => li.remove());
  if (!document.querySelector(".fl-upload-item")) document.getElementById("fl-uploads").hidden = true;
}

// ── Preview ──

function _flExt(name) {
  const dot = name.lastIndexOf(".");
  return dot > 0 ? name.slice(dot + 1).toLowerCase() : "";
}

function _flIcon(name) {
  const ext = _flExt(name);
  return _FL_ICONS[_FL_PREVIEW_KINDS[ext]] || _FL_ICONS[ext] || "📄";
}

function _flOpenFile(entry) {
  const kind = _FL_PREVIEW_KINDS[_flExt(entry.name)];
  if (!kind) {
    window.location.href = _flDownloadUrl(entry.path, false);
    return;
  }
  const inlineUrl = _flDownloadUrl(entry.path, true);
  document.getElementById("fl-preview-title").textContent = entry.name;
  document.getElementById("fl-preview-open").href = inlineUrl;
  document.getElementById("fl-preview-download").href = _flDownloadUrl(entry.path, false);
  const body = document.getElementById("fl-preview-body");
  body.replaceChildren();
  if (kind === "image") {
    const img = document.createElement("img");
    img.src = inlineUrl;
    img.alt = entry.name;
    body.append(img);
  } else if (kind === "video" || kind === "audio") {
    const media = document.createElement(kind);
    media.controls = true;
    media.preload = "metadata";
    media.src = inlineUrl;
    body.append(media);
  } else if (kind === "pdf") {
    const frame = document.createElement("iframe");
    frame.src = inlineUrl;
    frame.title = entry.name;
    body.append(frame);
  } else {
    _flPreviewText(entry, inlineUrl, body);
  }
  document.getElementById("fl-preview").showModal();
}

async function _flPreviewText(entry, url, body) {
  const pre = document.createElement("pre");
  body.append(pre);
  if (entry.size > _FL_TEXT_PREVIEW_MAX_BYTES) {
    pre.textContent = "This file is too big to show here. Use Download or Open in new tab.";
    return;
  }
  pre.textContent = "Loading…";
  try {
    const res = await fetch(url);
    if (!res.ok) throw new Error("The file could not be read.");
    pre.textContent = await res.text();
  } catch (err) {
    pre.textContent = err.message;
  }
}

function _flClosePreview() {
  document.getElementById("fl-preview").close();
}

// Stops videos and audio when the dialog closes (Esc, the × button, or the backdrop).
function _flClearPreview() {
  document.getElementById("fl-preview-body").replaceChildren();
}

// ── Helpers ──

function _flShowMessage(text, isError) {
  const el = document.getElementById("fl-message");
  el.textContent = text;
  el.hidden = !text;
  el.classList.toggle("fl-error", !!isError);
}

function _flSize(n) {
  const units = ["B", "KB", "MB", "GB", "TB"];
  let v = n;
  let i = 0;
  while (v >= 1024 && i < units.length - 1) {
    v /= 1024;
    i++;
  }
  return (i === 0 ? String(v) : v >= 100 ? v.toFixed(0) : v.toFixed(1)) + " " + units[i];
}

function _flDate(seconds) {
  return new Date(seconds * 1000).toLocaleString(undefined, {
    year: "numeric", month: "short", day: "numeric", hour: "numeric", minute: "2-digit",
  });
}
