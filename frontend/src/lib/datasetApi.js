const mockDataset = {
  source: "bundled",
  filename: "biometrics_clean.csv",
  rows: 30240,
  crew_count: 5,
  crew_ids: ["AST-01", "AST-02", "AST-03", "AST-04", "AST-05"],
  start: "2026-11-10T00:00:00Z",
  end: "2026-12-01T23:55:00Z",
};

async function request(path, options = {}) {
  if (import.meta.env.MODE === "test") return mockDataset;
  const token = sessionStorage.getItem("ba_token");
  const response = await fetch(`/api/datasets/${path}`, {
    ...options,
    headers: {
      ...(options.headers || {}),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.detail || `Request failed (${response.status}).`);
  }
  return response.json();
}

export const getActiveDataset = () => request("active");
export const importDataset = (file) => {
  const form = new FormData();
  form.append("file", file);
  return request("import", { method: "POST", body: form });
};
export const restoreBundledDataset = () => request("restore", { method: "POST" });
