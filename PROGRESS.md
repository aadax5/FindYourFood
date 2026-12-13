# BudgetBite progress

## Implemented

- React and TypeScript interface with a demo shortcut, permission-based device location, a Bhubaneswar preset, manual coordinates, and configurable search options.
- Responsive meal builder with a bundled thali photograph and pointer, touch, and keyboard category reordering. The interface requests up to 30 combos and reveals results in groups of five.
- FastAPI health, nearby, combo and demo endpoints. Pydantic validates input and documents the response. `httpx` handles asynchronous IndiaRestros requests.
- Six bundled JSON fixture restaurants, including a missing menu, unknown prices, and unknown dietary labels. JSON keeps the fixtures readable and reproducible.
- Integer-paise combo search with one item per category, budget and stop pruning, stable result IDs, four orderings of the same result set, and opt-in partial results.
- IndiaRestros adapter with bounded menu discovery, pagination, retries, in-memory menu cache, cooldown handling, and source attribution. Auto fallback switches the search origin to the named demo preset and labels the response.

## Verified

- Backend tests exercise exact budget boundaries, category ordering, dietary filters, restaurant limits, demo operation without provider calls, and mocked provider errors and caching.
- Frontend tests exercise the one-click demo, reordering results, manual location after permission denial, and edited search preferences.
- Pointer tests verify that release commits a reorder and cancellation preserves the original order. Pagination tests cover short final pages and resets after a sort change or new search. A browser check confirmed that dragging Drink into first place put it first in the generated meal.
- Chromium verification covered the default ₹150 demo, a two-stop result, mobile regeneration after category and stop edits, and live results with menu timestamps from the Bhubaneswar preset.
- The live coverage sample contained one usable menu across 12 listings. The [demo script](docs/demo.md) records the observed coverage and exact presentation steps.

## Current limits

- The combo search bounds per-category candidates. Very dense menus can contain valid alternatives outside the candidate pool.
- The browser sends coordinates to FastAPI for a search. Searches using IndiaRestros forward those coordinates to the provider. The app uses no location database and leaves provider search responses out of its cache.
- Prices and location estimates depend on the source. Fixture prices are synthetic, and actual taxes, fees, route distances, and availability are outside the displayed subtotal.
- This directory did not contain Git metadata when implementation started. The files are ready for review in the workspace.

<details>
<summary>Hero image source</summary>

The built-in ImageGen tool produced the photograph bundled at [frontend/src/assets/thali.jpg](frontend/src/assets/thali.jpg). Generation prompt follows.

> Wide editorial food photograph for the right side of a minimalist meal-builder website. On a seamless warm ivory tabletop, viewed directly overhead, a large shallow brushed stainless-steel thali with three torn folds of toasted roti, a little basmati rice, a katori of yellow dal with coriander, and brightly coloured vegetable sabzi. Beside the plate a small ribbed glass of pale lime water. Tight art direction, softly directional daylight and realistic shadows, tactile food textures, clean quiet product photography. Center the plate within the frame, keeping the left edge mostly plain ivory. Landscape 3:2 crop. No text, logos, people or lettering.

</details>
- The laptop map plots the restaurants discovered during the combo search, including those without usable menus. Pins connect to the ranked sidebar. Multi-stop combos support on-demand walking routes through the FOSSGIS pedestrian service. The fixture for Sample Roll Kitchen was moved onto its nearest mapped walking path.
