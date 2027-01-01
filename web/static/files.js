// ── Files page — browse, upload, rename, delete and download the personal files on the external drive ──
// Drive only: the server returns 403 to anyone not signed in to the Drive (or as admin).
// Every name shown here comes from the file system, so it is set as text, never HTML.
// Markdown previews are the one place HTML is made, and they are drawn in a sandboxed frame with scripts off.

"use strict";

const _FL_SEARCH_DELAY_MS = 300;
const _FL_SEARCH_MIN_CHARS = 2;
const _FL_TEXT_PREVIEW_MAX_BYTES = 1_000_000;
const _FL_TOO_BIG_TEXT = "This file is too big to show here. Use Download or Open in new tab.";
// Markdown is drawn in a sandboxed frame with scripts off, so HTML inside a .md file can't touch this page.
// Popups are allowed (and escape the sandbox) so links open normally in a new tab, so every URL is
// checked first: only the schemes below are kept, and any other link or source is removed.
const _FL_MD_LINK_SCHEMES = new Set(["http:", "https:", "mailto:"]);
const _FL_MD_SOURCE_SCHEMES = new Set(["https:", "data:"]);
const _FL_MD_LINK_ATTRS = new Set(["href", "xlink:href"]);
const _FL_MD_URL_ATTRS = ["href", "xlink:href", "src", "action", "formaction", "poster", "background", "cite"];
// srcset holds several URLs; it is always removed rather than parsed.
const _FL_MD_DROP_ATTRS = ["srcset"];
const _FL_MD_SANDBOX = "allow-popups allow-popups-to-escape-sandbox";
const _FL_MD_CSP = "default-src 'none'; img-src https: data:; style-src 'unsafe-inline'";
const _FL_MD_STYLE = `
  body { margin: 0; padding: 16px 20px; background: #0d1117; color: #e6edf3;
    font: 15px/1.6 -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; word-wrap: break-word; }
  h1, h2, h3, h4, h5, h6 { margin: 1.2em 0 0.5em; line-height: 1.25; }
  h1, h2 { padding-bottom: 0.3em; border-bottom: 1px solid #30363d; }
  body > :first-child { margin-top: 0; }
  p, ul, ol, blockquote, pre, table { margin: 0 0 1em; }
  a { color: #39d0d8; }
  code { font-family: "Cascadia Mono", Consolas, "Courier New", monospace; font-size: 0.9em;
    background: #1c2128; padding: 0.15em 0.35em; border-radius: 4px; }
  pre { background: #161b22; border: 1px solid #30363d; border-radius: 6px; padding: 12px; overflow: auto; }
  pre code { background: none; padding: 0; }
  blockquote { margin-left: 0; padding: 0 1em; color: #7d8590; border-left: 4px solid #30363d; }
  table { border-collapse: collapse; display: block; overflow: auto; }
  th, td { border: 1px solid #30363d; padding: 6px 12px; }
  th { background: #161b22; }
  img { max-width: 100%; }
  hr { border: 0; border-top: 1px solid #30363d; margin: 1.5em 0; }
`;
// Phones get larger preview text. Decided by the screen, not the frame: the editor's
// side-by-side preview is narrower than a phone breakpoint on a desktop.
const _FL_PHONE_QUERY = "(max-width: 640px)";
const _FL_MD_PHONE_STYLE = "body { font-size: 21px; }";
// Must match _FILES_UPLOAD_CHUNK_BYTES and _FILES_WRITE_HEADER on the server.
const _FL_CHUNK_BYTES = 16 * 1024 * 1024;
const _FL_WRITE_HEADER = "X-MeshBot-Files";
const _FL_UPLOAD_RETRIES = 5;
const _FL_RETRY_DELAY_MS = 2000;
const _FL_FOLDER_ERRORS_SHOWN = 20;
// System clutter left by Windows and macOS; skipped in folder uploads.
const _FL_SKIP_NAMES = new Set(["thumbs.db", "desktop.ini", ".ds_store"]);
// Only these open in the preview. Must match _FILES_INLINE_TYPES on the server, except the videos, which match
// _VIDEO_EXTENSIONS: those the browser can't play are shown from a converted copy.
const _FL_PREVIEW_KINDS = {
  jpg: "image", jpeg: "image", png: "image", gif: "image", webp: "image", bmp: "image",
  mp4: "video", m4v: "video", webm: "video", mov: "video",
  avi: "video", mpg: "video", mpeg: "video", wmv: "video", "3gp": "video", mkv: "video",
  mp3: "audio", m4a: "audio", ogg: "audio", wav: "audio",
  pdf: "pdf",
  md: "markdown",
  txt: "text", csv: "text", log: "text", json: "text",
};
// Must match _FILES_EDITABLE_EXTENSIONS on the server. Markdown files get the formatting toolbar and live preview.
const _FL_EDIT_EXTS = new Set(["md", "txt", "csv", "log", "json"]);
const _FL_EDIT_SAVED = "Saved.";
const _FL_EDIT_DISCARD = "Discard your changes?";
// Videos the browser may play from the original while no copy has been made.
const _FL_NATIVE_VIDEO_EXTS = new Set(["mp4", "m4v", "webm", "mov"]);
const _FL_VIDEO_MESSAGES = {
  waiting: "Your browser can't play this video yet. Download it to watch in VLC.",
  converting: "The copy your browser can play is being made now. Try again shortly, or download it to watch in VLC.",
  failed: "This video couldn't be converted. Download it to watch in VLC.",
};
const _FL_VIDEO_CHECK_FAILED = "The video could not be checked.";
// Toolbar buttons for Markdown: label, tooltip, text before, placeholder, text after, and whether it starts a line.
const _FL_MD_TOOLS = [
  { label: "B", title: "Bold", before: "**", sample: "bold", after: "**" },
  { label: "I", title: "Italic", before: "_", sample: "italic", after: "_" },
  { label: "H", title: "Heading", before: "## ", sample: "Heading", after: "", line: true },
  { label: "• List", title: "Bulleted list item", before: "- ", sample: "item", after: "", line: true },
  { label: "1. List", title: "Numbered list item", before: "1. ", sample: "item", after: "", line: true },
  { label: "☐ Task", title: "Checkbox item", before: "- [ ] ", sample: "task", after: "", line: true },
  { label: "❝", title: "Quote", before: "> ", sample: "quote", after: "", line: true },
  { label: "🔗", title: "Link", before: "[", sample: "text", after: "](https://)" },
  { label: "`</>`", title: "Code", before: "`", sample: "code", after: "`" },
];
let _flEditSource = "";

