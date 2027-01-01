// Picks and saves a user's home folder on the Drive admin page.
document.querySelectorAll('.da-user').forEach((form) => {
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const status = form.querySelector('[role="status"]');
    status.textContent = 'Saving…';
    try {
      const response = await fetch('/drive/admin/home', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-MeshBot-Files': '1' },
        body: JSON.stringify({ subject: form.dataset.subject, home: form.elements.home.value }),
      });
      const reply = await response.json();
      if (response.ok) form.elements.home.value = reply.home;
      status.textContent = response.ok ? 'Saved' : reply.error;
    } catch (error) {
      status.textContent = 'Could not reach the server.';
    }
  });
});

// Removes an inactive user. The server checks Pocket ID again before it does.
document.querySelectorAll('.da-remove').forEach((button) => {
  button.addEventListener('click', async () => {
    const form = button.closest('form');
    const status = form.querySelector('[role="status"]');
    if (!window.confirm('Remove ' + button.dataset.name + ' from the Drive? Their files stay.')) return;
    status.textContent = 'Removing…';
    try {
      const response = await fetch('/drive/admin/remove', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-MeshBot-Files': '1' },
        body: JSON.stringify({ subject: form.dataset.subject }),
      });
      const reply = await response.json();
      if (response.ok) form.remove();
      else status.textContent = reply.error;
    } catch (error) {
      status.textContent = 'Could not reach the server.';
    }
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
  pickerStatus.textContent = 'Loading…';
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
  pickerStatus.textContent = !listing ? error
    : rootRefused ? picker.dataset.rootError : '';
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
  pickerForm.querySelector('[role="status"]').textContent = 'Not saved yet';
  picker.close();
});
document.getElementById('da-picker-cancel').addEventListener('click', () => picker.close());
