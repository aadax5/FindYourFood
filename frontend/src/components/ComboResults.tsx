import { useCallback, useRef, useState } from "react";
import { categoryLabels, rankings, type Combo, type ComboResponse, type Ranking, type Restaurant } from "../types/combos";
import { pinInfo, RestaurantMap } from "./RestaurantMap";
import mapStyles from "../map.module.css";
import styles from "../styles.module.css";

const money = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", minimumFractionDigits: 0 });
const date = new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeZone: "UTC" });
const PAGE_SIZE = 5;
const rankDescriptions: Record<Ranking, string> = {
  best_balanced: "Fewer stops, then shorter combined distance and lower subtotal.",
  cheapest: "Lowest item subtotal first.",
  fewest_stops: "Fewer stops, then a shorter distance to the farthest restaurant.",
  closest: "Shortest distance to the farthest restaurant first.",
};

function formatDistance(distance: number | null) {
  if (distance === null) return "Distance unknown";
  return distance < 1000 ? `≈ ${distance} m` : `≈ ${(distance / 1000).toFixed(1)} km`;
}

function ComboCard({ combo, ranking, top, selected, onSelect }: {
  combo: Combo; ranking: Ranking; top: boolean; selected: boolean; onSelect: () => void;
}) {
  return (
    <article className={styles.combo} data-selected={selected}>
      <header className={styles.comboHeader}>
        <div>
          <p className={styles.resultLabel}>
            {combo.is_complete ? (top ? rankings[ranking] : "Alternative") : "Partial combo"}
          </p>
          <p className={styles.total}>{money.format(combo.total_paise / 100)}</p>
          <p className={styles.muted}>{money.format(combo.remaining_paise / 100)} left</p>
        </div>
        <span className={styles.stopPill}>{combo.restaurant_count} {combo.restaurant_count === 1 ? "stop" : "stops"}</span>
      </header>
      <button type="button" className={mapStyles.comboChoice} aria-pressed={selected} onClick={onSelect}>
        {combo.items.map((item) => item.name).join(" · ")}
      </button>
      {selected && <>
      {combo.missing_categories.length > 0 && <p className={styles.muted}>
        Missing {combo.missing_categories.map((category) => categoryLabels[category]).join(", ")}
      </p>}
      <ol className={styles.courseSummary} aria-label="Combo categories in selected order">
        {combo.items.map((item) => <li key={item.id}>{categoryLabels[item.category]}</li>)}
      </ol>
      {combo.restaurants.map((restaurant) => (
        <section className={styles.restaurant} key={restaurant.id} aria-label={restaurant.name}>
          <div className={styles.restaurantHeader}>
            <h3>{restaurant.source_url
              ? <a href={restaurant.source_url} target="_blank" rel="noreferrer">{restaurant.name} ↗</a>
              : restaurant.name}</h3>
            <span>{formatDistance(restaurant.distance_m)}</span>
          </div>
          <ul className={styles.items}>
            {combo.items.filter((item) => item.restaurant_id === restaurant.id).map((item) => (
              <li key={item.id}>
                <div>
                  <span>{item.name}</span>
                  <small>
                    {categoryLabels[item.category]}
                    {combo.source_mode === "live" && (item.menu_updated_at
                      ? ` · Menu updated ${date.format(new Date(item.menu_updated_at))}`
                      : " · Menu update date unavailable")}
                  </small>
                </div>
                <strong>{money.format(item.price_paise / 100)}</strong>
              </li>
            ))}
          </ul>
        </section>
      ))}
      {combo.restaurant_count > 1 && <p className={styles.separate}>Plan for separate visits or orders.</p>}
      </>}
    </article>
  );
}

