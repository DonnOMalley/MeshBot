// Shows a result in a row's status line. `kind` is 'status-ok', 'status-err' or,
// for a message that is neither, 'cl-muted'.
function setStatus(status, text, kind = 'cl-muted') {
  status.textContent = text;
  status.className = kind;
}

// Sends a Drive admin change. Returns the server's reply when it is accepted;
// otherwise shows why in `status` and returns null.
async function adminPost(path, body, status) {
  let accepted = null;
  try {
    const response = await fetch(path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-MeshBot-Files': '1' },
      body: JSON.stringify(body),
    });
    const reply = await response.json();
    if (response.ok) accepted = reply;
    else setStatus(status, reply.error, 'status-err');
  } catch (error) {
    setStatus(status, 'Could not reach the server.', 'status-err');
  }
  return accepted;
}

// Picks and saves a user's home folder on the Drive admin page.
document.querySelectorAll('.da-user').forEach((form) => {
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const status = form.querySelector('[role="status"]');
    setStatus(status, 'Saving…');
    const reply = await adminPost(
      '/drive/admin/home', { subject: form.dataset.subject, home: form.elements.home.value }, status);
    if (reply) {
      form.elements.home.value = reply.home;
      setStatus(status, 'Saved', 'status-ok');
    }
  });
});

// Removes an inactive user. The server checks Pocket ID again before it does.
document.querySelectorAll('.da-remove').forEach((button) => {
  button.addEventListener('click', async () => {
    const form = button.closest('form');
    const status = form.querySelector('[role="status"]');
    if (!window.confirm('Remove ' + button.dataset.name + ' from the Drive? Their files stay.')) return;
    setStatus(status, 'Removing…');
    const reply = await adminPost('/drive/admin/remove', { subject: form.dataset.subject }, status);
    if (reply) form.remove();
  });
});

// The folder picker. It starts at the top of the Drive ("" here, "/" as a home).
const picker = document.getElementById('da-picker');
const pickerList = document.getElementById('da-picker-list');
const pickerStatus = document.getElementById('da-picker-status');
const pickerUp = document.getElementById('da-picker-up');
const pickerUse = document.getElementById('da-picker-use');
let pickerForm = null;
let pickerPath = '';
let pickerRequest = 0;

function isMusings(path) {
  return path.split('/')[0].toLowerCase() === 'musings';
}

function pickerEntry(entry) {
  const item = document.createElement('li');
  const opens = entry.dir && !isMusings(entry.path);
  const row = document.createElement(opens ? 'button' : 'span');
  row.textContent = (entry.dir ? '📁 ' : '📄 ') + entry.name;
  if (opens) {
    row.type = 'button';
    row.addEventListener('click', () => showFolder(entry.path));
  } else {
    row.className = 'cl-muted';
  }
  item.appendChild(row);
  return item;
}

async function showFolder(path) {
  const request = ++pickerRequest;
  pickerUse.disabled = true;
  setStatus(pickerStatus, 'Loading…');
  let listing = null;
  let error = 'Could not reach the server.';
  try {
    const response = await fetch('/api/files?path=' + encodeURIComponent(path));
    const reply = await response.json();
    if (response.ok) listing = reply;
    else error = reply.error;
  } catch (_) {
    // The default error stands.
  }
  if (request !== pickerRequest) return; // another folder was opened since
  pickerPath = listing ? listing.path : path;
  document.getElementById('da-picker-path').textContent = '/' + pickerPath;
  pickerList.replaceChildren(...(listing ? listing.entries.map(pickerEntry) : []));
  pickerUp.disabled = !pickerPath;
  const rootRefused = !pickerPath && !pickerForm.dataset.admin;
  pickerUse.disabled = !listing || rootRefused;
  const problem = !listing ? error : rootRefused ? picker.dataset.rootError : '';
  setStatus(pickerStatus, problem, 'status-err');
}

document.querySelectorAll('.da-choose').forEach((button) => {
  button.addEventListener('click', () => {
    pickerForm = button.closest('form');
    picker.showModal();
    showFolder('');
  });
});
pickerUp.addEventListener('click', () => showFolder(pickerPath.split('/').slice(0, -1).join('/')));
pickerUse.addEventListener('click', () => {
  pickerForm.elements.home.value = pickerPath || '/';
  setStatus(pickerForm.querySelector('[role="status"]'), 'Not saved yet');
  picker.close();
});
document.getElementById('da-picker-cancel').addEventListener('click', () => picker.close());
