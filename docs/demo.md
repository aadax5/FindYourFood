# BudgetBite demo

1. Start FastAPI and Vite using the [README setup commands](../README.md#local-development).
2. Open [the local app](http://127.0.0.1:5173/) and choose **Try Demo**. The app selects the Bhubaneswar preset and searches for Main course, Dessert and Drink at ₹150. The **Demo data** banner identifies the sample restaurants and prices.
3. Compare **Best balanced** and **Cheapest**. With the default filters, Best balanced starts with a ₹143 one-stop combo. Cheapest starts with a ₹116 two-stop combo with ₹34 remaining. Check the item prices, grouping, and straight-line restaurant distances on the card.
4. Remove Dessert and open **Search options**. Set **Maximum stops** to one restaurant and choose **Generate combos**. Best balanced starts with a ₹96 one-stop combo with ₹54 remaining.
5. To show the live provider, leave the Bhubaneswar preset selected, choose **Live** under **Data source**, and generate again. A working live example used Main course and Drink with a ₹500 budget. If coverage or availability changes, switch back to **Try Demo**.

## IndiaRestros coverage

The initial check used the public Bhubaneswar preset coordinates (20.2961, 85.8245) and a 2 km radius. The first bounded search returned 12 listings and a next-page offset. One of those 12 listings exposed a menu. It contained 192 items and all 192 had prices. The menu included pizza, dessert, and beverage sections, with a source URL and an update date. Listings included coordinates and source links. Several had effectively identical coordinates despite different addresses, and one address conflicted with the reported city. Use the fixtures for repeatable presentations and treat live distances as estimates. [Integration guide](https://indiarestros.com/blog/restaurant-api-integration-guide) · [Provider terms](https://indiarestros.com/terms)

The adapter checks up to two nearby pages and fetches menus for at most 12 restaurants. It retains menu metadata, respects cache directives and 429 cooldowns, retries transient failures once, and keeps sample and live results separate. Auto uses the clearly labelled Bhubaneswar preset if the provider fails or lacks priced items for selected categories. Live mode can still return no results when current prices, categories, location coverage, or the stop limit rule out a combo.

## Browser verification

For the laptop map, choose **Try Demo** and hover over a pin to see its price information. Select a restaurant to filter the sidebar, or choose **All restaurants** to restore the list. Sort by **Cheapest** at ₹150 and choose **Show walking route** to see the path between Sample Roll Kitchen and Sample Rice Counter. The street layer and sample pins work offline. Walking directions require access to the routing service.

The presentation flow was checked in Chromium at 1280 px and 390 px. The desktop capture shows the ₹116 two-stop result grouped by restaurant. The mobile capture shows the one-stop filter and the result area after regeneration. Both captures are in the implementation chat.
