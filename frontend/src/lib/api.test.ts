import { afterEach, expect, it, vi } from "vitest";
import { getDemoAreas } from "./api";

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

it("bounds the waiting time without automatically resending a request", async () => {
  vi.useFakeTimers();
  const fetcher = vi.fn((_url: string, options: RequestInit) => new Promise((_resolve, reject) => {
    options.signal!.addEventListener("abort", () => reject(options.signal!.reason), { once: true });
  }));
  vi.stubGlobal("fetch", fetcher);
  const assertion = expect(getDemoAreas()).rejects.toThrow(/took too long.*waking up/i);
  await vi.advanceTimersByTimeAsync(75_000);
  await assertion;
  expect(fetcher).toHaveBeenCalledTimes(1);
  expect(fetcher.mock.calls[0][1].signal?.aborted).toBe(true);
});

it("reports the server's rate-limit wait time", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json({ detail: "Too many requests." }, {
    status: 429, headers: { "Retry-After": "12" },
  })));
  await expect(getDemoAreas()).rejects.toThrow("Too many requests. Retry in 12s.");
});