const _FL_ICONS = {
  image: "🖼️", video: "🎞️", audio: "🎵", pdf: "📕", text: "📄", markdown: "📄",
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
const FL_EXPAND_KEY = "fl-preview-expanded"; // localStorage: "1" when the preview fills the window
const FL_PHONE_QUERY = "(max-width: 640px)"; // keep in step with the Expand button rule in files.css
const _flUploadQueue = []; // {file, folder, name, report} waiting to upload, one at a time
let _flUploading = false;

document.addEventListener("DOMContentLoaded", () => {
  const label = document.getElementById("refresh-label");
  if (label) label.textContent = "";
  document.getElementById("fl-search").addEventListener("input", _flOnSearchInput);
  document.querySelectorAll(".fl-sort").forEach((btn) => btn.addEventListener("click", () => _flSetSort(btn.dataset.sort)));
  document.getElementById("fl-preview-close").addEventListener("click", _flClosePreview);
  const preview = document.getElementById("fl-preview");
  document.getElementById("fl-preview-expand").addEventListener("click", () => _flSetExpanded(!preview.classList.contains("fl-expanded")));
  _flSetExpanded(_flLoadExpanded(), false); // applying the saved choice must not overwrite it
  preview.addEventListener("close", _flClearPreview);
  preview.addEventListener("click", (e) => {
    if (e.target === preview) _flClosePreview(); // click on the backdrop
  });
  window.addEventListener("popstate", () => _flOpenFolder(_flPathFromUrl(), false));
  document.getElementById("fl-new-folder").addEventListener("click", _flNewFolder);
  document.getElementById("fl-new-markdown").addEventListener("click", _flNewMarkdown);
  const input = document.getElementById("fl-upload-input");
  document.getElementById("fl-upload").addEventListener("click", () => input.click());
  input.addEventListener("change", () => {
    _flQueueUploads([...input.files]);
    input.value = "";
  });
  const folderInput = document.getElementById("fl-folder-input");
  document.getElementById("fl-upload-folder").addEventListener("click", () => folderInput.click());
  folderInput.addEventListener("change", () => _flOnFolderPicked(folderInput));
  document.getElementById("fl-uploads-clear").addEventListener("click", _flClearFinishedUploads);
  _flSetUpDrop();
  _flSetUpNewMenu();
  window.addEventListener("beforeunload", (e) => {
    if (_flUploading || flNamesPending()) e.preventDefault(); // ask before leaving mid-upload or mid-naming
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

// A folder and everything in it, zipped by the server as it downloads; "" is the whole Drive.
function _flZipUrl(path) {
  return "/api/files/zip?path=" + encodeURIComponent(path);
}

async function _flFetch(url) {
  const res = await fetch(url);
  const result = await res.json();
  if (res.status === 403 && result.auth_required) {
    window.location.href = "/drive/login?next=" + encodeURIComponent("/files");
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
    document.getElementById("fl-download-folder").hidden = true; // there is no folder to zip
  }
}

function _flRenderCrumbs() {
  const zip = document.getElementById("fl-download-folder");
  zip.href = _flZipUrl(_flPath);
  zip.hidden = !!_flResults; // search results aren't one folder; each folder in them has its own button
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
  const dl = document.createElement("a");
  dl.className = "fl-dl";
  dl.href = entry.dir ? _flZipUrl(entry.path) : _flDownloadUrl(entry.path, false);
  dl.title = entry.dir ? "Download as ZIP" : "Download";
  dl.setAttribute("aria-label", "Download " + entry.name + (entry.dir ? " as a ZIP" : ""));
  dl.textContent = "⬇️";
  actions.append(dl);
  actions.append(_flRowButton("✏️", "Rename " + entry.name, () => _flRename(entry)));
  if (_flCanChange()) {
    actions.append(_flRowButton("🗑️", "Delete " + entry.name, () => _flDelete(entry)));
  }
  act.append(actions);
  return row;
}

// Only a Drive admin may edit or delete; the server refuses everyone else too.
function _flCanChange() {
  return Boolean(document.getElementById("fl-panel").dataset.canChange);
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

// ── "New" menu ──
// A popover, so it draws above the panel (which clips its contents) and closes on Esc or an outside click.

function _flSetUpNewMenu() {
  const button = document.getElementById("fl-new");
  const menu = document.getElementById("fl-new-menu");
  // Lines the menu's right edge up under the button each time it opens.
  menu.addEventListener("beforetoggle", (e) => {
    if (e.newState !== "open") return;
    const box = button.getBoundingClientRect();
    menu.style.top = `${box.bottom + 4}px`;
    menu.style.right = `${document.documentElement.clientWidth - box.right}px`;
    menu.style.maxHeight = `${window.innerHeight - box.bottom - 12}px`;
  });
  // Capture phase: the menu is gone before the chosen item opens its prompt, picker or dialog.
  menu.addEventListener("click", (e) => {
    if (e.target.closest(".fl-menu-item")) menu.hidePopover();
  }, true);
  // The menu doesn't move with the page, so scrolling or resizing closes it.
  const close = (e) => {
    if (e.target !== menu && menu.matches(":popover-open")) menu.hidePopover();
  };
  window.addEventListener("scroll", close, true);
  window.addEventListener("resize", close);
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
    window.location.href = "/drive/login?next=" + encodeURIComponent("/files");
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

// Makes an empty .md file in the current folder and opens it in the editor.
async function _flNewMarkdown() {
  const name = window.prompt("Name for the new Markdown file:");
  if (name === null || !name.trim()) return;
  try {
    const { path } = await _flChange("/api/files/markdown", { path: _flPath, name });
    _flReload();
    _flEditNewFile({ name: path.split("/").pop(), path, dir: false, size: 0 });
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
// A job is {file, folder, name, report}: *name* is the file name, or for a folder upload its
// path inside the folder ("Trip/Day 1/photo.jpg"); the server makes the folders.
// *report* is the progress row: one per loose file, one shared by every file of a folder.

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
    // Items stop working once this handler returns, so take everything out of them now.
    const files = [];
    const folders = [];
    for (const item of e.dataTransfer.items) {
      if (item.kind !== "file") continue;
      const entry = item.webkitGetAsEntry ? item.webkitGetAsEntry() : null;
      if (entry && entry.isDirectory) folders.push(entry);
      else files.push(item.getAsFile());
    }
    _flQueueUploads(files);
    // Reading a dropped folder takes a while; remember where it was dropped in case the user moves on.
    const target = { folder: _flPath, entries: _flEntries };
    for (const entry of folders) _flQueueDroppedFolder(entry, target);
  });
}

// "Upload folder" picker: every file comes with webkitRelativePath "Top/sub/file".
function _flOnFolderPicked(input) {
  const files = [...input.files];
  input.value = "";
  if (!files.length) return;
  const top = files[0].webkitRelativePath.split("/")[0];
  _flQueueFolder(top, files.map((file) => ({ file, rel: file.webkitRelativePath })), { folder: _flPath, entries: _flEntries });
}

// *target* is {folder, entries}: the folder the files go into and its listing, taken when they were chosen.
async function _flQueueDroppedFolder(entry, target) {
  const found = [];
  try {
    await _flReadEntry(entry, "", found);
  } catch {
    _flShowMessage(`“${entry.name}” couldn't be read, so it wasn't uploaded.`, true);
    return;
  }
  _flQueueFolder(entry.name, found, target);
}

// Collects every file under a dropped folder as {file, rel} with rel = "Top/sub/file".
async function _flReadEntry(entry, prefix, found) {
  if (entry.isFile) {
    const file = await new Promise((resolve, reject) => entry.file(resolve, reject));
    found.push({ file, rel: prefix + entry.name });
  } else if (entry.isDirectory) {
    const reader = entry.createReader();
    for (;;) {
      // readEntries hands back a batch at a time; an empty batch means the folder is done.
      const batch = await new Promise((resolve, reject) => reader.readEntries(resolve, reject));
      if (!batch.length) break;
      for (const child of batch) await _flReadEntry(child, prefix + entry.name + "/", found);
    }
  }
}

// Asks for a name for each file, then queues them. *photo* files come straight from the camera.
function _flQueueUploads(files, photo = false) {
  if (!files.length) return;
  const folder = _flPath;
  const now = new Date();
  const items = files.map((file) => ({ file, prefix: "", name: photo ? flPhotoName(file.name, now) : file.name, preview: photo }));
  flAskNames(items, (kept) => {
    for (const { item, name } of kept) _flAddUpload(item.file, folder, name);
  });
}

// Queues one file to be saved as *name*, without asking.
function _flAddUpload(file, folder, name) {
  _flUploadQueue.push({ file, folder, name, report: _flFileReport(file, folder, name) });
  _flStartUploads();
}

function _flQueueFolder(top, found, target) {
  const { folder, entries } = target;
  const existing = entries.find((e) => e.name === top);
  if (existing && !existing.dir) {
    _flShowMessage(`A file called “${top}” is already here, so the folder can't be uploaded. Rename one of them first.`, true);
    return;
  }
  const where = folder ? "Files/" + folder : "Files";
  if (existing && !window.confirm(`A folder called “${top}” is already in ${where}.\n\nUpload into it? Files with the same name get a “(1)” copy; nothing is replaced.`)) return;
  const files = found.filter(({ file }) => !_FL_SKIP_NAMES.has(file.name.toLowerCase()));
  if (!files.length) {
    _flShowMessage(`“${top}” has no files to upload.`, true);
    return;
  }
  const items = files.map(({ file, rel }) => {
    const slash = rel.lastIndexOf("/") + 1;
    return { file, prefix: rel.slice(0, slash), name: rel.slice(slash) };
  });
  flAskNames(items, (kept) => {
    const report = _flFolderReport(top, kept.map(({ item }) => item), folder);
    for (const { item, name } of kept) _flUploadQueue.push({ file: item.file, folder, name: item.prefix + name, report });
    _flStartUploads();
  });
}

function _flStartUploads() {
  document.getElementById("fl-uploads").hidden = false;
  _flUpdateUploadTitle();
  if (!_flUploading) _flRunUploads();
}

// One row in the upload list: name, status text and a progress bar.
function _flUploadRow(label, title) {
  const li = document.createElement("li");
  li.className = "fl-upload-item";
  const line = document.createElement("div");
  line.className = "fl-upload-line";
  const name = document.createElement("span");
  name.className = "fl-upload-name";
  name.textContent = label;
  name.title = title;
  const status = document.createElement("span");
  status.className = "fl-upload-status";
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

function _flFileReport(file, folder, name) {
  const row = _flUploadRow(name, (folder ? "Files/" + folder : "Files") + "/" + name);
  row.status.textContent = "Waiting · " + _flSize(file.size);
  return {
    progress(sent) {
      row.fill.style.width = (file.size ? (100 * sent) / file.size : 100).toFixed(1) + "%";
      row.status.textContent = `${_flSize(sent)} of ${_flSize(file.size)}`;
    },
    retrying() {
      row.status.textContent = "Connection lost, retrying…";
    },
    done(job, path) {
      row.li.classList.add("fl-upload-done");
      const saved = path.split("/").pop();
      row.status.textContent = saved === job.name ? "✓ Done" : `✓ Saved as “${saved}”`;
      return true; // this row is finished
    },
    failed(job, message) {
      row.li.classList.add("fl-upload-failed");
      row.status.textContent = message;
      return true;
    },
  };
}

function _flFolderReport(top, files, folder) {
  const row = _flUploadRow("📁 " + top, (folder ? "Files/" + folder : "Files") + "/" + top);
  const errors = document.createElement("ul");
  errors.className = "fl-upload-errors";
  row.li.append(errors);
  const totalFiles = files.length;
  const totalBytes = files.reduce((sum, { file }) => sum + file.size, 0);
  let doneFiles = 0;
  let failedFiles = 0;
  let doneBytes = 0; // bytes of files already finished (or given up on)
  const show = (current) => {
    const sent = doneBytes + current;
    row.fill.style.width = (totalBytes ? (100 * sent) / totalBytes : 100).toFixed(1) + "%";
    row.status.textContent = `${doneFiles + failedFiles} of ${totalFiles} files · ${_flSize(sent)} of ${_flSize(totalBytes)}`;
  };
  const settle = (job) => {
    doneBytes += job.file.size;
    show(0);
    const finished = doneFiles + failedFiles === totalFiles;
    if (finished) {
      row.li.classList.add(failedFiles ? "fl-upload-failed" : "fl-upload-done");
      row.status.textContent = failedFiles ? `${doneFiles} of ${totalFiles} uploaded, ${failedFiles} failed` : `✓ ${totalFiles} files`;
    }
    return finished;
  };
  show(0);
  return {
    progress: show,
    retrying() {
      row.status.textContent = "Connection lost, retrying…";
    },
    done(job) {
      doneFiles++;
      return settle(job);
    },
    failed(job, message) {
      failedFiles++;
      if (failedFiles <= _FL_FOLDER_ERRORS_SHOWN) {
        const li = document.createElement("li");
        li.textContent = `${job.name}: ${message}`;
        errors.append(li);
      } else if (failedFiles === _FL_FOLDER_ERRORS_SHOWN + 1) {
        const li = document.createElement("li");
        li.textContent = "…and more.";
        errors.append(li);
      }
      return settle(job);
    },
  };
}

async function _flRunUploads() {
  _flUploading = true;
  while (_flUploadQueue.length) {
    const job = _flUploadQueue.shift();
    _flUpdateUploadTitle();
    let finished;
    try {
      const path = await _flUploadFile(job);
      finished = job.report.done(job, path);
    } catch (err) {
      finished = job.report.failed(job, err.message);
    }
    // Refresh the list once a file or a whole folder is done, not after every file of a folder.
    if (finished && !_flResults && job.folder === _flPath) _flOpenFolder(_flPath, false);
  }
  _flUploading = false;
  _flUpdateUploadTitle();
}

function _flUpdateUploadTitle() {
  const waiting = _flUploadQueue.length + (_flUploading ? 1 : 0);
  document.getElementById("fl-uploads-title").textContent = waiting
    ? `Uploading · ${waiting} file${waiting === 1 ? "" : "s"} left`
    : "Uploads";
}

function _flUploadId() {
  const bytes = crypto.getRandomValues(new Uint8Array(16)); // works on plain http too, unlike randomUUID
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}

async function _flUploadFile(job) {
  const { file, folder, name, report } = job;
  const id = _flUploadId();
  let offset = 0;
  let failures = 0;
  for (;;) {
    const end = Math.min(offset + _FL_CHUNK_BYTES, file.size);
    const url = "/api/files/upload?" + new URLSearchParams({ path: folder, name, id, offset, size: file.size });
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
      report.retrying();
      await new Promise((resolve) => setTimeout(resolve, _FL_RETRY_DELAY_MS * failures));
      continue; // the server says where to carry on from (409 with "received")
    }
    if (res.status === 403 && result.auth_required) {
      window.location.href = "/drive/login?next=" + encodeURIComponent("/files");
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
    report.progress(offset);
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
  const body = _flPrepareDialog(entry);
  if (kind === "image") {
    const img = document.createElement("img");
    img.src = inlineUrl;
    img.alt = entry.name;
    body.append(img);
  } else if (kind === "video") {
    _flPreviewVideo(entry, inlineUrl, body);
  } else if (kind === "audio") {
    body.append(_flPlayer(kind, inlineUrl));
  } else if (kind === "pdf") {
    const frame = document.createElement("iframe");
    frame.src = inlineUrl;
    frame.title = entry.name;
    body.append(frame);
  } else if (kind === "markdown") {
    _flPreviewMarkdown(entry, inlineUrl, body);
  } else {
    _flPreviewText(entry, inlineUrl, body);
  }
  document.getElementById("fl-preview").showModal();
}

function _flPlayer(kind, url) {
  const media = document.createElement(kind);
  media.controls = true;
  media.preload = "metadata";
  media.src = url;
  return media;
}

// Plays the converted copy when there is one, else the original if the browser can, else says why not.
async function _flPreviewVideo(entry, originalUrl, body) {
  const note = document.createElement("p");
  note.className = "cl-muted";
  note.textContent = "Loading…";
  body.append(note);
  const open = document.getElementById("fl-preview-open");
  open.hidden = true;
  const query = "?path=" + encodeURIComponent(entry.path);
  let state = "";
  try {
    const res = await fetch("/api/files/video" + query);
    if (res.ok) state = (await res.json()).state;
  } catch (_) {
    /* reported below */
  }
  if (!body.contains(note)) return; // closed, or another file opened
  let url = "";
  if (state === "ready") url = "/api/files/video/play" + query;
  // "converting" and "failed" mean the original is known not to play.
  else if ((state === "native" || state === "waiting") && _FL_NATIVE_VIDEO_EXTS.has(_flExt(entry.name))) url = originalUrl;
  if (url) {
    open.href = url;
    open.hidden = false;
    body.replaceChildren(_flPlayer("video", url));
  } else {
    note.textContent = _FL_VIDEO_MESSAGES[state] || _FL_VIDEO_CHECK_FAILED;
  }
}

// Points the preview dialog's title and links at *entry* and returns its emptied body.
function _flPrepareDialog(entry) {
  document.getElementById("fl-preview-title").textContent = entry.name;
  const open = document.getElementById("fl-preview-open");
  open.href = _flDownloadUrl(entry.path, true);
  open.hidden = false;
  document.getElementById("fl-preview-download").href = _flDownloadUrl(entry.path, false);
  const body = document.getElementById("fl-preview-body");
  body.replaceChildren();
  return body;
}

// Opens a just-made, empty file straight in the editor.
function _flEditNewFile(entry) {
  const body = _flPrepareDialog(entry);
  document.getElementById("fl-preview").showModal(); // first, so the text box can take focus
  _flStartEdit(entry, body, "");
}

// Fetches a text file for the preview; throws an Error with a readable message.
async function _flFetchText(entry, url) {
  if (entry.size > _FL_TEXT_PREVIEW_MAX_BYTES) throw new Error(_FL_TOO_BIG_TEXT);
  const res = await fetch(url);
  if (!res.ok) throw new Error("The file could not be read.");
  return await res.text();
}

async function _flPreviewText(entry, url, body) {
  const pre = document.createElement("pre");
  body.append(pre);
  pre.textContent = "Loading…";
  try {
    const source = await _flFetchText(entry, url);
    if (body.contains(pre)) _flShowText(entry, source, body);
  } catch (err) {
    pre.textContent = err.message;
  }
}

// Shows *source* as plain text, with the Edit button for editable files.
function _flShowText(entry, source, body) {
  body.replaceChildren();
  const pre = document.createElement("pre");
  pre.textContent = source;
  body.append(pre);
  _flOfferEdit(entry, body, source);
}

// ── Editing text and Markdown files ──

// Shows the Edit button for an editable file whose text has loaded.
function _flOfferEdit(entry, body, source) {
  if (!_flCanChange() || !_FL_EDIT_EXTS.has(_flExt(entry.name)) || !body.isConnected) return;
  const start = document.getElementById("fl-edit-start");
  start.hidden = false;
  start.onclick = () => _flStartEdit(entry, body, source);
}

function _flEditButtons(editing) {
  document.getElementById("fl-edit-start").hidden = editing;
  document.getElementById("fl-edit-cancel").hidden = !editing;
  document.getElementById("fl-edit-save").hidden = !editing;
  document.getElementById("fl-preview-toggle").hidden = true;
  document.getElementById("fl-edit-status").hidden = true;
}

// Replaces the preview with a text box (plus toolbar and live preview for Markdown).
function _flStartEdit(entry, body, source) {
  const isMarkdown = _flExt(entry.name) === "md";
  _flEditSource = source;
  body.replaceChildren();
  body.classList.add("fl-editing");
  const area = document.createElement("textarea");
  area.className = "fl-editor";
  area.value = source;
  area.spellcheck = true;
  area.setAttribute("aria-label", "Edit " + entry.name);
  const pane = document.createElement("div");
  pane.className = "fl-edit-pane";
  if (isMarkdown) {
    pane.append(_flEditToolbar(area));
    const frame = document.createElement("iframe");
    frame.className = "fl-md-frame fl-edit-live";
    frame.title = "Live preview";
    frame.setAttribute("sandbox", _FL_MD_SANDBOX);
    let timer = null;
    const refresh = () => { frame.srcdoc = _flMarkdownPage(area.value); };
    area.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(refresh, _FL_SEARCH_DELAY_MS); });
    area.addEventListener("keydown", (ev) => _flEditShortcut(ev, area));
    const split = document.createElement("div");
    split.className = "fl-edit-split";
    split.append(area, frame);
    pane.append(split);
    refresh();
  } else {
    pane.append(area);
  }
  body.append(pane);
  _flEditButtons(true);
  document.getElementById("fl-edit-cancel").onclick = () => _flCancelEdit(entry, body, area);
  document.getElementById("fl-edit-save").onclick = () => _flSaveEdit(entry, body, area);
  area.focus();
}

function _flEditToolbar(area) {
  const bar = document.createElement("div");
  bar.className = "fl-edit-toolbar";
  for (const tool of _FL_MD_TOOLS) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "fl-button";
    btn.textContent = tool.label;
    btn.title = tool.title;
    btn.setAttribute("aria-label", tool.title);
    btn.addEventListener("click", () => {
      _flEditWrap(area, tool);
      area.dispatchEvent(new Event("input"));
    });
    bar.append(btn);
  }
  return bar;
}

// Ctrl/Cmd+B, I and K format the selection; Ctrl/Cmd+S saves.
function _flEditShortcut(ev, area) {
  if (!(ev.ctrlKey || ev.metaKey)) return;
  const key = ev.key.toLowerCase();
  const tool = { b: _FL_MD_TOOLS[0], i: _FL_MD_TOOLS[1], k: _FL_MD_TOOLS[7] }[key];
  if (tool) {
    ev.preventDefault();
    _flEditWrap(area, tool);
    area.dispatchEvent(new Event("input"));
  } else if (key === "s") {
    ev.preventDefault();
    document.getElementById("fl-edit-save").click();
  }
}

// Wraps the selection in Markdown marks (or puts the marks at the start of its lines for list-like tools).
function _flEditWrap(area, tool) {
  const { selectionStart: start, selectionEnd: end, value } = area;
  const picked = value.slice(start, end) || tool.sample;
  let insert;
  let from = start;
  if (tool.line) {
    from = value.lastIndexOf("\n", start - 1) + 1;
    const lines = value.slice(from, end).split("\n");
    insert = (end > start ? lines : [tool.sample]).map((line) => tool.before + line).join("\n");
    area.setRangeText(insert, from, end > start ? end : start, "select");
  } else {
    insert = tool.before + picked + tool.after;
    area.setRangeText(insert, start, end, "select");
    area.setSelectionRange(start + tool.before.length, start + tool.before.length + picked.length);
  }
  area.focus();
}

async function _flSaveEdit(entry, body, area) {
  const save = document.getElementById("fl-edit-save");
  const status = document.getElementById("fl-edit-status");
  save.disabled = true;
  try {
    await _flChange("/api/files/save", { path: entry.path, text: area.value });
  } catch (err) {
    status.textContent = err.message;
    status.hidden = false;
    save.disabled = false;
    return;
  }
  save.disabled = false;
  entry.size = new Blob([area.value]).size;
  _flFinishEdit(entry, body, area.value);
  const done = document.getElementById("fl-edit-status");
  done.textContent = _FL_EDIT_SAVED;
  done.hidden = false;
  _flReload();
}

function _flCancelEdit(entry, body, area) {
  if (area.value !== _flEditSource && !window.confirm(_FL_EDIT_DISCARD)) return;
  _flFinishEdit(entry, body, _flEditSource);
}

// Goes back to the read-only preview showing *text*.
function _flFinishEdit(entry, body, text) {
  body.classList.remove("fl-editing");
  _flEditButtons(false);
  if (_flExt(entry.name) === "md") _flShowMarkdown(entry, text, body);
  else _flShowText(entry, text, body);
}

// Shows a Markdown file formatted, with a button to switch to the plain source and back.
async function _flPreviewMarkdown(entry, url, body) {
  const pre = document.createElement("pre");
  pre.textContent = "Loading…";
  body.append(pre);
  try {
    const source = await _flFetchText(entry, url);
    if (body.contains(pre)) _flShowMarkdown(entry, source, body); // else the dialog was closed or another file opened
  } catch (err) {
    pre.textContent = err.message;
  }
}

function _flShowMarkdown(entry, source, body) {
  body.replaceChildren();
  const pre = document.createElement("pre");
  pre.textContent = source;
  const frame = document.createElement("iframe");
  frame.className = "fl-md-frame";
  frame.title = entry.name;
  frame.setAttribute("sandbox", _FL_MD_SANDBOX);
  frame.srcdoc = _flMarkdownPage(source);
  const toggle = document.getElementById("fl-preview-toggle");
  const showFormatted = (formatted) => {
    frame.hidden = !formatted;
    pre.hidden = formatted;
    toggle.textContent = formatted ? "Show source" : "Show formatted";
  };
  toggle.onclick = () => showFormatted(frame.hidden);
  body.append(pre, frame);
  showFormatted(true);
  toggle.hidden = false;
  _flOfferEdit(entry, body, source);
}

// A complete HTML page for the sandboxed frame: CSP, dark styles, and safe links that open in a new tab.
function _flMarkdownPage(source) {
  // DOMParser documents are inert: nothing in them loads or runs while the URLs are checked.
  const doc = new DOMParser().parseFromString(marked.parse(source, { gfm: true }), "text/html");
  for (const el of doc.body.querySelectorAll("*")) _flMarkdownCleanUrls(el);
  const phoneStyle = window.matchMedia(_FL_PHONE_QUERY).matches ? _FL_MD_PHONE_STYLE : "";
  return `<!doctype html><html><head><meta charset="utf-8">`
    + `<meta http-equiv="Content-Security-Policy" content="${_FL_MD_CSP}">`
    + `<style>${_FL_MD_STYLE}${phoneStyle}</style></head><body>${doc.body.innerHTML}</body></html>`;
}

// Removes every URL attribute whose scheme isn't allowed (javascript:, data: links, relative paths).
// Links to "#section" stay in the frame; other kept links open in a new tab.
function _flMarkdownCleanUrls(el) {
  for (const attr of _FL_MD_DROP_ATTRS) el.removeAttribute(attr);
  for (const attr of _FL_MD_URL_ATTRS) {
    const value = el.getAttribute(attr);
    if (value === null) continue;
    const isLink = _FL_MD_LINK_ATTRS.has(attr);
    if (isLink && value.startsWith("#")) continue;
    if (!_flMarkdownUrlAllowed(value, isLink ? _FL_MD_LINK_SCHEMES : _FL_MD_SOURCE_SCHEMES)) {
      el.removeAttribute(attr);
    } else if (isLink) {
      el.setAttribute("target", "_blank");
      el.setAttribute("rel", "noopener noreferrer");
    }
  }
}

// True if the value is an absolute URL with one of the given schemes; relative URLs are not allowed.
function _flMarkdownUrlAllowed(value, schemes) {
  let allowed = false;
  try {
    allowed = schemes.has(new URL(value.trim()).protocol);
  } catch {
    allowed = false; // relative or malformed
  }
  return allowed;
}

// Makes the preview dialog fill the browser window (or puts it back) and remembers the choice.
function _flSetExpanded(expanded, remember = true) {
  document.getElementById("fl-preview").classList.toggle("fl-expanded", expanded);
  const button = document.getElementById("fl-preview-expand");
  button.setAttribute("aria-pressed", String(expanded));
  button.innerHTML = expanded ? "&#9974; Shrink" : "&#9974; Expand";
  if (!remember) return;
  try {
    localStorage.setItem(FL_EXPAND_KEY, expanded ? "1" : "0");
  } catch (_) {
    /* storage unavailable: the choice just isn't remembered */
  }
}

// The remembered Expand choice; off when storage is unavailable or on a phone (no Expand button there).
function _flLoadExpanded() {
  let expanded = false;
  try {
    expanded = localStorage.getItem(FL_EXPAND_KEY) === "1" && !window.matchMedia(FL_PHONE_QUERY).matches;
  } catch (_) {
    /* storage unavailable */
  }
  return expanded;
}

function _flClosePreview() {
  document.getElementById("fl-preview").close();
}

// Stops videos and audio when the dialog closes (Esc, the × button, or the backdrop).
function _flClearPreview() {
  document.getElementById("fl-preview-body").replaceChildren();
  const toggle = document.getElementById("fl-preview-toggle");
  toggle.hidden = true;
  toggle.onclick = null;
  document.getElementById("fl-preview-body").classList.remove("fl-editing");
  _flEditButtons(false);
  document.getElementById("fl-edit-start").hidden = true;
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