export function ComboResults({ response }: { response: ComboResponse }) {
  const [ranking, setRanking] = useState<Ranking>("best_balanced");
  const [visibleCount, setVisibleCount] = useState(PAGE_SIZE);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [inspected, setInspected] = useState<Restaurant | null>(null);
  const sidebar = useRef<HTMLElement>(null);
  const inspect = useCallback((restaurant: Restaurant | null) => {
    if (sidebar.current) sidebar.current.scrollTop = 0;
    setInspected(restaurant);
    setSelectedId(null);
    setVisibleCount(PAGE_SIZE);
  }, []);
  const partial = response.results.length === 0 && response.partial_results.length > 0;
  const combos = partial ? response.partial_results : response.results;
  const orders = partial ? response.partial_orderings : response.orderings;
  const byId = new Map(combos.map((combo) => [combo.id, combo]));
  const ordered = (orders[ranking] ?? []).map((id) => byId.get(id))
    .filter((combo): combo is Combo => !!combo && (!inspected || combo.restaurants.some((r) => r.id === inspected.id)));
  const selected = ordered.find((combo) => combo.id === selectedId) ?? ordered[0];

  return (
    <>
      <div className={`${styles.sourceNotice} ${response.source_mode === "demo" ? styles.demoNotice : ""}`} role="status">
        <strong>{response.source_mode === "demo" ? "Demo data" : "Live provider data"}</strong>
        <span>{response.notice}</span>
      </div>
      <div className={mapStyles.explorer}>
        {response.restaurants && response.search_location
          ? <RestaurantMap response={response} selected={selected} inspected={inspected} onInspect={inspect} />
          : <p>Generate combos again to load the restaurant map.</p>}
        <aside ref={sidebar} className={mapStyles.sidebar} aria-label="Restaurant and combo details">
        {inspected && <section className={mapStyles.inspector}>
          <button type="button" onClick={() => inspect(null)}>← All restaurants</button>
          <h3>{inspected.name}</h3>
          <p>{pinInfo(inspected, response.lowest_prices_paise)}</p>
          {inspected.address && <p>{inspected.address}</p>}
          {inspected.source_url && <a href={inspected.source_url} target="_blank" rel="noreferrer">IndiaRestros listing ↗</a>}
          {!ordered.length && <p>No returned combos include this restaurant.</p>}
        </section>}
      {response.empty_reason && (
        <div className={styles.empty}>
          <h3>No complete combos found</h3>
          <p>{response.empty_reason}</p>
          <p>Try a higher budget, wider radius, another stop, or fewer categories.</p>
        </div>
      )}
      {ordered.length > 0 && (
        <>
          <div className={styles.sort}>
            <label htmlFor="ranking">Sort by</label>
            <select id="ranking" value={ranking} onChange={(event) => {
              setRanking(event.target.value as Ranking);
              setSelectedId(null);
              setVisibleCount(PAGE_SIZE);
            }}>
              {Object.entries(rankings).map(([id, label]) => <option value={id} key={id}>{label}</option>)}
            </select>
            <p>{rankDescriptions[ranking]}</p>
          </div>
          {partial && <h3 className={styles.partialHeading}>Partial combos</h3>}
          <div className={mapStyles.comboList}>
            {ordered.slice(0, visibleCount).map((combo, index) => (
              <ComboCard key={combo.id} combo={combo} top={index === 0} ranking={ranking}
                selected={selected?.id === combo.id} onSelect={() => setSelectedId(combo.id)} />
            ))}
          </div>
          <div className={styles.paging}>
            <span role="status">Showing {Math.min(visibleCount, ordered.length)} of {ordered.length} combos</span>
            {visibleCount < ordered.length && (
              <button className={styles.secondary} type="button" onClick={() => setVisibleCount((count) => count + PAGE_SIZE)}>
                See {Math.min(PAGE_SIZE, ordered.length - visibleCount)} more
              </button>
            )}
          </div>
          <p className={styles.resultNote}>Item subtotals exclude taxes, delivery, travel and order fees. Pin distances are straight-line estimates.</p>
        </>
      )}
        </aside>
      </div>
    </>
  );
}
