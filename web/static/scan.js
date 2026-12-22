// ── Files page — camera capture: take a photo, or scan several pages into one PDF ──
// Everything happens in the browser: pages are shrunk to JPEG with a canvas and wrapped in a
// plain PDF written here (no libraries), then handed to the normal Files upload queue.

const SCAN_MAX_SIDE_PX = 2200; // longest side of a scanned page after shrinking
const SCAN_JPEG_QUALITY = 0.8;
const SCAN_PAGE_LONG_PT = 792; // PDF page: longest side in points (11 in), shape follows the photo
const SCAN_DEFAULT_PREFIX = "Scan";
const SCAN_PDF_TYPE = "application/pdf";

// Builds a PDF whose pages are the given JPEGs: [{bytes: Uint8Array, width, height}].
function scanBuildPdf(pages) {
  const enc = new TextEncoder();
  const parts = [];
  const offsets = []; // byte offset of object n+1
  let length = 0;
  const push = (chunk) => {
    const data = typeof chunk === "string" ? enc.encode(chunk) : chunk;
    parts.push(data);
    length += data.length;
  };
  const begin = (n) => {
    offsets[n - 1] = length;
    push(`${n} 0 obj\n`);
  };
  // Objects: 1 catalog, 2 page tree, then per page: image, content, page.
  const pageIds = pages.map((_, i) => 5 + i * 3);
  push("%PDF-1.4\n");
  begin(1);
  push("<< /Type /Catalog /Pages 2 0 R >>\nendobj\n");
  begin(2);
  push(`<< /Type /Pages /Count ${pages.length} /Kids [${pageIds.map((id) => `${id} 0 R`).join(" ")}] >>\nendobj\n`);
  pages.forEach((page, i) => {
    const image = 3 + i * 3;
    const content = image + 1;
    const long = Math.max(page.width, page.height);
    const w = +((page.width * SCAN_PAGE_LONG_PT) / long).toFixed(2);
    const h = +((page.height * SCAN_PAGE_LONG_PT) / long).toFixed(2);
    begin(image);
    push(`<< /Type /XObject /Subtype /Image /Width ${page.width} /Height ${page.height} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${page.bytes.length} >>\nstream\n`);
    push(page.bytes);
    push("\nendstream\nendobj\n");
    const draw = `q ${w} 0 0 ${h} 0 0 cm /Im0 Do Q`;
    begin(content);
    push(`<< /Length ${draw.length} >>\nstream\n${draw}\nendstream\nendobj\n`);
    begin(content + 1);
    push(`<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${w} ${h}] /Resources << /XObject << /Im0 ${image} 0 R >> >> /Contents ${content} 0 R >>\nendobj\n`);
  });
  const count = offsets.length + 1;
  const xref = length;
  push(`xref\n0 ${count}\n0000000000 65535 f \n`);
  for (const off of offsets) push(`${String(off).padStart(10, "0")} 00000 n \n`);
  push(`trailer\n<< /Size ${count} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`);
  return new Blob(parts, { type: SCAN_PDF_TYPE });
}

// Shrinks a photo to a JPEG page. The browser applies the camera's rotation when it draws the image.
async function scanToJpegPage(file) {
  const bitmap = await createImageBitmap(file);
  const scale = Math.min(1, SCAN_MAX_SIDE_PX / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(bitmap.width * scale));
  canvas.height = Math.max(1, Math.round(bitmap.height * scale));
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = "#fff"; // JPEG has no transparency
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  if (bitmap.close) bitmap.close();
  const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", SCAN_JPEG_QUALITY));
  if (!blob) throw new Error("This browser couldn't prepare the photo.");
  return { bytes: new Uint8Array(await blob.arrayBuffer()), width: canvas.width, height: canvas.height, preview: URL.createObjectURL(blob) };
}

function scanDefaultName() {
  const d = new Date();
  const p = (n) => String(n).padStart(2, "0");
  return `${SCAN_DEFAULT_PREFIX} ${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}${p(d.getMinutes())}`;
}

function scanPdfFileName(typed) {
  const base = typed.trim().replace(/\.pdf$/i, "").trim() || scanDefaultName();
  return base + ".pdf";
}

