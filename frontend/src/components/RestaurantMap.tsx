import { useEffect, useRef, useState } from "react";
import * as L from "leaflet";
import "leaflet/dist/leaflet.css";
import { getWalkingRoute } from "../lib/api";
import { addBasemap } from "../lib/basemap";
import type { Combo, ComboResponse, Restaurant, WalkingRoute } from "../types/combos";
import styles from "../map.module.css";

function point(restaurant: Restaurant): L.LatLng | null {
  return restaurant.latitude != null && restaurant.longitude != null
    ? L.latLng(restaurant.latitude, restaurant.longitude) : null;
}

export function pinInfo(restaurant: Restaurant, prices: Record<string, number>) {
  const distance = restaurant.distance_m;
  const proximity = distance == null ? "Distance unknown" : `≈ ${distance.toLocaleString("en-IN")} m away`;
  const price = prices[restaurant.id];
  return proximity + " · " + (price == null ? "No confirmed prices" : `Items from ₹${price / 100}`);
}

function RouteControl({ map, combo, restaurants }: { map: L.Map; combo: Combo; restaurants: Restaurant[] }) {
  const [route, setRoute] = useState<WalkingRoute | null>(null);
  const [loading, setLoading] = useState(false);
  const [slow, setSlow] = useState(false);
  const [error, setError] = useState("");
  const pending = useRef<AbortController | null>(null);
  useEffect(() => () => pending.current?.abort(), []);
  useEffect(() => {
    if (!route) return;
    const line = L.polyline(route.path.map(({ latitude, longitude }) => [latitude, longitude]), {
      color: "#324f76", weight: 5, opacity: .9, interactive: false,
    }).addTo(map);
    map.fitBounds(line.getBounds(), { padding: [45, 45], maxZoom: 17 });
    return () => { line.remove(); };
  }, [map, route]);

  const stops = combo.restaurants;
  if (stops.length < 2) return <span>One restaurant stop in this combo.</span>;
  const ambiguous = stops.some((stop) => {
    const location = point(stop);
    return !location || restaurants.some((other) => {
      const nearby = point(other);
      return stop.id !== other.id && nearby && location.distanceTo(nearby) < 15;
    });
  });
  if (ambiguous) return <span>Walking route unavailable. A stop has missing or overlapping coordinates.</span>;

  async function loadRoute() {
    const controller = new AbortController();
    pending.current = controller;
    setLoading(true);
    setSlow(false);
    const timer = window.setTimeout(() => setSlow(true), 4000);
    setError("");
    try {
      const path = await getWalkingRoute(stops.map((stop) => ({
        latitude: stop.latitude!, longitude: stop.longitude!,
      })), controller.signal);
      if (!controller.signal.aborted) setRoute(path);
    } catch (problem) {
      if (!controller.signal.aborted) setError(problem instanceof Error ? problem.message : "Walking route unavailable.");
    } finally {
      window.clearTimeout(timer);
      if (!controller.signal.aborted) setLoading(false);
    }
  }
  if (route) return <span><strong>{(route.distance_m / 1000).toFixed(2)} km · ≈ {Math.max(1, Math.round(route.duration_s / 60))} min walking</strong> · <a href="https://routing.openstreetmap.de/" target="_blank" rel="noreferrer">OSRM / FOSSGIS</a> · <a href="https://www.openstreetmap.org/fixthemap" target="_blank" rel="noreferrer">Fix the map</a></span>;
  return <>
    <span>{loading && slow ? "The server may be waking up." : error || `${stops.length} restaurant stops in meal order`}</span>
    <button type="button" disabled={loading} onClick={loadRoute}>{loading ? "Finding route…" : error ? "Retry walking route" : "Show walking route"}</button>
  </>;
}

interface MapProps {
  response: ComboResponse;
  selected?: Combo;
  inspected: Restaurant | null;
  onInspect: (restaurant: Restaurant) => void;
}

