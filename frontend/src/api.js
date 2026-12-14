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

export async function fetchAssessments() {
  const response = await fetch("/api/assessments");
  return readJson(response, "Could not load risk assessments.");
}

export async function createAssessment(payload = {}) {
  const response = await fetch("/api/assessments", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return readJson(response, "Could not create that risk assessment.");
}

export async function updateAssessment(id, payload) {
  const response = await fetch(`/api/assessments/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return readJson(response, "Could not update that risk assessment.");
}

export async function deleteAssessment(id) {
  const response = await fetch(`/api/assessments/${id}`, { method: "DELETE" });
  if (response.status === 204) return null;
  return readJson(response, "Could not delete that risk assessment.");
}

export async function fetchMatrixLevels(id) {
  const response = await fetch(`/api/matrices/${id}/levels`);
  return readJson(response, "Could not load that risk matrix.");
}

export async function fetchRiskRecords(assessmentId) {
  const response = await fetch(`/api/assessments/${assessmentId}/risk-records`);
  return readJson(response, "Could not load risk records.");
}

export async function createRiskRecord(assessmentId, payload = {}) {
  const response = await fetch(`/api/assessments/${assessmentId}/risk-records`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return readJson(response, "Could not create that risk record.");
}

export async function updateRiskRecord(id, payload) {
  const response = await fetch(`/api/risk-records/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return readJson(response, "Could not save that risk record.");
}

export async function fetchMatrices() {
  const response = await fetch("/api/matrices");
  return readJson(response, "Could not load saved risk matrices.");
}

export async function saveMatrix(name) {
  const response = await fetch("/api/matrices", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name }),
  });
  return readJson(response, "Could not save that risk matrix.");
}

export async function loadSavedMatrix(id) {
  const response = await fetch(`/api/matrices/${id}/load`, { method: "POST" });
  return readJson(response, "Could not load that risk matrix.");
}

export async function fetchScoreGroup(score, detectabilityId) {
  const params = new URLSearchParams({
    score: String(score),
    detectability_id: String(detectabilityId),
  });
  const response = await fetch(`/api/score-groups?${params}`);
  return readJson(response, "Could not load that score group.");
}
