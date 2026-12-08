function errorMessage(data, fallback) {
  const detail = data.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const messages = detail.map((item) => item.msg).filter(Boolean);
    if (messages.length > 0) return messages.join(" ");
  }
  return fallback;
}

async function readJson(response, fallback) {
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(errorMessage(data, fallback));
  }
  return data;
}

export async function fetchHealth() {
  const response = await fetch("/api/health");
  return readJson(response, "The risk matrix service is unavailable.");
}

export async function fetchState() {
  const response = await fetch("/api/state");
  return readJson(response, "Could not load the risk matrix.");
}

export async function createLevel(payload) {
  const response = await fetch("/api/levels", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return readJson(response, "Could not add that level.");
}

export async function updateLevel(id, payload) {
  const response = await fetch(`/api/levels/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return readJson(response, "Could not update that level.");
}

export async function deleteLevel(id) {
  const response = await fetch(`/api/levels/${id}`, { method: "DELETE" });
  return readJson(response, "Could not delete that level.");
}

export async function computeMatrix() {
  const response = await fetch("/api/compute", { method: "POST" });
  return readJson(response, "Could not compute the matrix.");
}

export async function loadSample() {
  const response = await fetch("/api/sample", { method: "POST" });
  return readJson(response, "Could not load the sample scale.");
}

export async function fetchRiskDetail(id) {
  const response = await fetch(`/api/risks/${id}`);
  return readJson(response, "Could not load that risk record.");
}

export async function fetchScoreGroup(score, detectabilityId) {
  const params = new URLSearchParams({
    score: String(score),
    detectability_id: String(detectabilityId),
  });
  const response = await fetch(`/api/score-groups?${params}`);
  return readJson(response, "Could not load that score group.");
}
