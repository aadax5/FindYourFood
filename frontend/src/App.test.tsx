import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import App from "./App";
import type { ComboRequest, ComboResponse } from "./types/combos";

const location = { latitude: 20.2961, longitude: 85.8245 };
const preset = { ...location, id: "bhubaneswar", name: "Bhubaneswar, Odisha" };

function mockApi(
  source: "live" | "demo" = "demo",
  prices = [14300, 13000],
  { cluster = false, walking = true } = {},
) {
  const fetcher = vi.fn(async (url: string, options?: RequestInit) => {
    if (url.endsWith("/demo/areas")) return Response.json([preset]);
    if (url.endsWith("/maps/bhubaneswar.json")) return Response.json({ type: "FeatureCollection", features: [], labels: [] });
    const body = JSON.parse(String(options?.body)) as ComboRequest;
    const restaurants = [{
      id: "r1", name: "Sample Lunch Room", distance_m: 220, source_url: null,
      latitude: 20.3, longitude: 85.82, address: null,
    }];
    const response: ComboResponse = {
      source_mode: source,
      notice: source === "demo" ? "Showing demo data." : "Restaurant data: IndiaRestros.",
      demo_area: source === "demo" ? preset : null,
      restaurants: [...restaurants, { ...restaurants[0], id: "r2", name: "Sample Empty Diner", longitude: cluster ? 85.82 : 85.83 }],
      search_location: location, lowest_prices_paise: { r1: 2000 },
      empty_reason: null,
      walking_routes_enabled: walking,
      results: prices.map((price, index) => ({
        id: String(index), source_mode: source, total_paise: price, remaining_paise: 15000 - price,
        restaurant_count: 1, restaurants, is_complete: true, missing_categories: [],
        items: body.categories.map((category, itemIndex) => ({
          id: category, category, restaurant_id: "r1", name: category,
          price_paise: itemIndex === 0 ? price - (body.categories.length - 1) * 2000 : 2000,
          menu_updated_at: null,
        })),
      })),
      partial_results: [],
      orderings: {
        best_balanced: prices.map((_, index) => String(index)),
        cheapest: prices.map((_, index) => index).sort((a, b) => prices[a] - prices[b]).map(String),
      },
      partial_orderings: {},
    };
    return Response.json(response);
  });
  vi.stubGlobal("fetch", fetcher);
  return fetcher;
}

