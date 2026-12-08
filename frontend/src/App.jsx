import { useCallback, useEffect, useMemo, useState } from "react";
import { useDispatch } from "react-redux";
import { addDataToMap, removeDataset } from "@kepler.gl/actions";
import KeplerGl from "@kepler.gl/components";
import { processGeojson } from "@kepler.gl/processors";
import AutoSizer from "react-virtualized/dist/commonjs/AutoSizer";

const API_BASE = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");
const MAPBOX_TOKEN = import.meta.env.VITE_MAPBOX_TOKEN || "";
const TIME_PERIODS = [
  ["ALL_DAY", "All day"],
  ["MORNING", "Morning · 07:00–10:59"],
  ["EVENING", "Evening · 17:00–20:59"],
  ["OTHER", "Other hours"],
];
const DATASET_IDS = [
  "store-locations",
  "store-catchments",
  "hourly-footfall",
  "h3-hourly-traffic",
];

async function getJson(path) {
  const response = await fetch(`${API_BASE}${path}`);
  let body;
  try {
    body = await response.json();
  } catch {
    throw new Error(
      response.ok
        ? "The API returned an invalid response."
        : `API request failed (${response.status}); check that the backend is running.`,
    );
  }
  if (!response.ok) {
    throw new Error(body.error || `Request failed (${response.status}).`);
  }
  return body;
}

function queryString(filters, includeStore = true) {
  const params = new URLSearchParams();
  if (filters.startDate && filters.endDate) {
    params.set("start_date", filters.startDate);
    params.set("end_date", filters.endDate);
  }
  if (includeStore && filters.storeId) params.set("store_id", filters.storeId);
  if (filters.timePeriod) params.set("time_period", filters.timePeriod);
  return params.toString();
}

function formatPercent(value) {
  return value == null ? "—" : `${Number(value).toFixed(1)}%`;
}

function asFeatureCollection(stores, catchments, hourly, hexagons, storeId) {
  const visibleStores = stores.filter((store) => !storeId || store.store_id === storeId);
  const visibleCatchments = catchments.features.filter(
    (feature) => !storeId || feature.properties.store_id === storeId,
  );
  const storeFeatures = visibleStores.map((store) => ({
    type: "Feature",
    geometry: {
      type: "Point",
      coordinates: [Number(store.longitude), Number(store.latitude)],
    },
    properties: {
      store_id: store.store_id,
      store_name: store.store_name,
    },
  }));
  const footfallFeatures = hourly.map((row) => ({
    type: "Feature",
    geometry: {
      type: "Point",
      coordinates: [Number(row.longitude), Number(row.latitude)],
    },
    properties: {
      store_id: row.store_id,
      store_name: row.store_name,
      visit_date: row.visit_date,
      visit_hour: row.visit_hour,
      unique_visitors: Number(row.unique_visitors),
      total_gps_pings: Number(row.total_gps_pings),
    },
  }));
  const h3Features = hexagons?.features || [];
  return [
    {
      id: DATASET_IDS[0],
      label: "Snowflake store locations",
      features: storeFeatures,
    },
    {
      id: DATASET_IDS[1],
      label: "500 m store catchments",
      features: visibleCatchments,
    },
    {
      id: DATASET_IDS[2],
      label: "Hourly store footfall",
      features: footfallFeatures,
    },
    {
      id: DATASET_IDS[3],
      label: "Hourly H3 traffic",
      features: h3Features,
    },
  ];
}

