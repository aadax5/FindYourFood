import type { ComboRequest, ComboResponse, Coordinates, DemoArea, WalkingRoute } from "../types/combos";

const baseUrl = (import.meta.env.VITE_API_BASE_URL || "/api/v1").replace(/\/$/, "");

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(baseUrl + path, options);
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(typeof error.detail === "string" ? error.detail : "BudgetBite couldn’t load this request.");
  }
  return response.json() as Promise<T>;
}

export function getDemoAreas(signal?: AbortSignal) {
  return request<DemoArea[]>("/demo/areas", { signal });
}

export function getWalkingRoute(stops: Coordinates[], signal: AbortSignal) {
  return request<WalkingRoute>("/routes/walking", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ stops }), signal,
  });
}

export function generateCombos(body: ComboRequest) {
  return request<ComboResponse>("/combos/generate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}
