// All fetch calls to the FastAPI backend live here. Used by React Query hooks.

async function request(path, options = {}) {
  const resp = await fetch(`/api${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!resp.ok) {
    let detail = resp.statusText;
    try {
      const body = await resp.json();
      detail = body.detail || detail;
    } catch {
      // non-JSON error body
    }
    const err = new Error(detail);
    err.status = resp.status;
    throw err;
  }
  if (resp.status === 204) return null;
  return resp.json();
}

export const getAuthSession = () => request("/auth/session");
export const login = (username, password) =>
  request("/auth/login", {
    method: "POST",
    body: JSON.stringify({ username, password }),
  });
export const logout = () => request("/auth/logout", { method: "POST" });

// --- Health & settings ---
export const getHealth = () => request("/health");
export const getSettings = () => request("/settings");
export const saveSettings = (config) =>
  request("/settings", { method: "POST", body: JSON.stringify(config) });

// --- Stores ---
export const getStores = () => request("/stores");

// --- Meal plan ---
export const getMealplan = () => request("/mealplan");
export const generateMealplan = () =>
  request("/mealplan/generate", { method: "POST" });

// --- Shopping list ---
export const getShoppingList = () => request("/shoppinglist");
export const updateShoppingItem = (itemId, update) =>
  request(`/shoppinglist/${encodeURIComponent(itemId)}`, {
    method: "PUT",
    body: JSON.stringify(update),
  });

// --- Runs / pipeline control ---
export const getRunStatus = () => request("/run/status");
export const startRun = () => request("/run", { method: "POST" });
export const continueRun = () => request("/run/continue", { method: "POST" });
export const cancelRun = () => request("/run/cancel", { method: "POST" });
export const getRuns = (limit = 50) => request(`/runs?limit=${limit}`);
export const getRun = (runId) => request(`/runs/${runId}`);
