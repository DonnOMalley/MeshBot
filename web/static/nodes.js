"use strict";

// Page init for /nodes
document.addEventListener("DOMContentLoaded", async () => {
  await fetchFavorites();
  fetchNodes();
  setInterval(refreshAll, REFRESH_INTERVAL_MS);
  updateSortIndicators();
});

// Mesh admin: removes one node from the bot's node list and the radio's NodeDB.
const _MESH_WRITE_HEADER = "X-MeshBot-Mesh";

async function purgeNode(nodeId) {
  const node = _lastNodes.find((n) => n.node_id === nodeId);
  const name = node ? node.long_name || node.short_name || nodeId : nodeId;
  if (!confirm(`Purge ${name} (${nodeId})?\n\nIt is removed from the node list and the bot's radio. It comes back if it is heard on the mesh again.`)) return;
  try {
    const res = await fetch(`/api/mesh-admin/nodes/${encodeURIComponent(nodeId)}/purge`, {
      method: "POST",
      headers: { [_MESH_WRITE_HEADER]: "1" }
    });
    const body = await res.json().catch(() => ({}));
    if (!res.ok) {
      alert(body.error || `Purge failed (${res.status}).`);
      if (body.auth_required) location.reload();
      return;
    }
    if (body.radio && body.radio !== "removed") alert(`Removed from the node list, but the radio could not remove it: ${body.radio}`);
    fetchNodes();
  } catch (_) {
    alert("Network error — the node was not purged.");
  }
}
