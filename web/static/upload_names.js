// ── Files page — name every file before it is uploaded ──
// Files chosen, dropped or photographed are listed in a dialog with an editable name each;
// nothing is sent until the dialog's Upload button is pressed. The extension is kept as it is.

"use strict";

// Must match FileManager.clean_name on the server.
const _FL_NAME_FORBIDDEN = /[<>:"/\\|?*\x00-\x1f]/;
const _FL_NAME_MAX_BYTES = 255;
const _FL_NAME_ERR_EMPTY = "Type a name.";
const _FL_NAME_ERR_CHARS = 'A name can\'t contain any of these: < > : " / \\ | ? *';
const _FL_NAME_ERR_DOTS = "A name can't be just dots.";
const _FL_NAME_ERR_END = "A name can't end with a dot.";
const _FL_NAME_ERR_LONG = "That name is too long.";
const _FL_PHOTO_PREFIX = "Photo";
const _FL_PHOTO_EXT = ".jpg";
const _FL_NAMES_DISCARD = "Don't upload these files?";

// "trip.final.JPG" → {stem: "trip.final", ext: ".JPG"}; ".env" and "README" have no extension.
function flSplitName(name) {
  const dot = name.lastIndexOf(".");
  return dot > 0 ? { stem: name.slice(0, dot), ext: name.slice(dot) } : { stem: name, ext: "" };
}

// The name to save from what is in the box. An untouched box keeps the original name exactly,
// and typing the extension again doesn't double it.
function flTypedName(typed, original) {
  const { stem, ext } = flSplitName(original);
  let name = original;
  if (typed !== stem) {
    let base = typed.trim();
    if (ext && base.toLowerCase().endsWith(ext.toLowerCase())) base = base.slice(0, -ext.length).trim();
    name = base ? base + ext : "";
  }
  return name;
}

// What is wrong with a file name, or "" when the server will accept it.
function flNameError(name) {
  const cleaned = name.trim();
  let error = "";
  if (!cleaned) error = _FL_NAME_ERR_EMPTY;
  else if (/^\.+$/.test(cleaned)) error = _FL_NAME_ERR_DOTS;
  else if (_FL_NAME_FORBIDDEN.test(cleaned)) error = _FL_NAME_ERR_CHARS;
  else if (cleaned.endsWith(".")) error = _FL_NAME_ERR_END;
  else if (new TextEncoder().encode(cleaned).length > _FL_NAME_MAX_BYTES) error = _FL_NAME_ERR_LONG;
  return error;
}

// What is wrong with the folders in an upload path ("Trip/Day 1/"), or "" when nothing is.
function flPrefixError(prefix) {
  const bad = prefix.split("/").slice(0, -1).find((folder) => flNameError(folder));
  return bad === undefined ? "" : `Folder “${bad}”: ${flNameError(bad)} Rename it on your device, or remove this file.`;
}

// Cameras call every picture something like "image.jpg", so photos start with a dated name.
function flPhotoName(original, date) {
  const p = (n) => String(n).padStart(2, "0");
  const day = `${date.getFullYear()}-${p(date.getMonth() + 1)}-${p(date.getDate())}`;
  const time = `${p(date.getHours())}${p(date.getMinutes())}${p(date.getSeconds())}`;
  return `${_FL_PHOTO_PREFIX} ${day} ${time}${flSplitName(original).ext || _FL_PHOTO_EXT}`;
}

// ── Dialog ──
// A group is one choice of files: {items: [{file, prefix, name, preview}], commit(kept)}.
// *prefix* is the folders inside an uploaded folder ("Trip/Day 1/"); *kept* is [{item, name}].
let _flNameGroups = [];

// True while files are waiting in the dialog.
function flNamesPending() {
  return _flNameGroups.length > 0;
}

// Adds a group to the dialog, opening it if needed. A folder read can finish while it is already open.
function flAskNames(items, commit) {
  const group = { rows: [], commit };
  const list = document.getElementById("names-list");
  for (const item of items) {
    const row = _flNameRow(group, item);
    group.rows.push(row);
    list.append(row.li);
  }
  _flNameGroups.push(group);
  _flNamesCount();
  const dialog = document.getElementById("names-dialog");
  if (!dialog.open) {
    dialog.showModal();
    const first = _flNameRows()[0];
    if (first) first.input.focus();
  }
}

function _flNameRow(group, item) {
  const { stem, ext } = flSplitName(item.name);
  const li = document.createElement("li");
  li.className = "names-item";
  const row = { li, item };
  if (item.preview) {
    const img = document.createElement("img");
    img.className = "names-preview";
    img.alt = "The photo you took";
    img.src = row.url = URL.createObjectURL(item.file);
    li.append(img);
  }
  const from = document.createElement("span");
  from.className = "names-from";
  from.textContent = `${item.preview ? "New photo" : item.prefix + item.name} · ${_flSize(item.file.size)}`;
  const line = document.createElement("div");
  line.className = "names-line";
  const input = document.createElement("input");
  input.type = "text";
  input.className = "names-input";
  input.value = stem;
  input.autocomplete = "off";
  input.setAttribute("aria-label", `Name for ${item.prefix}${item.name}`);
  input.addEventListener("focus", () => input.select()); // typing replaces the suggested name
  input.addEventListener("input", () => _flNameCheck(row));
  const suffix = document.createElement("span");
  suffix.className = "names-ext";
  suffix.textContent = ext;
  const remove = document.createElement("button");
  remove.type = "button";
  remove.className = "fl-link-button";
  remove.textContent = "Remove";
  remove.addEventListener("click", () => {
    group.rows.splice(group.rows.indexOf(row), 1);
    if (row.url) URL.revokeObjectURL(row.url);
    li.remove();
    if (_flNameRows().length) _flNamesCount();
    else _flNamesClose();
  });
  line.append(input, suffix, remove);
  const error = document.createElement("span");
  error.className = "names-error";
  li.append(from, line, error);
  row.input = input;
  row.error = error;
  _flNameCheck(row); // a name from the device may already be one the drive can't take
  return row;
}

function _flNameRows() {
  return _flNameGroups.flatMap((group) => group.rows);
}

// Shows what is wrong with a row's name, and returns true when nothing is.
function _flNameCheck(row) {
  const message = flPrefixError(row.item.prefix) || flNameError(flTypedName(row.input.value, row.item.name));
  row.error.textContent = message;
  row.input.setAttribute("aria-invalid", String(!!message));
  return !message;
}

function _flNamesCount() {
  const count = _flNameRows().length;
  document.getElementById("names-save").textContent = `⬆️ Upload ${count} file${count === 1 ? "" : "s"}`;
}

// Forgets everything in the dialog and closes it.
function _flNamesClose() {
  _flNameRows().forEach((row) => row.url && URL.revokeObjectURL(row.url));
  _flNameGroups = [];
  document.getElementById("names-list").replaceChildren();
  const dialog = document.getElementById("names-dialog");
  if (dialog.open) dialog.close();
}

// Cancel or Esc. A photo or a typed name would be lost, so those are asked about first.
function _flNamesCancel() {
  const worthKeeping = _flNameRows().some((row) => row.item.preview || row.input.value !== flSplitName(row.item.name).stem);
  if (!worthKeeping || window.confirm(_FL_NAMES_DISCARD)) _flNamesClose();
}

function _flNamesSave() {
  const bad = _flNameRows().filter((row) => !_flNameCheck(row));
  if (bad.length) {
    bad[0].input.focus();
    return;
  }
  const chosen = _flNameGroups.map((group) => ({
    commit: group.commit,
    kept: group.rows.map((row) => ({ item: row.item, name: flTypedName(row.input.value, row.item.name) })),
  }));
  _flNamesClose();
  for (const { commit, kept } of chosen) if (kept.length) commit(kept);
}

document.addEventListener("DOMContentLoaded", () => {
  const dialog = document.getElementById("names-dialog");
  if (!dialog) return; // not the Files page
  document.getElementById("names-form").addEventListener("submit", (e) => {
    e.preventDefault(); // Enter in a name box uploads
    _flNamesSave();
  });
  document.getElementById("names-cancel").addEventListener("click", _flNamesCancel);
  dialog.addEventListener("cancel", (e) => {
    e.preventDefault();
    _flNamesCancel();
  });
  // Some browsers close on a second Esc whatever the page says; don't keep the files around then.
  dialog.addEventListener("close", () => {
    if (!dialog.open) _flNamesClose();
  });
  // A file dropped on the dialog would otherwise open in the browser and leave the page.
  for (const type of ["dragover", "drop"]) dialog.addEventListener(type, (e) => e.preventDefault());
});
