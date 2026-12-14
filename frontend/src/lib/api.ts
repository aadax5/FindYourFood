import type { ComboRequest, ComboResponse, Coordinates, DemoArea, WalkingRoute } from "../types/combos";

const baseUrl = (import.meta.env.VITE_API_BASE_URL || "/api/v1").replace(/\/$/, "");
const requestTimeout = 75_000;

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const controller = new AbortController();
  const caller = options?.signal;
  const cancel = () => controller.abort(caller?.reason);
  if (caller?.aborted) cancel();
  caller?.addEventListener("abort", cancel, { once: true });
  const timeout = window.setTimeout(() => {
    controller.abort(new Error("BudgetBite took too long to respond. The server may be waking up. Try again."));
  }, requestTimeout);

  try {
    const response = await fetch(baseUrl + path, { ...options, signal: controller.signal });
    const json = response.headers.get("Content-Type")?.toLowerCase().includes("json");
    if (!json && (response.status >= 500 || response.ok)) {
      throw new Error("BudgetBite’s server may still be waking up. Wait a moment and try again.");
    }
    if (!response.ok) {
      const error = json ? await response.json().catch(() => ({})) : {};
      const detail = typeof error?.detail === "string" ? error.detail : "BudgetBite couldn’t load this request.";
      const seconds = response.headers.get("Retry-After");
      throw new Error(seconds && /^\d+$/.test(seconds) ? `${detail} Retry in ${seconds}s.` : detail);
    }
    return await response.json() as T;
  } catch (problem) {
    if (controller.signal.aborted) throw controller.signal.reason;
    if (problem instanceof TypeError) {
      throw new Error("BudgetBite couldn’t reach the server. It may be waking up. Check your connection and try again.");
    }
    throw problem;
  } finally {
    window.clearTimeout(timeout);
    caller?.removeEventListener("abort", cancel);
  }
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

export function generateCombos(body: ComboRequest, signal?: AbortSignal) {
  return request<ComboResponse>("/combos/generate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
}
