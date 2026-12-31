// Saves a user's home folder from the Drive admin page.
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