beforeEach(() => {
  vi.stubGlobal("navigator", {
    ...navigator,
    geolocation: {
      getCurrentPosition: vi.fn((_success, failure) => failure({ code: 1 })),
    },
  });
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("inspects a mapped restaurant without a priced menu and restores all ranked combos", async () => {
  mockApi();
  const user = userEvent.setup();
  render(<App />);
  await user.click(screen.getByRole("button", { name: "Try Demo" }));
  const pin = await screen.findByRole("button", { name: "Sample Empty Diner" });
  fireEvent.mouseOver(pin);
  expect(await screen.findByRole("tooltip")).toBeTruthy();
  pin.focus();
  await user.keyboard("{Enter}");
  const sidebar = within(screen.getByRole("complementary", { name: "Restaurant and combo details" }));
  expect(sidebar.getByText(/No confirmed prices/)).toBeTruthy();
  expect(sidebar.queryAllByRole("article")).toHaveLength(0);
  await user.click(sidebar.getByRole("button", { name: /All restaurants/ }));
  expect(sidebar.getAllByRole("article")).toHaveLength(2);
});

it("tabs to a cluster, opens it with Space and Enter, and restores focus on Escape", async () => {
  mockApi("demo", undefined, { cluster: true });
  const user = userEvent.setup();
  render(<App />);
  await user.click(screen.getByRole("button", { name: "Try Demo" }));
  const cluster = await screen.findByRole("button", { name: "2 nearby restaurants" });
  screen.getByLabelText("Nearby restaurant locations").focus();
  await user.tab();
  expect(document.activeElement).toBe(cluster);
  await user.keyboard(" ");
  expect(cluster.getAttribute("aria-expanded")).toBe("true");
  expect(document.activeElement).toBe(screen.getByRole("button", { name: "Sample Lunch Room" }));
  await user.keyboard("{Escape}");
  expect(cluster.getAttribute("aria-expanded")).toBe("false");
  expect(document.activeElement).toBe(cluster);
  await user.keyboard("{Enter}");
  await user.tab();
  expect(document.activeElement).toBe(screen.getByRole("button", { name: "Sample Empty Diner" }));
  await user.keyboard("{Enter}");
  const sidebar = within(screen.getByRole("complementary", { name: "Restaurant and combo details" }));
  expect(sidebar.getByText(/No confirmed prices/)).toBeTruthy();
  expect(document.activeElement).toBe(screen.getByRole("button", { name: "2 nearby restaurants" }));
});

it("keeps the budget for an explicit retry when the host returns a wake-up page", async () => {
  const realFetch = mockApi("demo", undefined, { walking: false }).getMockImplementation()!;
  const posted: ComboRequest[] = [];
  vi.stubGlobal("fetch", vi.fn((url: string, options?: RequestInit) => {
    if (url.endsWith("/generate")) {
      posted.push(JSON.parse(String(options?.body)));
      if (posted.length === 1) return Promise.resolve(new Response("<html>Starting</html>", { status: 503 }));
    }
    return realFetch(url, options);
  }));
  const user = userEvent.setup();
  render(<App />);
  const budget = screen.getByRole("textbox", { name: "Your budget in rupees" });
  await user.clear(budget);
  await user.type(budget, "175");
  await user.click(screen.getByRole("button", { name: "Try Demo" }));
  expect((await screen.findByRole("alert")).textContent).toContain("waking up");
  expect(posted).toHaveLength(1);
  await user.click(screen.getByRole("button", { name: "Retry search" }));
  expect(await screen.findByText("Demo data")).toBeTruthy();
  expect(posted).toHaveLength(2);
  expect(posted[1]).toEqual(posted[0]);
  expect(posted[1].budget_inr).toBe("175");
  expect(screen.getByText("Walking directions are disabled on this deployment.")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Show walking route" })).toBeNull();
});

it("offers a separate retry if preset locations fail to load", async () => {
  const fetcher = mockApi();
  fetcher.mockRejectedValueOnce(new TypeError("Network unavailable"));
  const user = userEvent.setup();
  render(<App />);
  expect((await screen.findByRole("alert")).textContent).toContain("couldn’t reach the server");
  await user.click(screen.getByRole("button", { name: "Retry preset locations" }));
  expect(await screen.findByRole("option", { name: /Bhubaneswar/ })).toBeTruthy();
  expect(screen.queryByRole("alert")).toBeNull();
});

it("runs the demo without GPS and reorders the same results by price", async () => {
  const fetcher = mockApi();
  const user = userEvent.setup();
  render(<App />);
  await user.click(screen.getByRole("button", { name: "Try Demo" }));
  expect(await screen.findByText("Demo data")).toBeTruthy();
  expect(navigator.geolocation.getCurrentPosition).not.toHaveBeenCalled();
  const body = JSON.parse(String(fetcher.mock.calls.find(([url]) => url.endsWith("/generate"))?.[1]?.body));
  expect(body).toMatchObject({ source_mode: "demo", budget_inr: "150", location });
  expect(within(screen.getAllByRole("article")[0]).getByText("₹7 left")).toBeTruthy();
  await user.selectOptions(screen.getByLabelText("Sort by"), "cheapest");
  const first = within(screen.getAllByRole("article")[0]);
  expect(first.getByText("₹130")).toBeTruthy();
  expect(first.getByText("₹20 left")).toBeTruthy();
});

it("allows manual coordinates after denial and reflects category and stop edits", async () => {
  const fetcher = mockApi("live");
  const user = userEvent.setup();
  render(<App />);
  await user.click(screen.getByRole("button", { name: "Use my location" }));
  expect(await screen.findByText(/permission was denied/)).toBeTruthy();
  await user.selectOptions(screen.getByLabelText("Search location"), "manual");
  await user.type(screen.getByLabelText("Latitude"), "20.3");
  await user.type(screen.getByLabelText("Longitude"), "85.8");
  await user.click(screen.getByRole("button", { name: "Remove Dessert" }));
  screen.getByRole("button", { name: /Reorder Drink/ }).focus();
  await user.keyboard("{ArrowUp}");
  await user.selectOptions(screen.getByLabelText("Category to add"), "snack");
  await user.click(screen.getByText("Search options"));
  await user.selectOptions(screen.getByLabelText("Maximum stops"), "1");
  await user.selectOptions(screen.getByLabelText("Data source"), "live");
  await user.click(screen.getByRole("button", { name: "Generate combos" }));
  expect(await screen.findByText("Live provider data")).toBeTruthy();
  const body = JSON.parse(String(fetcher.mock.calls.find(([url]) => url.endsWith("/generate"))?.[1]?.body));
  expect(body).toMatchObject({
    source_mode: "live", location: { latitude: 20.3, longitude: 85.8 },
    categories: ["drink", "main_course", "snack"], max_restaurants: 1,
  });
});

it("reveals five more ranked combos at a time and resets on sorting or searching", async () => {
  const fetcher = mockApi("demo", Array.from({ length: 12 }, (_, index) => 14300 - 100 * index));
  const user = userEvent.setup();
  render(<App />);
  await user.click(screen.getByRole("button", { name: "Try Demo" }));
  expect(await screen.findAllByRole("article")).toHaveLength(5);
  await user.click(screen.getByRole("button", { name: "See 5 more" }));
  expect(screen.getAllByRole("article")).toHaveLength(10);
  await user.click(screen.getByRole("button", { name: "See 2 more" }));
  expect(screen.getAllByRole("article")).toHaveLength(12);
  expect(screen.queryByRole("button", { name: /See .* more/ })).toBeNull();
  await user.selectOptions(screen.getByLabelText("Sort by"), "cheapest");
  expect(screen.getAllByRole("article")).toHaveLength(5);
  expect(within(screen.getAllByRole("article")[0]).getByText("₹132")).toBeTruthy();
  await user.click(screen.getByRole("button", { name: "See 5 more" }));
  expect(fetcher.mock.calls.filter(([url]) => url.endsWith("/generate"))).toHaveLength(1);
  await user.click(screen.getByRole("button", { name: "Generate combos" }));
  expect(await screen.findAllByRole("article")).toHaveLength(5);
});

it("commits a touch drag on release and preserves the previous order on cancellation", async () => {
  const fetcher = mockApi();
  const user = userEvent.setup();
  render(<App />);
  const handle = screen.getByRole("button", { name: /Reorder Main course/ });
  const row = within(screen.getByRole("group", { name: "Meal categories" })).getAllByRole("listitem")[0];
  vi.spyOn(row, "getBoundingClientRect").mockReturnValue(new DOMRect(0, 100, 240, 44));
  Object.defineProperty(handle, "setPointerCapture", { value: vi.fn() });
  const touch = { isPrimary: true, pointerType: "touch", pointerId: 2, button: 0 };
  fireEvent.pointerDown(handle, { ...touch, clientY: 122 });
  fireEvent.pointerMove(handle, { ...touch, clientY: 211 });
  fireEvent.pointerCancel(handle, touch);
  expect(handle.getAttribute("aria-label")).toContain("position 1");
  fireEvent.pointerDown(handle, { ...touch, clientY: 122 });
  fireEvent.pointerMove(handle, { ...touch, clientY: 211 });
  fireEvent.pointerUp(handle, { ...touch, clientY: 211 });
  expect(handle.getAttribute("aria-label")).toContain("position 3");
  await user.click(screen.getByRole("button", { name: "Try Demo" }));
  const call = fetcher.mock.calls.find(([url]) => url.endsWith("/generate"));
  expect(JSON.parse(String(call?.[1]?.body)).categories).toEqual(["dessert", "drink", "main_course"]);
});
