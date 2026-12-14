# BudgetBite

> **Build a food combo, for any given price, from nearby places.**

BudgetBite is a location-aware food-combo generator. A user enters a budget, chooses the kinds of food they want, and shares a location. The app searches nearby restaurants and their menus, then recommends combinations that fit the budget — including combinations assembled from more than one restaurant.

The initial audience is students and other budget-conscious users, with **₹100–₹200** as a common example range. The app must accept **any positive budget**, rather than enforcing that range.

> **Project status:** Production Hardening V1 is available in the workspace. The public demo profile uses bundled Bhubaneswar data and streets. Local development can still use IndiaRestros, with limited menu coverage in the sampled area.

See [local development](#local-development) to start the app, then follow the [demo script](docs/demo.md). [PROGRESS.md](PROGRESS.md) records what has been verified.

---

## Table of contents

- [Problem and proposed solution](#problem-and-proposed-solution)
- [Product decisions](#product-decisions)
- [MVP features](#mvp-features)
- [User flow](#user-flow)
- [Architecture](#architecture)
- [Technology stack](#technology-stack)
- [Restaurant and menu data strategy](#restaurant-and-menu-data-strategy)
- [Data model](#data-model)
- [Combo-generation algorithm](#combo-generation-algorithm)
- [Backend API design](#backend-api-design)
- [Frontend requirements](#frontend-requirements)
- [UI and visual design principles](#ui-and-visual-design-principles)
- [Demo requirements](#demo-requirements)
- [Milestones](#milestones)
- [Acceptance criteria](#acceptance-criteria)
- [Local development](#local-development)
- [Public demo configuration](#public-demo-configuration)
- [Testing strategy](#testing-strategy)
- [Limitations and future work](#limitations-and-future-work)
- [Data attribution and references](#data-attribution-and-references)

---

## Problem and proposed solution

Finding a satisfying meal within a fixed budget can involve checking several restaurant menus, comparing individual prices and deciding whether the available items form a complete meal.

BudgetBite reduces that effort by generating food combinations automatically.

**Example:** A user has a budget of ₹150 and asks for a main course, dessert and drink. The best-fitting combination might contain a main course from Restaurant A, dessert from Restaurant B and a drink from Restaurant A. The result shows each item, its restaurant, the item price, the total, the remaining budget and the distance to each restaurant.

BudgetBite is a **recommendation tool**, not a food-delivery or payment platform. A multi-restaurant combo may require separate visits or orders. The interface must make that clear.

## Product decisions

| Decision | Agreed direction |
|---|---|
| Combo scope | Items may come from multiple restaurants. |
| Data strategy | Live restaurant/menu API with a clearly labelled local demo-data fallback. |
| Frontend | React (use TypeScript and Vite for the implementation). |
| Backend | Python + FastAPI. |
| Default combo | Main course → Dessert → Drink. |
| Customisation | Users can add, remove and reorder food categories. |
| Typical budget | ₹100–₹200 is the initial audience example; any positive budget is accepted. |
| Initial geography | Location-based search with a configurable radius; validate one demo neighbourhood first. |
| Accounts and payments | Not required for the MVP. |

### Multi-restaurant behaviour

- A combo can contain items from more than one restaurant.
- The user can set a maximum number of restaurants/stops. The initial default should be **2**, configurable up to **3** for testing.
- Each item must retain its restaurant association.
- Show a grouped breakdown by restaurant, not just a flat list of food items.
- Display each restaurant's distance from the user's location. These are proximity estimates, not walking/driving routes.
- Do not imply that the combo is one order, one bill or deliverable as a single package.
- The MVP does not calculate travel costs, delivery fees, taxes or minimum-order charges unless a provider supplies reliable values. Show these as unknown/excluded rather than silently treating them as zero.

## MVP features

### Core features

- [x] Enter any positive budget in INR.
- [x] Use browser geolocation after explicit user permission.
- [x] Enter or select a location manually when GPS is unavailable or declined.
- [x] Set a search radius (default: 2 km; configurable).
- [x] Search for nearby restaurants and retrieve available menu items/prices.
- [x] Start with Main course → Dessert → Drink selected by default.
- [x] Add, remove and drag supported categories into meal order. Keyboard users can focus a category handle and use the up and down keys.
- [x] Apply dietary preferences (at minimum: vegetarian, non-vegetarian and no preference).
- [x] Generate combinations across multiple restaurants, subject to the maximum-stop setting.
- [x] Never recommend a combination whose known item subtotal exceeds the entered budget.
- [x] Show item price, restaurant name, restaurant distance, combo subtotal and remaining budget.
- [x] Compare Best balanced, Cheapest, Fewest stops and Closest. Each ordering starts with five combos. The button below the list reveals up to five more at a time.
- [x] Clearly distinguish live results from demo/fallback data.
- [x] Provide a one-click **Try Demo** path that does not depend on GPS or a live API.
- [x] Handle missing menus, unknown prices, stale data, empty results, timeouts and rate limits gracefully.

### Out of scope for the first demo

- Food ordering, checkout, payments or delivery tracking.
- User accounts, social features, reviews or saved profiles.
- AI/LLM-based recommendations.
- Guaranteed real-time availability or price verification.
- Combining food items from multiple restaurants into one delivery order.
- Turn-by-turn routing or exact travel-time calculations.

## User flow

1. **Set budget:** Enter an amount, for example ₹150.
2. **Set location:** Allow GPS access or choose a demo/manual location.
3. **Set search options:** Choose radius, dietary preference, maximum restaurant stops and categories.
4. **Discover:** The backend finds nearby restaurants and fetches usable menu data.
5. **Generate:** The combo engine creates valid combinations within budget.
6. **Compare:** The user compares balanced, cheaper, fewer-stop and closer options.
7. **Inspect:** Each combo explains which items come from which restaurants and links to the original restaurant listing where available.
8. **Customise:** The user removes or adds a category and regenerates the results.

If the user asks for all selected categories, a complete result must contain one eligible item from every selected category. Partial combos may be shown only in a separately labelled section when explicitly enabled; they must never be presented as complete combos.

## Architecture

```mermaid
flowchart TD
    U[User] --> FE[React + TypeScript frontend]
    FE -->|REST / JSON| BE[FastAPI backend]
    FE -->|Permission-based coordinates| GEO[Browser Geolocation]
    BE --> SVC[Combo Generation Service]
    BE --> PROVIDER[Restaurant Provider Interface]
    PROVIDER --> LIVE[IndiaRestros API adapter]
    PROVIDER --> DEMO[Local demo-data adapter]
    LIVE --> EXT[External restaurant and menu data]
    DEMO --> DB[(SQLite / JSON fixtures)]
    SVC --> CACHE[(Backend cache)]
    DB --> DEMO
    SVC --> BE
    BE --> FE
```

### Responsibilities

**React frontend**
- Collect budget, location and preferences.
- Request geolocation permission only after the user chooses to use current location.
- Display loading, error, empty, live-data and demo-data states.
- Render combo cards and group items by restaurant.
- Keep user edits to categories and filters in frontend state.

**FastAPI backend**
- Validate requests and normalise all provider responses.
- Communicate with external providers; provider URLs and policies stay out of UI components.
- Cache suitable restaurant/menu responses and apply timeouts/rate-limit handling.
- Run the combo-generation algorithm.
- Return a consistent response regardless of whether data came from the live provider or demo fixtures.

**Provider layer**
- Exposes a small common interface, such as `search_restaurants()` and `get_menu_items()`.
- Includes an IndiaRestros adapter and a local demo-data adapter.
- Allows another provider to be added without changing the combo algorithm or frontend contract.

**Persistence and cache**
- SQLite is sufficient for local demo fixtures, optional cached records and development.
- A small in-memory TTL cache can be used initially; persist only what is useful for repeatable demo behaviour.
- Do not persist a user's precise coordinates by default.

## Technology stack

| Layer | Technology | Purpose |
|---|---|---|
| Frontend | React + TypeScript + Vite | UI, forms, state and results |
| Styling | CSS modules or Tailwind CSS | Responsive interface; choose one and keep it consistent |
| Backend | Python + FastAPI | REST API and application services |
| Validation | Pydantic | Request/response validation |
| Database | SQLite | Demo fixtures and optional cache metadata |
| Data access | SQLAlchemy or lightweight repository functions | Persistence boundary; avoid unnecessary complexity |
| HTTP client | `httpx` | Async provider requests, timeout and error handling |
| Testing | `pytest` + FastAPI TestClient; Vitest/React Testing Library | Unit, API and UI tests |
| Maps | Leaflet, OpenStreetMap and OSRM | Nearby pins, local demo streets, and optional walking routes between selected stops |

Keep the first implementation deliberately small. Do not add authentication, Redis, Docker orchestration or a separate microservice unless implementation needs demonstrate a reason.

## Restaurant and menu data strategy

### Primary integration candidate: IndiaRestros

IndiaRestros currently documents a read-only REST API for Indian restaurant listings, restaurant menus and dish searches. Its documented base URL is:

```text
https://indiarestros.com/api/v1
```

Documented endpoints useful to this project:

| Endpoint | Use in BudgetBite |
|---|---|
| `GET /restaurants?lat={lat}&lon={lon}&radius_m={radius}` | Find restaurants around the user's coordinates. |
| `GET /restaurants/{id}` | Fetch a restaurant's fuller record. |
| `GET /restaurants/{id}/menu` | Fetch sections and menu items for a restaurant. |
| `GET /dishes?lat={lat}&lon={lon}&radius_m={radius}&max_price={budget}` | Search priced dishes around a point, where supported by the dataset. |

The API documentation currently states that the read API is free and keyless, allows up to 120 requests per minute per IP, and has no published uptime SLA. Data is refreshed periodically rather than guaranteed real-time. Restaurant records include location fields and a source URL; menu records can include item name, price, vegetarian status, source and update time. Some restaurants have no menu on file, and prices may have changed since the data was collected.

**This provider is a candidate, not a guarantee.** Before treating it as the primary source, run a small coverage spike for the actual demo neighbourhood. Measure:

- How many nearby restaurants are returned within the chosen radius?
- How many of those restaurants have usable menus?
- How many menu items have a non-null price?
- Are category/section names usable for mapping to Main course, Dessert and Drink?
- Are coordinates, distances, source URLs and update dates present?
- Do the records cover the chosen demo area consistently enough for a repeatable presentation?

If nearby menu coverage is poor, keep the provider adapter but use the local demo dataset for the presentation. Do not scrape Swiggy, Zomato or other consumer apps as an unapproved workaround.

### Provider integration rules

1. Call the provider through the backend adapter, even if the API technically supports browser requests. This gives the app one place for caching, rate limiting, timeouts, data normalisation and fallback behaviour.
2. Send the identifying `User-Agent` requested in the provider's integration guidance.
3. Use the provider's restaurant ID as its external identifier; do not assume restaurant names are unique.
4. Fetch menus only for a bounded set of nearby candidate restaurants to avoid unnecessary requests.
5. Respect provider pagination, cache headers and rate limits. On HTTP 429, respect `Retry-After` and do not hammer the endpoint.
6. Handle `menu: null`, missing sections and null prices. A missing price is not ₹0.
7. Preserve the restaurant URL and menu source/update metadata for attribution and freshness labels.
8. Treat `open_now: null` as **unknown**, not closed or open. Avoid promising live availability.
9. Do not permanently treat cached menu data as current. Refresh according to provider cache headers where available and display known update metadata.

### Hybrid fallback behaviour

Use a source mode in the backend: `live`, `demo` or `auto`.

- **Live:** Use the external provider. Do not silently insert mock menu items into live results.
- **Demo:** Use the curated local dataset only. This mode must work without internet access or GPS.
- **Auto:** Try the live provider first. If the provider is unavailable or the area has insufficient usable menu data, switch to the demo dataset and show a visible banner such as `Showing demo data — sample restaurants and prices`.

For the MVP, do not mix live and mock items in a single combo. Mixing sources can make a result look more trustworthy than it is and makes the total difficult to validate. Return a single source mode per generation response.

### Geolocation and maps

- Use the browser Geolocation API only after the user requests current location and grants permission.
- Provide manual location selection or preset demo areas as a fallback.
- Pass coordinates to the backend for nearby searches; do not store precise user coordinates by default.
- Distances from the provider or calculated from coordinates are proximity estimates. Label them accordingly.
- Laptop results show a pannable map and a ranked combo sidebar. Hover over a pin for distance and available prices. Click it to inspect the restaurant and matching combos. Overlapping pins open a list of nearby restaurants.
- Select a multi-stop combo and choose **Show walking route** to request a street-following route in meal order. FastAPI submits only restaurant coordinates to the FOSSGIS pedestrian router. The demo street layer is bundled locally. Live tiles and walking directions need internet access.
- Do not build production functionality on the public Nominatim service without deliberately reviewing its usage policy, rate limits and caching requirements. A manual demo-area selector is enough for the first demo.

## Data model

The app should normalise external data into its own provider-independent model. External response shapes must not leak into React components or the combo engine.

### `Restaurant`

| Field | Type | Notes |
|---|---|---|
| `id` | string/UUID | Internal primary key. |
| `provider` | string | For example, `indiarestros` or `demo`. |
| `provider_id` | string | External restaurant ID; nullable for hand-authored fixtures. |
| `name` | string | Display name. |
| `address` | string \| null | Human-readable address. |
| `locality`, `city`, `state` | string \| null | Structured location where available. |
| `latitude`, `longitude` | number \| null | Restaurant coordinates. |
| `distance_m` | integer \| null | Distance from the search origin, in metres. |
| `is_open` | boolean \| null | Null means unknown. |
| `source_url` | string \| null | Link to original restaurant record. |
| `data_updated_at` | datetime \| null | Provider's last-known update time. |

### `MenuItem`

| Field | Type | Notes |
|---|---|---|
| `id` | string/UUID | Internal primary key. |
| `restaurant_id` | string/UUID | Foreign key to `Restaurant`. |
| `provider_item_id` | string \| null | External item ID if available. |
| `name` | string | Item name. |
| `description` | string \| null | Optional description. |
| `section` | string \| null | Original provider section/category. |
| `category` | enum/string | Normalised app category, e.g. `main_course`, `dessert`, `drink`, `snack`, `starter`, `other`. |
| `price_paise` | integer \| null | INR price stored as paise to avoid floating-point arithmetic. Null means unknown. |
| `is_vegetarian` | boolean \| null | Null means dietary status is unknown. |
| `source_url` | string \| null | Source for the menu or item. |
| `menu_updated_at` | datetime \| null | Provider's menu update time, if supplied. |
| `observed_at` | datetime | When BudgetBite retrieved the record. |

### `ComboRequest`

| Field | Type | Notes |
|---|---|---|
| `budget_paise` | integer | User's maximum item subtotal. |
| `latitude`, `longitude` | number | Search origin; transient by default. |
| `radius_m` | integer | Search radius. |
| `categories` | ordered list | Requested categories; default main course, dessert, drink. |
| `dietary_preference` | enum | `any`, `vegetarian` or `non_vegetarian`. |
| `max_restaurants` | integer | Default 2; configurable up to 3 in the MVP. |
| `source_mode` | enum | `auto`, `live` or `demo`. |
| `allow_partial` | boolean | False by default. |

### `Combo` and `ComboItem`

A generated `Combo` contains:

- `id`
- `budget_paise`
- `total_paise`
- `remaining_paise`
- `restaurant_count`
- `restaurant_ids`
- ordered `items`
- `source_mode` (`live` or `demo`)
- `ranking_type` / `ranking_reasons`
- `is_complete`

Each `ComboItem` references a `MenuItem` and its `Restaurant`. The response should include a price snapshot so a displayed combo remains internally consistent even if the cached menu is refreshed later.

### Price and category rules

- Convert provider prices to integer paise during normalisation (e.g. ₹45.50 → `4550`). Use decimal-safe conversion, not binary floating-point arithmetic.
- A candidate with an unknown or invalid price cannot be used in a budget-constrained combo.
- Never infer a price from `cost_for_two`, price band or a nearby dish.
- Category mapping should use provider sections, canonical dish labels and a small explicit alias map. Unmapped items should be classified as `other`, not guessed into a required course.
- If vegetarian mode is strict, exclude items whose vegetarian status is unknown as well as items marked non-vegetarian. Explain this behaviour in the UI.

## Combo-generation algorithm

The combo generator is a deterministic backend service. **Do not use an LLM for the core calculation.** The problem is structured filtering and constrained combination search.

### Inputs

- Budget in paise.
- Search radius and user coordinates.
- Ordered selected categories (default: `main_course`, `dessert`, `drink`).
- Dietary preference.
- Maximum distinct restaurants (default 2).
- Maximum number of results to return.

### Generation steps

1. **Validate the request.** Reject non-positive budgets, invalid coordinates, unsupported categories and unreasonable radius/stop values.
2. **Find nearby restaurants.** Query the provider within the selected radius. Keep restaurant IDs, coordinates, source URLs and distances.
3. **Bound menu fetching.** Fetch menus for a capped set of nearby candidate restaurants. Prefer already cached menu data where it is still valid.
4. **Normalise menu items.** Convert prices to paise, map categories, retain dietary status and source/update metadata, and link every item to its restaurant.
5. **Filter candidates.** Remove items with unknown/invalid prices, items above the budget, items outside selected categories and items that violate the dietary preference.
6. **Group candidates by category.** Each requested category must have at least one eligible candidate for a complete combo.
7. **Search combinations.** Choose one item from each selected category. A depth-first search/backtracking implementation is sufficient for the MVP. Prune a branch when its running total exceeds the budget or it already uses more than `max_restaurants` distinct restaurants.
8. **Deduplicate.** Remove duplicate combinations using a stable tuple of selected menu-item IDs.
9. **Rank results.** Produce clearly named result orderings rather than claiming an opaque AI score.
10. **Return explanations.** Include subtotal, unspent budget, number of restaurants/stops, restaurant distances and the source mode.

### Ranking strategies

Return the same valid combinations in different orders:

- **Best balanced:** Prefer fewer distinct restaurants, then a lower combined proximity burden, then a lower subtotal as a tie-breaker. The ordering should be explainable.
- **Cheapest:** Lowest subtotal first.
- **Fewest stops:** Lowest number of distinct restaurants first; break ties by proximity and subtotal.
- **Closest:** Lowest maximum restaurant distance from the user first; break ties by stop count and subtotal.

Do not optimise only for spending the entire budget. A ₹145 combo is not automatically better than a ₹120 combo simply because it leaves less money unused.

### Complexity and practical limits

Naively trying every item combination can grow exponentially. Keep the candidate list bounded per category (for example, a configurable top 20–30 candidates after filtering) and use backtracking with budget/stop-count pruning. Add a hard maximum number of returned combinations. If the provider returns too many items, narrow by distance, category and price before enumeration.

### No-result behaviour

If no complete combo is possible:

- Explain whether a requested category has no usable menu items, the budget is too low, the stop limit is too restrictive or live menu coverage is insufficient.
- Offer the user a clear way to increase the radius, raise the budget, allow another stop or remove a category.
- Only display partial combos when `allow_partial=true`, and label them **Partial combo** with the missing categories listed.

## Backend API design

All endpoints are served by FastAPI under `/api/v1`.

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/v1/health` | Health check and active data mode. |
| `GET` | `/api/v1/locations/nearby` | Return nearby restaurants for a latitude, longitude and radius. |
| `POST` | `/api/v1/combos/generate` | Generate and rank combos from a request body. |
| `GET` | `/api/v1/demo/areas` | List preset demo locations. |
| `GET` | `/api/v1/demo/status` | Confirm demo fixtures are available. |

### Example combo request

```json
{
  "budget_inr": 150,
  "location": {
    "latitude": 20.2961,
    "longitude": 85.8245
  },
  "radius_m": 2000,
  "categories": ["main_course", "dessert", "drink"],
  "dietary_preference": "vegetarian",
  "max_restaurants": 2,
  "source_mode": "auto",
  "allow_partial": false,
  "limit": 10
}
```

The coordinates above are also the tested Bhubaneswar preset. The interface requires an explicit location choice or a click on **Try Demo**.

### Example response shape

```json
{
  "source_mode": "demo",
  "notice": "Showing demo data — sample restaurants and prices.",
  "budget_inr": 150,
  "results": [
    {
      "id": "combo-demo-001",
      "ranking_type": "best_balanced",
      "is_complete": true,
      "total_inr": 145,
      "remaining_inr": 5,
      "restaurant_count": 2,
      "restaurants": [
        {
          "id": "restaurant-a",
          "name": "Sample Restaurant A",
          "distance_m": 650,
          "source_url": null
        },
        {
          "id": "restaurant-b",
          "name": "Sample Restaurant B",
          "distance_m": 900,
          "source_url": null
        }
      ],
      "items": [
        {
          "name": "Sample main course",
          "category": "main_course",
          "price_inr": 90,
          "restaurant_id": "restaurant-a"
        },
        {
          "name": "Sample dessert",
          "category": "dessert",
          "price_inr": 30,
          "restaurant_id": "restaurant-b"
        },
        {
          "name": "Sample drink",
          "category": "drink",
          "price_inr": 25,
          "restaurant_id": "restaurant-a"
        }
      ],
      "ranking_reasons": [
        "Contains all requested categories",
        "Uses two restaurants, within the selected stop limit",
        "Item subtotal is within budget"
      ]
    }
  ]
}
```

The sample data above illustrates the shape of a combo. The implemented schema exposes integer `budget_paise`, `total_paise`, `remaining_paise`, and `price_paise` values. `results` and `partial_results` have separate ranking maps keyed by ranking strategy. FastAPI serves the exact contract at [interactive API docs](http://127.0.0.1:8000/docs) while the backend is running.

## Frontend requirements

### Main screen

- Project name and a clear one-line explanation.
- Budget input with INR formatting.
- `Use my location` action and a manual/demo location alternative.
- Search radius control.
- Dietary preference selector.
- Category editor with Main course, Dessert and Drink selected initially.
- Maximum restaurant/stops selector.
- `Generate combos` and `Try Demo` actions.

### Results screen

Each result card should show:

- Ranking label (Best balanced, Cheapest, Fewest stops or Closest).
- Total item subtotal and remaining budget.
- All requested categories and selected items.
- A clear restaurant label beside each item.
- Restaurants grouped together with their distance from the search origin.
- A visible multi-stop indicator when more than one restaurant is involved.
- Source/freshness notice (live data or demo data; update date where available).
- A link to the restaurant's source listing when provided.

The page must also include loading, permission-denied, provider-error, no-results and fallback states. Never show a fake location or label demo data as live data.

## UI and visual design principles

The interface should feel **minimal, polished and intuitive, taking inspiration from Apple's design philosophy**. This is a direction for simplicity and quality, not a request to copy Apple's proprietary interfaces or branding.

- Prioritise clarity and content hierarchy over decorative elements.
- Use generous whitespace, clean layouts, restrained colours and consistent spacing.
- Use readable typography with a clear hierarchy for headings, prices, labels and supporting information.
- Keep controls simple, predictable and easy to understand; make the budget and generated combos the visual focus.
- Prefer subtle borders, soft surfaces and restrained shadows over heavy cards, gradients or visual effects.
- Use purposeful, subtle transitions and feedback; avoid distracting animations.
- Maintain strong contrast, visible focus states, accessible labels and keyboard navigation.
- Design responsively so the experience works well on both mobile and desktop.
- Keep screens uncluttered: reveal advanced filters or secondary details only when they are useful.
- Use consistent components and design tokens for colours, spacing, typography, radii and interaction states.

**Design test:** A first-time user should be able to enter a budget, choose a location and generate a combo without needing instructions.

## Demo requirements

The demo must be reliable even when the external API is slow, unavailable, rate-limited or missing menu records.

### Required presentation path

1. Open BudgetBite and choose **Try Demo**.
2. Enter a budget such as ₹150.
3. Use a preset demo location.
4. Keep the default Main course → Dessert → Drink categories.
5. Generate combos and show at least two valid alternatives if the fixture dataset supports them.
6. Point out the per-item restaurant, subtotal, remaining budget and number of stops.
7. Change the maximum stops or remove Dessert, then regenerate to show the recommendations changing.
8. Switch to live mode (when it has been validated) and explain the source/freshness information.

### Demo dataset

Create a small, curated dataset for one chosen neighbourhood. Include enough records to demonstrate:

- At least 4–6 sample restaurants with coordinates and different distances.
- At least 3–5 priced items across each default category in total.
- Items distributed across restaurants so some combos require one restaurant and others require two.
- Vegetarian and non-vegetarian examples, plus an unknown dietary-status case for testing.
- At least one item with an unknown price, which must be excluded by the algorithm.
- At least one restaurant without a menu, to test missing-menu handling.
- At least one set of items that exceeds the budget, to test budget enforcement.

All fixture restaurant names, item names and prices must be clearly marked as sample/demo data unless they are sourced and attributed real records. Keep fixture data in version control so every presentation produces the same results.

### Demo reliability checklist

- [x] `Try Demo` works without GPS permission.
- [x] `Try Demo` works when the external API is offline.
- [x] Demo banner is visible on every demo result.
- [x] Every returned complete combo contains exactly one item per selected category.
- [x] No returned combo exceeds the budget.
- [x] The maximum restaurant count is respected.
- [x] Items are grouped by their correct restaurant.
- [x] The UI explains that a multi-restaurant combo involves separate stops/orders.
- [x] The interface is usable on a laptop and a mobile-width screen.
- [x] No API key, secret or private user location is committed to the repository.

## Milestones

### Milestone 0 — API and data viability spike

- [x] Read the provider API documentation and terms.
- [x] Query restaurants around the intended demo neighbourhood.
- [x] Retrieve menus for a bounded set of returned restaurants.
- [x] Record restaurant count, menu coverage, priced-item coverage and category quality.
- [x] Confirm provider rate limits, cache guidance, attribution and failure behaviour.
- [x] Decide whether the live provider is good enough for the demo area; retain the fixture fallback regardless.

**Exit condition:** We have a small tested sample of real provider responses and know which fields are reliably available.

### Milestone 1 — Project foundation and demo fixtures

- [x] Create the React + TypeScript + Vite frontend.
- [x] Create the FastAPI backend and health endpoint.
- [x] Add shared request/response schemas.
- [x] Create the normalised Restaurant/MenuItem models.
- [x] Add a curated local fixture dataset and demo endpoint.
- [x] Render the first end-to-end demo screen using fixture data.

**Exit condition:** The app can generate a result from local data without any external service.

### Milestone 2 — Provider integration

- [x] Define the restaurant provider interface.
- [x] Implement the IndiaRestros adapter.
- [x] Add nearby restaurant search and menu retrieval.
- [x] Map provider records into the internal data model.
- [x] Add timeout, retry, 429, pagination and cache handling.
- [x] Preserve data source URLs and update metadata.
- [x] Add explicit `live`, `demo` and `auto` modes.

**Exit condition:** Live data can be retrieved for the tested area, and API failures lead to an honestly labelled demo fallback.

### Milestone 3 — Combo engine

- [x] Implement category normalisation and alias mapping.
- [x] Implement dietary and price filtering.
- [x] Implement multi-category combination search with budget and stop-count pruning.
- [x] Implement result deduplication and ranking strategies.
- [x] Add complete/partial result handling.
- [x] Add unit tests for edge cases and budget correctness.

**Exit condition:** The engine produces deterministic, valid combos for the test fixture and provider sample.

### Milestone 4 — Complete frontend experience

- [x] Build budget, location, radius and preference controls.
- [x] Build category add/remove/reorder interactions.
- [x] Build result cards and restaurant grouping.
- [x] Add live/demo and data freshness notices.
- [x] Add loading, error, empty and permission-denied states.
- [x] Add responsive layouts.

**Exit condition:** A user can complete the whole flow without developer tools or manual API calls.

### Milestone 5 — Demo hardening and documentation

- [x] Run the full presentation flow from a clean browser session.
- [x] Test no network, provider timeout, 429, missing menu and missing-price cases.
- [x] Verify all displayed totals against the selected items.
- [x] Verify attribution and source links.
- [x] Add setup instructions, screenshots and a short demo script.
- [x] Record known limitations honestly.

**Exit condition:** The project can be demonstrated repeatedly without relying on external API availability.

## Acceptance criteria

The MVP is ready to present when:

1. A user can enter any positive INR budget and select a location.
2. The default three-category meal can be customised.
3. Complete combos can use items from multiple restaurants, subject to the stop limit.
4. Each combo's item subtotal is less than or equal to the budget.
5. Missing item prices and unknown category assignments are not guessed.
6. The UI shows which restaurant supplies every item and how many stops are involved.
7. The user can compare at least Cheapest, Fewest stops and Best balanced results when enough fixture data exists.
8. Live and demo data are visibly distinguished.
9. The demo flow works without GPS or a functioning external API.
10. Automated tests cover budget, category, dietary, restaurant-count and fallback behaviour.

## Local development

Run the backend and frontend in separate terminals from the project root.

### Prerequisites

- Node.js 20.19+ or 22.12+.
- Python 3.11 or later.
- Git.

### Suggested repository structure

```text
budgetbite/
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── features/
│   │   ├── hooks/
│   │   ├── lib/
│   │   └── types/
│   ├── package.json
│   └── .env.example
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── models/
│   │   ├── providers/
│   │   ├── schemas/
│   │   └── services/
│   ├── tests/
│   ├── data/
│   │   └── demo/
│   ├── requirements.txt
│   ├── requirements-dev.txt
│   └── .env.example
├── docs/
├── .gitignore
└── README.md
```

### Backend setup

Use Python 3.14.3 for the verified runtime and test dependency set.

```bash
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --no-access-log --no-proxy-headers
```

On macOS or Linux, replace `.\.venv\Scripts\python.exe` with `.venv/bin/python`. FastAPI listens on `http://127.0.0.1:8000`. The virtual environment keeps Python dependencies inside the project. Disabling HTTP access logging avoids recording coordinates from the nearby endpoint's query string.

### Frontend setup

The verified frontend toolchain uses Node 24.13.1 and npm 11.8.0.

```bash
cd frontend
npm ci
npm run dev
```

Open [BudgetBite locally](http://127.0.0.1:5173/) and choose **Try Demo**. Vite forwards `/api` requests to FastAPI on port 8000. `npm ci` installs the versions recorded in the frontend lockfile.

### Verification commands

- From `backend/`, run `.\.venv\Scripts\python.exe -m pytest -q`.
- To run the backend hardening regression suite on its own, use `.\.venv\Scripts\python.exe -m pytest -q tests/test_production_hardening.py`.
- From `frontend/`, run `npm test` and `npm run build`. The build checks TypeScript and writes production assets to `frontend/dist/`.
- Run `npm audit` from `frontend/`. With `pip-audit` installed in a separate tooling environment, run `pip-audit --no-deps --disable-pip --strict -r requirements-dev.txt` from `backend/` to scan the runtime and test pins.

### Environment variables

Copy [backend/.env.example](backend/.env.example) to `backend/.env` to override local defaults. `INDIARESTROS_BASE_URL`, `INDIARESTROS_USER_AGENT`, `CACHE_TTL_SECONDS` and `DEMO_FALLBACK_ENABLED` configure live restaurant discovery. `WALKING_ROUTES_ENABLED` and `WALKING_ROUTER_BASE_URL` configure walking directions. The optional frontend `VITE_MAP_TILE_URL` sets the map tile template for live results. The bundled streets are used whenever a response is sourced from demo data.

## Public demo configuration

Use only hosting with billing disabled and stay within its included limits. If using Render Free, verify that the workspace has no payment method. Quota exhaustion then suspends service or disables builds. The demo runs on bundled files without a database, API key or paid add-on. [Render Free limits](https://render.com/docs/free)

Set these variables on the backend. Replace the example origin with the exact HTTPS origin of the frontend. For same-origin hosting, set `CORS_ORIGINS` to an empty value. Separate multiple allowed origins with commas and omit trailing slashes.

```dotenv
RESTAURANT_SOURCE_MODE=demo
WALKING_ROUTES_ENABLED=false
DEMO_FALLBACK_ENABLED=false
CORS_ORIGINS=https://budgetbite.example
RATE_LIMIT_REQUESTS=12
RATE_LIMIT_WINDOW_SECONDS=60
RATE_LIMIT_CLIENT_IP_SOURCE=connection
MAX_REQUEST_BODY_BYTES=16384
```

On a public Render web service, set `RATE_LIMIT_CLIENT_IP_SOURCE=render` to use the client IP supplied by Render's Cloudflare ingress. Use `connection` when requests reach Uvicorn directly. The limit is shared across nearby searches, combo generation and walking routes per client in one process. Use one worker for the demo. Rate windows reset on process restart. Health, presets and CORS preflights are exempt. POST bodies under `/api/v1/` have a 16 KiB default size limit and a 15-second read deadline. [Render ingress header behavior](https://render.com/articles/host-pocketbase-on-render)

From `backend/`, run `python -m pip install -r requirements.txt` with the verified Python version. Start the service with the hosting environment's port and use `/api/v1/health` for its health check.

```sh
python -m uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --workers 1 --no-access-log --no-proxy-headers
```

From `frontend/`, run `npm ci` and `npm run build`, and serve `dist/` over HTTPS. For a separate API origin, set `VITE_API_BASE_URL=https://budgetbite-api.example/api/v1` before building. For same-origin hosting, use the default `/api/v1` and route those requests to FastAPI.

Demo mode always uses the Bhubaneswar fixtures and blocks walking requests, even if a client requests live results. The browser loads the bundled street map. Slow requests show a wake-up message after four seconds. API requests time out after 75 seconds, with an explicit retry for failed requests. The browser displays the wait time when the API returns `Retry-After`.

After deployment approval, verify health reports `demo`, run the demo in the browser from the final frontend origin and confirm the bundled map loads. Check cross-origin preflights for the final allowlist, ingress client identification, and the first search after the backend wakes from idle.

## Testing strategy

### Combo engine unit tests

- Total equals the sum of selected item prices.
- A combo exactly equal to the budget is accepted.
- A combo one paise over the budget is rejected.
- Every complete combo contains one item from each selected category.
- Items from more than one restaurant are allowed when within the stop limit.
- A combo exceeding the maximum distinct restaurant count is rejected.
- Duplicate item combinations are removed.
- Unknown/null prices are excluded.
- Strict vegetarian mode excludes non-vegetarian and unknown-status items.
- No-result and partial-result behaviour is correct.
- Ranking methods return the same valid set in the expected order.

### Provider tests

Use mocked HTTP responses for:

- Successful restaurant and menu retrieval.
- Restaurant with no menu.
- Missing price or dietary status.
- Empty search results.
- HTTP 429 with `Retry-After`.
- Provider timeout, network error and HTTP 5xx.
- Invalid or unexpected response shapes.
- Cache hit, expiry and refresh.

### API and frontend tests

- Request validation rejects invalid budgets, coordinates and unsupported categories.
- Demo endpoints work without external requests.
- The frontend displays live/demo state correctly.
- Permission denial leads to manual/demo location selection.
- Changing categories or stop limit regenerates the results.
- Displayed total and remaining budget match the returned item prices.

## Limitations and future work

Known limitations for the MVP:

- Restaurant/menu coverage varies by locality and provider.
- Menu prices can be stale and availability can change.
- Restaurant pin distances are straight-line estimates from the search origin. The optional walking overlay shows the routing provider’s path length and approximate duration.
- Multi-restaurant combos may involve separate visits, orders, taxes or delivery fees.
- Dietary labels can be missing or inaccurate; unknown values must be presented carefully.
- A public API without an SLA cannot be the sole dependency for a live presentation.

Possible future improvements:

- Add another licensed menu-data provider if local coverage is inadequate.
- Optimise stop order using walking distances.
- Estimate delivery fees or travel cost only when a reliable data source exists.
- Add more categories, cuisine filters and portion-size preferences.
- Let users save preferred combo structures.
- Add price-change reporting or user feedback with moderation.
- Add a smarter optimiser once there is a validated objective and reliable data (not simply an LLM layer).

## Data attribution and references

The initial provider candidate and optional map/geocoding services have their own terms. Review the latest terms before a public deployment.

- [IndiaRestros API reference](https://indiarestros.com/api/docs)
- [IndiaRestros OpenAPI specification](https://indiarestros.com/openapi.json)
- [IndiaRestros API integration guide](https://indiarestros.com/blog/restaurant-api-integration-guide)
- [IndiaRestros API FAQ: limits, freshness, reliability and attribution](https://indiarestros.com/blog/indiarestros-api-and-mcp-faq)
- [Google Maps Platform pricing](https://developers.google.com/maps/billing-and-pricing/pricing) — relevant only if Google Places/Maps is added; it is usage-priced and requires billing configuration.
- [OpenStreetMap Nominatim usage policy](https://operations.osmfoundation.org/policies/nominatim/) — review before using the public Nominatim service.

When displaying IndiaRestros-sourced restaurant details, link the restaurant's IndiaRestros URL and provide a clear source label such as **Restaurant data: IndiaRestros**. Where OpenStreetMap-derived facts or map tiles are used, provide the required **© OpenStreetMap contributors** attribution. Keep provider-specific attribution with the records so it is not lost in the UI.

---

## Project principle

**Never trade trust for a more impressive-looking combo.** If a menu, price, dietary label, location or availability value is unknown, say so. If live data fails, switch to clearly labelled demo data. Every recommendation must be explainable from the items and prices shown.
