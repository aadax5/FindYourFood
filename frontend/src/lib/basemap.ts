import * as L from "leaflet";
import type { FeatureCollection } from "geojson";

const attribution = '© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">OpenStreetMap contributors</a>';
const theme: Record<string, L.PathOptions> = {
  green: { fillColor: "#b7d1ac", fillOpacity: .8, stroke: false },
  water: { fillColor: "#accfd5", fillOpacity: 1, stroke: false },
  building: { fillColor: "#d5d3c9", fillOpacity: .8, stroke: false },
  road: { color: "#fff", weight: 2 },
  major: { color: "#e4be7f", weight: 4 },
  stream: { color: "#a2cbd2", weight: 2 },
  rail: { color: "#aaa9a2", weight: 1, dashArray: "3 3" },
};

interface LocalMap extends FeatureCollection {
  labels: [string, [number, number]][];
}

export async function addBasemap(map: L.Map, demo: boolean, signal: AbortSignal, report: (message: string) => void) {
  map.attributionControl.addAttribution(attribution);
  if (!demo) {
    const tiles = L.tileLayer(import.meta.env.VITE_MAP_TILE_URL || "https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
    }).addTo(map);
    tiles.on("tileerror", () => report("Some street tiles could not load. Restaurant pins are still available."));
    return;
  }
  const response = await fetch("/maps/bhubaneswar.json", { signal });
  if (!response.ok) throw new Error("Map unavailable");
  const data: LocalMap = await response.json();
  if (signal.aborted) return;
  const pane = map.createPane("streets");
  pane.style.zIndex = "250";
  pane.style.pointerEvents = "none";
  L.geoJSON(data, {
    pane: "streets", renderer: L.canvas({ pane: "streets" }),
    interactive: false, style: (feature) => theme[feature?.properties.kind] ?? theme.road,
  } as L.GeoJSONOptions).addTo(map);
  for (const [name, [lon, lat]] of data.labels) {
    const label = document.createElement("span");
    label.textContent = name;
    L.marker([lat, lon], {
      interactive: false, keyboard: false, pane: "streets",
      icon: L.divIcon({ className: "bb-place-label", html: label, iconSize: [100, 16] }),
    }).addTo(map);
  }
}
