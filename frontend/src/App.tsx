import { useEffect, useRef, useState, type FormEvent } from "react";
import { CategoryEditor } from "./components/CategoryEditor";
import { ComboResults } from "./components/ComboResults";
import { generateCombos, getDemoAreas } from "./lib/api";
import type { Category, ComboResponse, Coordinates, DemoArea, Diet, SourceMode } from "./types/combos";
import styles from "./styles.module.css";

const defaultCategories: Category[] = ["main_course", "dessert", "drink"];

function validBudget(value: string) {
  return /^(?:\d+(?:\.\d{0,2})?|\.\d{1,2})$/.test(value) && /[1-9]/.test(value);
}

function manualCoordinates(latitude: string, longitude: string): Coordinates | null {
  if (!latitude.trim() || !longitude.trim()) return null;
  const lat = Number(latitude);
  const lon = Number(longitude);
  if (!Number.isFinite(lat) || !Number.isFinite(lon) || Math.abs(lat) > 90 || Math.abs(lon) > 180) return null;
  return { latitude: lat, longitude: lon };
}

function readableError(error: unknown) {
  return error instanceof Error ? error.message : "Something went wrong. Try again.";
}

export default function App() {
  const [budget, setBudget] = useState("150");
  const [areas, setAreas] = useState<DemoArea[]>([]);
  const [areasRetry, setAreasRetry] = useState(0);
  const [areasError, setAreasError] = useState("");
  const [areasSlow, setAreasSlow] = useState(false);
  const [locationChoice, setLocationChoice] = useState("");
  const [device, setDevice] = useState<Coordinates | null>(null);
  const [latitude, setLatitude] = useState("");
  const [longitude, setLongitude] = useState("");
  const [locating, setLocating] = useState(false);
  const [locationMessage, setLocationMessage] = useState("");
  const [radius, setRadius] = useState("2");
  const [diet, setDiet] = useState<Diet>("any");
  const [stops, setStops] = useState(2);
  const [source, setSource] = useState<SourceMode>("auto");
  const [allowPartial, setAllowPartial] = useState(false);
  const [categories, setCategories] = useState<Category[]>(defaultCategories);
  const [loading, setLoading] = useState(false);
  const [slow, setSlow] = useState(false);
  const [error, setError] = useState("");
  const [retryDemo, setRetryDemo] = useState<boolean | null>(null);
  const [response, setResponse] = useState<ComboResponse | null>(null);
  const resultsHeading = useRef<HTMLHeadingElement>(null);
  const geoRevision = useRef(0);
  const pendingSearch = useRef<AbortController | null>(null);

  useEffect(() => {
    if (response) {
      resultsHeading.current?.focus({ preventScroll: true });
      resultsHeading.current?.scrollIntoView?.({ block: "start" });
    }
  }, [response]);

  useEffect(() => {
    const controller = new AbortController();
    setAreasError("");
    const timer = window.setTimeout(() => setAreasSlow(true), 4000);
    getDemoAreas(controller.signal).then((presets) => {
      if (!controller.signal.aborted) setAreas(presets);
    }).catch((problem) => {
      if (!controller.signal.aborted) setAreasError(readableError(problem));
    }).finally(() => {
      window.clearTimeout(timer);
      if (!controller.signal.aborted) setAreasSlow(false);
    });
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [areasRetry]);

  useEffect(() => () => {
    geoRevision.current += 1;
    pendingSearch.current?.abort();
  }, []);

  function chooseLocation(value: string) {
    geoRevision.current += 1;
    setLocating(false);
    setLocationChoice(value);
    setLocationMessage("");
    if (source === "demo" && !areas.some((area) => area.id === value)) setSource("auto");
  }

  function useDeviceLocation() {
    if (!navigator.geolocation) {
      setLocationMessage("Device location is unavailable. Choose a preset or enter coordinates.");
      return;
    }
    const revision = ++geoRevision.current;
    setLocating(true);
    setLocationMessage("");
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        if (revision !== geoRevision.current) return;
        setDevice({ latitude: coords.latitude, longitude: coords.longitude });
        chooseLocation("device");
        setLocationMessage("Device location selected.");
      },
      ({ code }) => {
        if (revision !== geoRevision.current) return;
        setLocating(false);
        setLocationMessage(code === 1
          ? "Location permission was denied. Choose a preset or enter coordinates."
          : "Your device location could not be found. Choose a preset or enter coordinates.");
      },
      { timeout: 8000, maximumAge: 60_000 },
    );
  }

  async function generate(event?: FormEvent, demo = false) {
    event?.preventDefault();
    if (pendingSearch.current) return;
    setError("");
    setRetryDemo(null);
    const amount = budget.trim();
    if (!demo && !validBudget(amount)) {
      setError("Enter a positive INR amount with up to two decimal places.");
      return;
    }
    const radiusMetres = Math.round(Number(radius) * 1000);
    if (!Number.isFinite(radiusMetres) || radiusMetres < 100 || radiusMetres > 20_000) {
      setError("Enter a search radius between 0.1 and 20 km.");
      return;
    }
    let location = locationChoice === "device" ? device : locationChoice === "manual"
      ? manualCoordinates(latitude, longitude)
      : areas.find((area) => area.id === locationChoice);
    if (!demo && !location && source !== "demo") {
      setError(locationChoice === "manual" ? "Enter valid latitude and longitude coordinates." : "Choose a search location first.");
      return;
    }

    const controller = new AbortController();
    pendingSearch.current = controller;
    setLoading(true);
    setSlow(false);
    const timer = window.setTimeout(() => setSlow(true), 4000);
    setResponse(null);
    try {
      if (demo || source === "demo") {
        const presets = areas.length ? areas : await getDemoAreas(controller.signal);
        const area = presets[0];
        if (!area) throw new Error("The demo preset is currently unavailable.");
        setAreas(presets);
        setAreasError("");
        chooseLocation(area.id);
        location = area;
        setSource("demo");
      }
      if (!location) return;
      const searchBudget = validBudget(amount) ? amount : "150";
      if (demo) setBudget(searchBudget);
      const result = await generateCombos({
        budget_inr: searchBudget,
        location: { latitude: location.latitude, longitude: location.longitude },
        radius_m: radiusMetres, categories, dietary_preference: diet, max_restaurants: stops,
        source_mode: demo ? "demo" : source,
        allow_partial: allowPartial,
        limit: 30,
      }, controller.signal);
      setResponse(result);
    } catch (problem) {
      if (!controller.signal.aborted) {
        setError(readableError(problem));
        setRetryDemo(demo);
      }
    } finally {
      window.clearTimeout(timer);
      pendingSearch.current = null;
      if (!controller.signal.aborted) setLoading(false);
    }
  }

  return (
    <div className={styles.shell}>
      <header className={styles.brandBar}>
        <a className={styles.brand} href="./" aria-label="BudgetBite home">
          <span className={styles.brandMark} aria-hidden="true" /> BudgetBite
        </a>
        <button type="button" className={styles.demoButton} disabled={loading} onClick={() => void generate(undefined, true)}>
          <span aria-hidden="true" className={styles.play} />Try Demo
        </button>
      </header>
      <main>
        <section className={styles.hero} aria-labelledby="page-title">
          <div className={styles.heroCopy}>
            <h1 id="page-title">A meal within<br /><em>your budget.</em></h1>
            <p>Build a combo from nearby menus, down to the last rupee.</p>
          </div>
          <div className={styles.heroImage} role="presentation" />
        </section>
        <div className={styles.workspace}>
          <form className={styles.formCard} onSubmit={(event) => void generate(event)} noValidate aria-label="Combo preferences">
            <h2>Build your combo</h2>
            <fieldset className={styles.formFields} disabled={loading}>
              <div className={styles.searchFields}>
                <div className={styles.field}>
                  <label htmlFor="budget">Your budget</label>
                  <div className={styles.budgetInput}>
                    <span aria-hidden="true">₹</span>
                    <input id="budget" inputMode="decimal" value={budget}
                      onChange={(event) => setBudget(event.target.value)} aria-label="Your budget in rupees" />
                  </div>
                </div>
                <div className={styles.field}>
                  <label htmlFor="location">Search location</label>
                  <select id="location" value={locationChoice} onChange={(event) => chooseLocation(event.target.value)}>
                    <option value="">Choose a location</option>
                    {areas.map((area) => <option key={area.id} value={area.id}>{area.name} (preset)</option>)}
                    {device && <option value="device">Current device location</option>}
                    <option value="manual">Enter coordinates manually</option>
                  </select>
                  <button type="button" className={styles.locationButton} disabled={locating} onClick={useDeviceLocation}>
                    <span aria-hidden="true">◎</span> {locating ? "Finding location…" : "Use my location"}
                  </button>
                  {locationMessage && <p className={styles.muted} role="status">{locationMessage}</p>}
                  {!areas.length && !loading && areasSlow && (
                    <p className={styles.muted} role="status">Loading preset locations. The server may be waking up.</p>
                  )}
                  {!areas.length && !loading && areasError && (
                    <div>
                      <p className={styles.error} role="alert">{areasError}</p>
                      <button type="button" className={styles.locationButton} onClick={() => setAreasRetry(areasRetry + 1)}>
                        Retry preset locations
                      </button>
                    </div>
                  )}
                  {(locationChoice === "device" || locationChoice === "manual") && source !== "demo" && (
                    <p className={styles.muted}>Live searches share the selected coordinates with IndiaRestros.</p>
                  )}
                  {locationChoice === "manual" && (
                    <div className={styles.twoColumns}>
                      <label>Latitude<input value={latitude} placeholder="20.2961" inputMode="decimal"
                        onChange={(event) => setLatitude(event.target.value)} /></label>
                      <label>Longitude<input value={longitude} placeholder="85.8245" inputMode="decimal"
                        onChange={(event) => setLongitude(event.target.value)} /></label>
                    </div>
                  )}
                </div>
              </div>
              <CategoryEditor value={categories} onChange={setCategories} />
              <details className={styles.filters}>
                <summary><span>Search options</span><small>{radius || "—"} km · {stops} {stops === 1 ? "stop" : "stops"}</small></summary>
                <div className={styles.twoColumns}>
                  <label>Radius (km)
                    <input type="number" min="0.1" max="20" step="0.1" value={radius}
                      onChange={(event) => setRadius(event.target.value)} />
                  </label>
                  <label>Maximum stops
                    <select value={stops} onChange={(event) => setStops(Number(event.target.value))}>
                      <option value={1}>1 restaurant</option><option value={2}>2 restaurants</option><option value={3}>3 restaurants</option>
                    </select>
                  </label>
                  <label>Dietary preference
                    <select value={diet} onChange={(event) => setDiet(event.target.value as Diet)}>
                      <option value="any">No preference</option>
                      <option value="vegetarian">Vegetarian only</option>
                      <option value="non_vegetarian">Non-vegetarian only</option>
                    </select>
                  </label>
                  <label>Data source
                    <select value={source} onChange={(event) => setSource(event.target.value as SourceMode)}>
                      <option value="auto">Auto</option><option value="live">Live</option><option value="demo">Demo</option>
                    </select>
                  </label>
                </div>
                {diet !== "any" && <p className={styles.muted}>Items with unknown dietary labels are excluded.</p>}
                <label className={styles.checkbox}>
                  <input type="checkbox" checked={allowPartial} onChange={(event) => setAllowPartial(event.target.checked)} />
                  Show partial combos if a complete combo is unavailable
                </label>
              </details>
              <div className={styles.actions}>
                <button className={styles.primary} type="submit" disabled={locating}>
                  {loading ? "Finding combos…" : "Generate combos"}
                </button>
              </div>
              {error && <p className={styles.error} role="alert">{error}</p>}
              {error && retryDemo !== null && (
                <button type="button" className={styles.locationButton} onClick={() => void generate(undefined, retryDemo)}>
                  Retry search
                </button>
              )}
            </fieldset>
          </form>
          {(loading || response) && <section className={styles.results} aria-labelledby="results-title" aria-busy={loading}>
            <h2 id="results-title" ref={resultsHeading} tabIndex={-1}>Your combos</h2>
            {loading && <p className={styles.empty} role="status">{slow
              ? "Still finding combos. The server may be waking up."
              : "Finding combos for your budget…"}
            </p>}
            {!loading && response && <ComboResults response={response} />}
          </section>}
        </div>
      </main>
    </div>
  );
}