function App() {
  const dispatch = useDispatch();
  const [stores, setStores] = useState([]);
  const [catchments, setCatchments] = useState(null);
  const [filters, setFilters] = useState({
    startDate: "",
    endDate: "",
    storeId: "",
    timePeriod: "ALL_DAY",
  });
  const [hourly, setHourly] = useState([]);
  const [visitors, setVisitors] = useState([]);
  const [overlaps, setOverlaps] = useState([]);
  const [hexagons, setHexagons] = useState(null);
  const [selectedHour, setSelectedHour] = useState(0);
  const [loading, setLoading] = useState(true);
  const [filterLoading, setFilterLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    Promise.all([getJson("/api/date-range"), getJson("/api/stores"), getJson("/api/catchments")])
      .then(([range, storeResponse, catchments]) => {
        if (!active) return;
        const availableEnd = range.data.max_date || "";
        const availableStart = range.data.min_date || availableEnd;
        const initialFilters = {
          startDate: availableEnd || availableStart,
          endDate: availableEnd,
          storeId: "",
          timePeriod: "ALL_DAY",
        };
        setStores(storeResponse.data);
        setCatchments(catchments);
        setFilters(initialFilters);
        setError("");
        if (availableEnd) {
          setLoading(false);
          loadFilteredData(initialFilters, storeResponse.data, catchments);
        } else {
          setLoading(false);
          setError("The hourly dbt mart has no dates yet. Build it in Snowflake, then reload.");
        }
      })
      .catch((requestError) => {
        if (!active) return;
        setError(requestError.message);
        setLoading(false);
      });

    return () => {
      active = false;
    };
  }, []);

  const loadFilteredData = useCallback(async (nextFilters, storeList, catchments, hour = selectedHour) => {
    setFilterLoading(true);
    setError("");
    try {
      const params = queryString(nextFilters);
      const h3Params = new URLSearchParams();
      if (nextFilters.startDate) h3Params.set("date", nextFilters.startDate);
      if (nextFilters.storeId) h3Params.set("store_id", nextFilters.storeId);
      h3Params.set("hour", String(hour));
      const [hourlyResponse, visitorResponse, overlapResponse, h3Response] = await Promise.all([
        getJson(`/api/footfall/hourly?${params}`),
        getJson(`/api/visitors/unique?${params}`),
        getJson(`/api/cannibalization?${params}`),
        getJson(`/api/hexagons?${h3Params.toString()}`),
      ]);
      setHourly(hourlyResponse.data);
      setVisitors(visitorResponse.data);
      setOverlaps(overlapResponse.data);
      setHexagons(h3Response);
      for (const id of DATASET_IDS) dispatch(removeDataset(id));

      const datasets = asFeatureCollection(
        storeList,
        catchments,
        hourlyResponse.data,
        h3Response,
        nextFilters.storeId,
      )
        .filter((dataset) => dataset.features.length > 0)
        .map((dataset) => ({
          info: { id: dataset.id, label: dataset.label },
          data: processGeojson({
            type: "FeatureCollection",
            features: dataset.features,
          }),
        }));

      if (datasets.length > 0) {
        dispatch(
          addDataToMap({
            datasets,
            options: { centerMap: true, readOnly: false },
            config: { mapStyle: { styleType: "light" } },
          }),
        );
      }
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setFilterLoading(false);
      setLoading(false);
    }
  }, [dispatch]);

  const updateFilter = (key, value) => {
    setFilters((current) => ({ ...current, [key]: value }));
  };

  const applyFilters = async (event) => {
    event.preventDefault();
    if (!filters.startDate || !filters.endDate) {
      setError("Choose both a start date and an end date.");
      return;
    }
    if (filters.startDate > filters.endDate) {
      setError("Start date must be on or before end date.");
      return;
    }
    setFilterLoading(true);
    try {
      if (!catchments) {
        throw new Error("Store catchments have not loaded yet. Reload the dashboard.");
      }
      await loadFilteredData(filters, stores, catchments);
    } catch (requestError) {
      setError(requestError.message);
      setFilterLoading(false);
    }
  };

  const hourlyTotals = useMemo(() => {
    const totals = Array.from({ length: 24 }, () => 0);
    for (const row of hourly) {
      const match = String(row.visit_hour).match(/[T ](\d{2}):/);
      const hour = match ? Number(match[1]) : -1;
      if (Number.isInteger(hour) && hour >= 0 && hour < 24) {
        totals[hour] += Number(row.total_gps_pings) || 0;
      }
    }
    return totals;
  }, [hourly]);

  const maxHourly = Math.max(1, ...hourlyTotals);
  const selectedVisitors = useMemo(
    () => visitors
      .filter((row) => !filters.storeId || row.store_id === filters.storeId)
      .sort((a, b) => Number(b.unique_visitors) - Number(a.unique_visitors))
      .slice(0, 8),
    [visitors, filters.storeId],
  );
  const visibleOverlaps = useMemo(
    () => overlaps
      .filter((row) => !filters.storeId
        || row.store_id_a === filters.storeId
        || row.store_id_b === filters.storeId)
      .sort((a, b) => Number(b.overlapping_visitors) - Number(a.overlapping_visitors))
      .slice(0, 8),
    [overlaps, filters.storeId],
  );

  return (
    <main className="dashboard">
      <header className="topbar">
        <a className="brand" href="/" aria-label="GeoPulse dashboard">
          <span className="brand-mark">G</span>
          <span>Geo<span className="brand-accent">Pulse</span></span>
        </a>
        <div className="data-status">
          <span className={`status-dot ${error ? "status-error" : ""}`} />
          {error ? "Data unavailable" : "Snowflake · dbt"}
        </div>
      </header>

      <section className="heading">
        <div>
          <p className="eyebrow">RETAIL MOBILITY ANALYTICS</p>
          <h1>Store visitor overlap</h1>
          <p className="subtitle">
            Explore store catchments, hourly footfall, and shared anonymized devices.
            Visitor overlap is not proof of sales cannibalization.
          </p>
        </div>
        <form className="filters" onSubmit={applyFilters}>
          <label>
            <span>From</span>
            <input
              aria-label="Start date"
              type="date"
              value={filters.startDate}
              onChange={(event) => updateFilter("startDate", event.target.value)}
            />
          </label>
          <label>
            <span>To</span>
            <input
              aria-label="End date"
              type="date"
              value={filters.endDate}
              onChange={(event) => updateFilter("endDate", event.target.value)}
            />
          </label>
          <label>
            <span>Store</span>
            <select
              aria-label="Store filter"
              value={filters.storeId}
              onChange={(event) => updateFilter("storeId", event.target.value)}
            >
              <option value="">All stores</option>
              {stores.map((store) => (
                <option key={store.store_id} value={store.store_id}>
                  {store.store_name}
                </option>
              ))}
            </select>
          </label>
          <label>
            <span>Period</span>
            <select
              aria-label="Time period filter"
              value={filters.timePeriod}
              onChange={(event) => updateFilter("timePeriod", event.target.value)}
            >
              {TIME_PERIODS.map(([value, label]) => (
                <option key={value} value={value}>{label}</option>
              ))}
            </select>
          </label>
          <button type="submit" disabled={filterLoading || loading}>
            {filterLoading ? "Loading…" : "Apply filters"}
          </button>
        </form>
      </section>

      {error && <div className="error-banner" role="alert">{error}</div>}
      {loading && <div className="loading-banner" role="status">Connecting to Snowflake data…</div>}

      <section className="content-grid">
        <article className="panel map-panel">
          <div className="panel-heading">
            <div>
              <h2>Geographic activity</h2>
              <p>Store points, 500 m catchments, and hourly aggregated store footfall</p>
            </div>
            {filterLoading && <span className="loading-label">Updating map…</span>}
          </div>
          <div className="map-frame">
            <AutoSizer>
              {({ height, width }) => (
                <KeplerGl
                  id="geopulse-map"
                  mapboxApiAccessToken={MAPBOX_TOKEN}
                  width={width}
                  height={height}
                />
              )}
            </AutoSizer>
            {!MAPBOX_TOKEN && (
              <div className="map-token-note">
                Add a public Mapbox token as <code>VITE_MAPBOX_TOKEN</code> to show the basemap.
              </div>
            )}
          </div>
          <div className="map-legend" aria-label="Map layers">
            <span><i className="legend-store" /> Stores</span>
            <span><i className="legend-catchment" /> 500 m catchments</span>
            <span><i className="legend-footfall" /> Hourly footfall</span>
            <span><i className="legend-h3" /> H3 traffic</span>
            <span className="legend-note">Use Kepler’s layer panel to toggle layers and legends.</span>
          </div>
          <div className="timeline">
            <div className="timeline-heading">
              <label htmlFor="hour-slider">24-hour traffic timeline</label>
              <strong>{String(selectedHour).padStart(2, "0")}:00</strong>
            </div>
            <input
              id="hour-slider"
              type="range"
              min="0"
              max="23"
              step="1"
              value={selectedHour}
              onChange={(event) => {
                const hour = Number(event.target.value);
                setSelectedHour(hour);
                if (catchments) loadFilteredData(filters, stores, catchments, hour);
              }}
              disabled={loading || filterLoading}
            />
          </div>
        </article>

        <article className="panel traffic-panel">
          <div className="panel-heading">
            <div>
              <h2>Hourly traffic</h2>
              <p>Store-hour GPS pings; overlapping catchments can match one ping to multiple stores</p>
            </div>
          </div>
          {hourly.length > 0 ? (
            <div className="hour-chart" role="img" aria-label="Hourly GPS ping totals from Snowflake">
              {hourlyTotals.map((count, hour) => (
                <div className="hour-column" key={hour} title={`${String(hour).padStart(2, "0")}:00 · ${count.toLocaleString()} pings`}>
                  <span className="hour-bar" style={{ height: `${(count / maxHourly) * 100}%` }} />
                  {hour % 4 === 0 && <span className="hour-label">{String(hour).padStart(2, "0")}</span>}
                </div>
              ))}
            </div>
          ) : (
            <div className="no-data" role="status">
              {error
                ? "Live hourly data is unavailable until the Snowflake API request succeeds."
                : "No hourly footfall rows match these filters."}
            </div>
          )}
          <div className="chart-caption">
            <span>00:00</span><strong>{hourly.length > 0
              ? `${hourly.reduce((sum, row) => sum + Number(row.total_gps_pings || 0), 0).toLocaleString()} pings`
              : "—"}</strong><span>23:00</span>
          </div>
          <p className="timezone-note">Timestamps are interpreted as Pune local time (Asia/Kolkata).</p>
        </article>
      </section>

      <section className="tables-grid">
        <article className="panel table-panel">
          <div className="panel-heading">
            <div>
              <h2>Daily unique visitors</h2>
              <p>Distinct devices per store and date · repeated GPS pings count once</p>
            </div>
          </div>
          <div className="table-scroll">
            <table>
              <thead><tr><th>Store</th><th>Date</th><th>Period</th><th>Unique visitors</th></tr></thead>
              <tbody>
                {selectedVisitors.map((row, index) => (
                  <tr key={`${row.store_id}-${row.visit_date}-${row.time_period}-${index}`}>
                    <td>{row.store_name}</td>
                    <td>{row.visit_date}</td>
                    <td>{row.time_period.replace("_", " ")}</td>
                    <td>{Number(row.unique_visitors).toLocaleString()}</td>
                  </tr>
                ))}
                {selectedVisitors.length === 0 && (
                  <tr><td className="empty-row" colSpan="4">No visitor rows for these filters.</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </article>

        <article className="panel table-panel">
          <div className="panel-heading">
            <div>
              <h2>Shared visitors between stores</h2>
              <p>Directional overlap uses each store’s distinct visitor count as its denominator</p>
            </div>
          </div>
          <div className="table-scroll">
            <table>
              <thead><tr><th>Store pair</th><th>Date · period</th><th>Shared</th><th>Overlap A / B</th></tr></thead>
              <tbody>
                {visibleOverlaps.map((row, index) => (
                  <tr key={`${row.store_id_a}-${row.store_id_b}-${row.visit_date}-${row.time_period}-${index}`}>
                    <td>{row.store_name_a} <span className="pair-separator">↔</span> {row.store_name_b}</td>
                    <td>{row.visit_date} · {row.time_period.replace("_", " ")}</td>
                    <td>{Number(row.overlapping_visitors).toLocaleString()}</td>
                    <td>{formatPercent(row.overlap_percent_a)} / {formatPercent(row.overlap_percent_b)}</td>
                  </tr>
                ))}
                {visibleOverlaps.length === 0 && (
                  <tr><td className="empty-row" colSpan="4">No store-pair overlaps for these filters.</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </article>
      </section>

      <footer>
        <span>GeoPulse · Hyper-local retail mobility analytics</span>
        <span>Snowflake dbt marts · Synthetic/anonymized device data · Visitor overlap only</span>
      </footer>
    </main>
  );
}

export default App;