// ── Page wiring (only when the Files page is showing) ──
let _scanPages = [];
let _scanSession = 0; // bumped on every reset so a slow photo finishing later is dropped
let _scanBusy = false;

function _scanRender() {
  const list = document.getElementById("scan-pages");
  list.replaceChildren();
  _scanPages.forEach((page, i) => {
    const li = document.createElement("li");
    li.className = "scan-page";
    const img = document.createElement("img");
    img.src = page.preview;
    img.alt = `Page ${i + 1}`;
    const label = document.createElement("span");
    label.textContent = `Page ${i + 1}`;
    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "fl-link-button";
    remove.textContent = "Remove";
    remove.addEventListener("click", () => {
      URL.revokeObjectURL(page.preview);
      _scanPages.splice(i, 1);
      _scanRender();
    });
    li.append(img, label, remove);
    list.append(li);
  });
  document.getElementById("scan-save").disabled = !_scanPages.length || _scanBusy;
  for (const id of ["scan-camera", "scan-gallery"]) document.getElementById(id).disabled = _scanBusy;
  document.getElementById("scan-count").textContent = _scanPages.length
    ? `${_scanPages.length} page${_scanPages.length === 1 ? "" : "s"}`
    : "No pages yet";
}

function _scanReset() {
  _scanSession++;
  _scanBusy = false;
  _scanPages.forEach((p) => URL.revokeObjectURL(p.preview));
  _scanPages = [];
  document.getElementById("scan-name").value = scanDefaultName();
  document.getElementById("scan-status").textContent = "";
  _scanRender();
}

async function _scanAddFiles(input) {
  const status = document.getElementById("scan-status");
  const session = _scanSession;
  const files = [...input.files];
  input.value = "";
  _scanBusy = true;
  status.textContent = "Preparing…";
  _scanRender();
  let failure = "";
  for (const file of files) {
    try {
      const page = await scanToJpegPage(file);
      if (session !== _scanSession) {
        URL.revokeObjectURL(page.preview); // the dialog was reset meanwhile
        return;
      }
      _scanPages.push(page);
    } catch (err) {
      failure = `“${file.name}” couldn't be used: ${err.message}`;
    }
  }
  if (session !== _scanSession) return;
  _scanBusy = false;
  status.textContent = failure;
  _scanRender();
}

async function _scanSave(dialog) {
  const status = document.getElementById("scan-status");
  const name = scanPdfFileName(document.getElementById("scan-name").value);
  const error = flNameError(name);
  if (error) {
    status.textContent = error; // the pages stay, so the name can be corrected
  } else {
    status.textContent = "Building PDF…";
    const blob = scanBuildPdf(_scanPages);
    _flAddUpload(new File([blob], name, { type: SCAN_PDF_TYPE }), _flPath, name); // already named in this dialog
    _scanReset();
    dialog.close();
  }
}

document.addEventListener("DOMContentLoaded", () => {
  const dialog = document.getElementById("scan-dialog");
  if (!dialog) return; // not the Files page
  const photo = document.getElementById("fl-photo-input");
  document.getElementById("fl-photo").addEventListener("click", () => photo.click());
  photo.addEventListener("change", () => {
    _flQueueUploads([...photo.files], true);
    photo.value = "";
  });
  document.getElementById("fl-scan").addEventListener("click", () => {
    _scanReset();
    dialog.showModal();
  });
  const camera = document.getElementById("scan-camera-input");
  const gallery = document.getElementById("scan-gallery-input");
  document.getElementById("scan-camera").addEventListener("click", () => camera.click());
  document.getElementById("scan-gallery").addEventListener("click", () => gallery.click());
  camera.addEventListener("change", () => _scanAddFiles(camera));
  gallery.addEventListener("change", () => _scanAddFiles(gallery));
  const scanName = document.getElementById("scan-name");
  scanName.addEventListener("focus", () => scanName.select()); // typing replaces the suggested name
  document.getElementById("scan-save").addEventListener("click", () => _scanSave(dialog));
  document.getElementById("scan-cancel").addEventListener("click", () => {
    _scanReset();
    dialog.close();
  });
});
