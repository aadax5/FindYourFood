# BudgetBite progress

## Production Hardening V1

**Public demo readiness is 90/100.** The local release checks passed. The remaining 10 points cover approval and verification on the final hosts, including the actual public origins, trusted ingress, and recovery after a real cold start.

- Restaurant map pins work with Tab, Enter and Space. Cluster choices receive focus when opened. Escape and selecting a restaurant restore focus to the pin.
- The backend enforces demo mode for nearby searches and combo generation. The walking endpoint returns 403, and the frontend uses the bundled street map. Provider transports that fail the test on any outbound call verified fixture-only backend behavior.
- The API applies a shared 12-request budget per client per 60 seconds to search and routing endpoints by default. A bounded in-memory table tracks active clients. API POST requests have a configurable 16 KiB limit and a 15-second read deadline.
- The frontend shows slow-response states, handles a host loading page and a 75-second timeout, displays `Retry-After`, and offers explicit retries. Walking and restaurant calls have upstream deadlines.
- The backend uses exact CORS origins. Tests verified approved and rejected origins, preflights, visible retry headers, client-IP handling, and enforcement of declared and streamed body limits. Production profile and hosting settings are documented in [README.md](README.md#public-demo-configuration).

| Local verification | Result |
| --- | --- |
| Backend suite | 49 passed, with one Starlette TestClient deprecation warning |
| Dedicated hardening regressions | 18 passed, included in the backend total |
| Frontend suite | 10 passed across two files, including keyboard and retry cases |
| Production builds | Backend compilation passed. TypeScript and Vite builds passed with same-origin and separate API settings. Both frontend builds included the bundled map. |
| Production backend smoke test | A runtime-only Uvicorn install returned demo health, allowed the configured frontend origin, served fixture combos for a live-mode request, and blocked walking routes. |
| Reproducible dependencies | Clean install from the Python runtime and test pins and the npm lockfile. `pip check` passed. |
| Dependency advisories | `npm audit` and `pip-audit` reported zero known vulnerabilities in the checked dependency sets. |

Deployment still needs approval, the final frontend and API URLs, and a hosting workspace that can run with billing disabled. On the target host, verify the HTTPS API origin and CORS allowlist, the client IP supplied by the ingress, and browser recovery after the backend wakes from idle. The limiter resets when the backend process restarts. No paid services or APIs were used.

## Implemented

- React and TypeScript interface with a demo shortcut, permission-based device location, a Bhubaneswar preset, manual coordinates, and configurable search options.
- Responsive meal builder with a bundled thali photograph and pointer, touch, and keyboard category reordering. The interface requests up to 30 combos and reveals results in groups of five.
- FastAPI health, nearby, combo and demo endpoints. Pydantic validates input and documents the response. `httpx` handles asynchronous IndiaRestros requests.
- Six bundled JSON fixture restaurants, including a missing menu, unknown prices, and unknown dietary labels. JSON keeps the fixtures readable and reproducible.
- Integer-paise combo search with one item per category, budget and stop pruning, stable result IDs, four orderings of the same result set, and opt-in partial results.
- IndiaRestros adapter with bounded menu discovery, pagination, retries, in-memory menu cache, cooldown handling, and source attribution. Auto fallback switches the search origin to the named demo preset and labels the response.
- The laptop map plots discovered restaurants, including those without usable menus. Pins connect to the ranked sidebar. Where enabled, multi-stop combos support on-demand walking routes through the FOSSGIS pedestrian service. The fixture for Sample Roll Kitchen sits on its nearest mapped walking path.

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

<details>
<summary>Hero image source</summary>

The built-in ImageGen tool produced the photograph bundled at [frontend/src/assets/thali.jpg](frontend/src/assets/thali.jpg). Generation prompt follows.

> Wide editorial food photograph for the right side of a minimalist meal-builder website. On a seamless warm ivory tabletop, viewed directly overhead, a large shallow brushed stainless-steel thali with three torn folds of toasted roti, a little basmati rice, a katori of yellow dal with coriander, and brightly coloured vegetable sabzi. Beside the plate a small ribbed glass of pale lime water. Tight art direction, softly directional daylight and realistic shadows, tactile food textures, clean quiet product photography. Center the plate within the frame, keeping the left edge mostly plain ivory. Landscape 3:2 crop. No text, logos, people or lettering.

</details>