export function RestaurantMap({ response, selected, inspected, onInspect }: MapProps) {
  const element = useRef<HTMLDivElement>(null);
  const [map, setMap] = useState<L.Map | null>(null);
  const [notice, setNotice] = useState("");
  const focusedPin = useRef<string | null>(null);
  const { restaurants, search_location: origin, lowest_prices_paise: prices } = response;
  useEffect(() => {
    const demo = response.source_mode === "demo";
    const instance = L.map(element.current!, {
      zoomControl: true, scrollWheelZoom: false, zoomSnap: .25, minZoom: demo ? 14 : 2, maxZoom: demo ? 18 : 19,
      maxBounds: demo ? [[20.280, 85.809], [20.313, 85.842]] : undefined,
    });
    const center: L.LatLngTuple = [origin.latitude, origin.longitude];
    const bounds = L.latLngBounds([center]);
    restaurants.forEach((restaurant) => { const location = point(restaurant); if (location) bounds.extend(location); });
    instance.fitBounds(bounds, { maxZoom: 17, padding: [36, 38], animate: false });
    const controller = new AbortController();
    addBasemap(instance, demo, controller.signal, setNotice).catch(() => {
      if (!controller.signal.aborted) setNotice("Street map unavailable. Restaurant pins are still available.");
    });
    const originText = demo ? "Bhubaneswar demo origin" : "Search origin";
    L.marker(center, { title: originText, keyboard: false, icon: L.divIcon({ className: styles.origin, iconSize: [14, 14] }) })
      .bindTooltip(originText).addTo(instance);
    L.control.scale({ imperial: false }).addTo(instance);
    setMap(instance);
    return () => { controller.abort(); instance.remove(); };
  }, [response.source_mode, origin, restaurants]);

  useEffect(() => {
    if (!map) return;
    const pins = L.layerGroup().addTo(map);
    const container = map.getContainer();
    function rememberFocus() {
      const active = document.activeElement;
      if (active && container.contains(active)) {
        focusedPin.current = active.getAttribute("data-restaurant-pin");
      }
    }
    function draw() {
      if (!map) return;
      rememberFocus();
      pins.clearLayers();
      const groups: { position: L.LatLng; entries: Restaurant[] }[] = [];
      for (const restaurant of restaurants) {
        const position = point(restaurant);
        if (!position) continue;
        const group = groups.find((existing) => map.project(existing.position).distanceTo(map.project(position)) < 30);
        if (group) group.entries.push(restaurant);
        else groups.push({ position, entries: [restaurant] });
      }
      for (const { position, entries } of groups) {
        const first = entries[0];
        const cluster = entries.length > 1;
        const stop = selected?.restaurants.findIndex((r) => entries.some((entry) => entry.id === r.id)) ?? -1;
        const active = stop !== -1 || entries.some((r) => r.id === inspected?.id);
        const name = cluster ? `${entries.length} nearby restaurants` : first.name;
        const marker = L.marker(position, {
          title: name, alt: name, zIndexOffset: active ? 200 : 0,
          icon: L.divIcon({
            className: [styles.pin, active ? styles.active : "", cluster ? styles.cluster : ""].join(" "),
            html: cluster ? String(entries.length) : stop !== -1 ? String(stop + 1) : "•",
            iconSize: [29, 29], iconAnchor: [14, 24],
          }),
        }).addTo(pins);
        const pin = marker.getElement()!;
        pin.setAttribute("aria-label", name);
        pin.dataset.restaurantPin = first.id;
        const tip = document.createElement("div");
        const title = document.createElement("strong");
        title.textContent = name;
        tip.append(title, document.createElement("br"), cluster ? "Open to inspect listings at this pin." : pinInfo(first, prices));
        marker.bindTooltip(tip, { direction: "top", offset: [0, -22] });
        let activate = () => onInspect(first);
        if (!cluster) {
          marker.on("click", activate);
        } else {
          const choices = document.createElement("div");
          choices.className = styles.clusterList;
          pin.setAttribute("aria-expanded", "false");
          marker.on("popupopen", () => pin.setAttribute("aria-expanded", "true"));
          marker.on("popupclose", () => pin.setAttribute("aria-expanded", "false"));
          entries.forEach((restaurant) => {
            const button = document.createElement("button");
            button.type = "button";
            button.textContent = restaurant.name;
            button.onclick = () => {
              if (document.activeElement === button) pin.focus({ preventScroll: true });
              map.closePopup();
              onInspect(restaurant);
            };
            choices.append(button);
          });
          marker.bindPopup(choices, { maxHeight: 200 });
          activate = () => {
            marker.openPopup();
            choices.querySelector("button")?.focus({ preventScroll: true });
          };
          choices.addEventListener("keydown", (event) => {
            if (event.key !== "Escape") return;
            event.stopPropagation();
            marker.closePopup();
            pin.focus({ preventScroll: true });
          });
        }
        function activatePin(event: KeyboardEvent) {
          if (event.key !== "Enter" && event.key !== " ") return;
          event.preventDefault();
          event.stopPropagation();
          if (!event.repeat) activate();
        }
        pin.addEventListener("keydown", activatePin);
        if (focusedPin.current === first.id) pin.focus({ preventScroll: true });
      }
      focusedPin.current = null;
    }
    draw();
    map.on("zoomend", draw);
    return () => { rememberFocus(); map.off("zoomend", draw); pins.remove(); };
  }, [map, restaurants, prices, selected, inspected, onInspect]);

  const mapped = restaurants.filter((restaurant) => point(restaurant)).length;
  return <section className={styles.panel} aria-label="Restaurant map">
    <header><h3>Restaurant map</h3><span>{mapped} mapped</span></header>
    <div ref={element} className={styles.map} aria-label="Nearby restaurant locations" />
    <div className={styles.key}><i />Search origin <i />Selected stops <i />Other restaurants</div>
    {notice && <p className={styles.message}>{notice}</p>}
    {restaurants.length > mapped && <p className={styles.message}>{restaurants.length - mapped} listings have no coordinates.</p>}
    <footer aria-live="polite">{response.walking_routes_enabled === false
      ? <span>Walking directions are disabled on this deployment.</span>
      : map && selected
      ? <RouteControl key={selected.id} map={map} combo={selected} restaurants={restaurants} />
      : <span>Select a pin to inspect a restaurant.</span>}</footer>
  </section>;
}
