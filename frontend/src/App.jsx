import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useDispatch, useSelector } from "react-redux";
import {
  addDataToMap,
  layerConfigChange,
  layerVisConfigChange,
  layerVisualChannelConfigChange,
  removeDataset,
  updateMap,
} from "@kepler.gl/actions";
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
const H3_DATASET_ID = DATASET_IDS[3];
const EMPTY_LAYERS = [];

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

function asFeatureCollection(stores, catchments, hourly, h3Features, storeId) {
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
      label: "3D H3 traffic",
      features: h3Features,
    },
  ];
}

function normalizeH3Features(featureCollection) {
  return {
    ...featureCollection,
    features: (featureCollection.features || []).map((feature) => {
      const properties = feature.properties || {};
      return {
        ...feature,
        properties: {
          ...properties,
          h3_index: properties.h3_index,
          h3_resolution: Number(
            properties.h3_resolution ?? featureCollection.metadata?.h3_resolution,
          ),
          date: properties.date || properties.visit_date,
          hour: Number(properties.hour),
          total_pings: Number(properties.total_pings ?? properties.total_gps_pings),
          unique_devices: Number(properties.unique_devices),
        },
      };
    }),
  };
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
    h3Scope: "all",
  });
  const [hourly, setHourly] = useState([]);
  const [visitors, setVisitors] = useState([]);
  const [overlaps, setOverlaps] = useState([]);
  const [mapData, setMapData] = useState(null);
  const [selectedHour, setSelectedHour] = useState(0);
  const [trafficFloor, setTrafficFloor] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [loading, setLoading] = useState(true);
  const [filterLoading, setFilterLoading] = useState(false);
  const [error, setError] = useState("");
  const mapCentered = useRef(false);
  const mapTilted = useRef(false);
  const configuredH3LayerId = useRef("");
  const keplerLayers = useSelector(
    (state) => state.keplerGl?.["geopulse-map"]?.visState?.layers || EMPTY_LAYERS,
  );
  const h3Dataset = useSelector(
    (state) => state.keplerGl?.["geopulse-map"]?.visState?.datasets?.[H3_DATASET_ID] || null,
  );
  const h3TrafficField = useSelector(
    (state) => state.keplerGl?.["geopulse-map"]?.visState?.datasets?.[H3_DATASET_ID]?.fields
      ?.find((field) => field.name === "total_pings") || null,
  );
  const clickedFeature = useSelector(
    (state) => state.keplerGl?.["geopulse-map"]?.visState?.clicked?.object,
  );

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
          h3Scope: "all",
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

  const loadFilteredData = useCallback(async (nextFilters, storeList, catchments) => {
    setFilterLoading(true);
    setError("");
    try {
      const params = queryString(nextFilters);
      const h3Params = new URLSearchParams();
      if (nextFilters.startDate) h3Params.set("date", nextFilters.startDate);
      if (nextFilters.h3Scope === "store" && nextFilters.storeId) {
        h3Params.set("store_id", nextFilters.storeId);
      }
      const h3Path = nextFilters.h3Scope === "store"
        ? `/api/hexagons?${h3Params.toString()}`
        : `/api/h3/cells?${h3Params.toString()}`;
      const [hourlyResponse, visitorResponse, overlapResponse, h3Response] = await Promise.all([
        getJson(`/api/footfall/hourly?${params}`),
        getJson(`/api/visitors/unique?${params}`),
        getJson(`/api/cannibalization?${params}`),
        getJson(h3Path),
      ]);
      setHourly(hourlyResponse.data);
      setVisitors(visitorResponse.data);
      setOverlaps(overlapResponse.data);
      setMapData({
        stores: storeList,
        catchments,
        hourly: hourlyResponse.data,
        h3: normalizeH3Features(h3Response),
        storeId: nextFilters.storeId,
        h3Scope: nextFilters.h3Scope,
        date: nextFilters.startDate,
      });
      setTrafficFloor(0);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setFilterLoading(false);
      setLoading(false);
    }
  }, []);

  const allH3Features = mapData?.h3.features || [];
  const hourH3Features = useMemo(
    () => allH3Features.filter((feature) => feature.properties.hour === selectedHour),
    [allH3Features, selectedHour],
  );
  const visibleH3Features = useMemo(
    () => hourH3Features.filter(
      (feature) => feature.properties.total_pings >= trafficFloor,
    ),
    [hourH3Features, trafficFloor],
  );
  const maxTraffic = allH3Features.reduce(
    (maximum, feature) => Math.max(maximum, feature.properties.total_pings || 0),
    0,
  );
  const visiblePings = visibleH3Features.reduce(
    (sum, feature) => sum + feature.properties.total_pings,
    0,
  );
  const cellDeviceCounts = visibleH3Features.reduce(
    (sum, feature) => sum + feature.properties.unique_devices,
    0,
  );
  const clickedCellIndex = clickedFeature?.properties?.h3_index;
  const selectedCellProperties = visibleH3Features.find(
    (feature) => feature.properties.h3_index === clickedCellIndex,
  )?.properties;

  useEffect(() => {
    if (!mapData) return;
    const datasets = asFeatureCollection(
      mapData.stores,
      mapData.catchments,
      mapData.hourly,
      visibleH3Features,
      mapData.storeId,
    )
      .filter((dataset) => dataset.features.length > 0)
      .map((dataset) => ({
        info: { id: dataset.id, label: dataset.label },
        data: processGeojson({
          type: "FeatureCollection",
          features: dataset.features,
        }),
      }));

    for (const id of DATASET_IDS) dispatch(removeDataset(id));
    if (datasets.length > 0) {
      dispatch(
        addDataToMap({
          datasets,
          options: { centerMap: !mapCentered.current, readOnly: false },
          config: { mapStyle: { styleType: "light" } },
        }),
      );
      mapCentered.current = true;
    }
  }, [dispatch, mapData, visibleH3Features]);

  useEffect(() => {
    const h3Layer = keplerLayers.find(
      (candidate) => candidate.config.dataId === H3_DATASET_ID
        && candidate.type === "geojson",
    );
    if (!h3Layer) {
      configuredH3LayerId.current = "";
      return;
    }
    for (const layer of keplerLayers) {
      if (
        layer.config.dataId === H3_DATASET_ID
        && layer.type !== "geojson"
        && layer.config.isVisible
      ) {
        dispatch(layerConfigChange(layer, { isVisible: false }));
      }
    }
    if (configuredH3LayerId.current === h3Layer.id) return;
    if (!h3Dataset) return;
    if (!h3TrafficField) {
      setError("The H3 dataset is missing its total_pings field.");
      return;
    }

    if (h3Layer.config.colorField?.name !== "total_pings") {
      dispatch(
        layerVisualChannelConfigChange(
          h3Layer,
          {
            colorField: h3TrafficField,
            colorScale: "quantile",
          },
          "color",
        ),
      );
      return;
    }
    if (!h3Layer.config.visConfig.enable3d) {
      dispatch(
        layerVisConfigChange(h3Layer, {
          enable3d: true,
          elevationScale: 4,
          heightRange: [20, 900],
          opacity: 0.84,
          stroked: true,
          thickness: 0.45,
        }),
      );
      return;
    }
    if (h3Layer.config.heightField?.name !== "total_pings") {
      dispatch(
        layerVisualChannelConfigChange(
          h3Layer,
          {
            heightField: h3TrafficField,
            heightScale: "linear",
          },
          "height",
        ),
      );
      return;
    }
    configuredH3LayerId.current = h3Layer.id;
    if (!mapTilted.current) {
      dispatch(updateMap({ pitch: 42, bearing: -12 }, 0));
      mapTilted.current = true;
    }
  }, [dispatch, h3Dataset, h3TrafficField, keplerLayers]);

  useEffect(() => {
    if (!isPlaying) return undefined;
    const timer = window.setInterval(() => {
      setSelectedHour((hour) => (hour === 23 ? 0 : hour + 1));
    }, 850);
    return () => window.clearInterval(timer);
  }, [isPlaying]);

  const updateFilter = (key, value) => {
    setFilters((current) => ({ ...current, [key]: value }));
  };

  const applyFilters = async (event) => {
    event.preventDefault();
    setIsPlaying(false);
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
          {error ? "Data unavailable" : "Snowflake · dbt · H3"}
        </div>
      </header>

      <section className="heading">
        <div>
          <p className="eyebrow">RETAIL MOBILITY ANALYTICS</p>
          <h1>Hyper-local traffic explorer</h1>
          <p className="subtitle">
            Explore hourly GPS activity across H3 cells, stores, and 500 m
            catchments. Device counts are anonymized and are not sales estimates.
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
          <label>
            <span>H3 traffic source</span>
            <select
              aria-label="H3 traffic source"
              value={filters.h3Scope}
              onChange={(event) => updateFilter("h3Scope", event.target.value)}
            >
              <option value="all">All GPS pings</option>
              <option value="store">Store-matched pings</option>
            </select>
          </label>
          <button type="submit" disabled={filterLoading || loading}>
            {filterLoading ? "Loading…" : "Apply filters"}
          </button>
        </form>
      </section>

      {error && <div className="error-banner" role="alert">{error}</div>}
      {loading && <div className="loading-banner" role="status">Connecting to Snowflake and H3 data…</div>}

      <section className="kpi-grid" aria-label="Selected hour H3 traffic">
        <article className="kpi-card">
          <span>H3 pings at {String(selectedHour).padStart(2, "0")}:00</span>
          <strong>{mapData ? visiblePings.toLocaleString() : "—"}</strong>
          <small>{trafficFloor ? `Cells with at least ${trafficFloor} pings` : "From current H3 source"}</small>
        </article>
        <article className="kpi-card">
          <span>Visible H3 cells</span>
          <strong>{mapData ? visibleH3Features.length.toLocaleString() : "—"}</strong>
          <small>Resolution {mapData?.h3.metadata?.h3_resolution ?? "—"}</small>
        </article>
        <article className="kpi-card">
          <span>Cell-level unique devices</span>
          <strong>{mapData ? cellDeviceCounts.toLocaleString() : "—"}</strong>
          <small>A device may appear in multiple cells</small>
        </article>
        <article className="kpi-card">
          <span>H3 data date</span>
          <strong>{mapData?.date || "—"}</strong>
          <small>{mapData?.h3Scope === "all" ? "Whole GPS dataset" : "Store-matched pings"}</small>
        </article>
      </section>

      <section className="content-grid">
        <article className="panel map-panel">
          <div className="panel-heading">
            <div>
              <h2>3D H3 traffic map</h2>
              <p>Extruded cell boundaries are colored and scaled by actual hourly GPS ping counts</p>
            </div>
            {filterLoading && <span className="loading-label">Updating map…</span>}
          </div>
          <div className="map-data-controls">
            <div className="resolution-badge">
              H3 resolution {mapData?.h3.metadata?.h3_resolution ?? "—"}
              <span>Only resolution available in this dataset</span>
            </div>
            <label className="intensity-control" htmlFor="traffic-floor">
              <span>Minimum pings per cell <strong>{trafficFloor.toLocaleString()}</strong></span>
              <input
                id="traffic-floor"
                aria-label="Minimum H3 cell pings"
                type="range"
                min="0"
                max={Math.max(1, maxTraffic)}
                step="1"
                value={Math.min(trafficFloor, Math.max(1, maxTraffic))}
                onChange={(event) => setTrafficFloor(Number(event.target.value))}
                disabled={!mapData || filterLoading}
              />
            </label>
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
          <div className="map-legend" aria-label="Map layer and traffic intensity legend">
            <span><i className="legend-store" /> Stores</span>
            <span><i className="legend-catchment" /> 500 m catchments</span>
            <span><i className="legend-footfall" /> Hourly footfall</span>
            <span><i className="legend-h3" /> H3 cells · height and color = pings</span>
            <span className="traffic-ramp" aria-label="Low to high H3 ping intensity" />
            <span className="legend-note">Hover or click a cell for its H3 index, pings, and unique devices.</span>
          </div>
          {selectedCellProperties && (
            <div className="cell-details" aria-live="polite">
              <strong>Selected H3 cell</strong>
              <span>{selectedCellProperties.h3_index}</span>
              <span>{Number(selectedCellProperties.total_pings).toLocaleString()} pings</span>
              <span>{Number(selectedCellProperties.unique_devices).toLocaleString()} unique devices</span>
              <span>{selectedCellProperties.date} · {String(selectedCellProperties.hour).padStart(2, "0")}:00</span>
            </div>
          )}
          <div className="timeline">
            <div className="timeline-heading">
              <label htmlFor="hour-slider">Hourly H3 traffic · 00:00–23:00</label>
              <strong>{String(selectedHour).padStart(2, "0")}:00</strong>
            </div>
            <input
              id="hour-slider"
              type="range"
              min="0"
              max="23"
              step="1"
              value={selectedHour}
              aria-label="Hour of day"
              onChange={(event) => {
                const hour = Number(event.target.value);
                setSelectedHour(hour);
              }}
              disabled={loading || filterLoading || !mapData}
            />
            <div className="playback-controls">
              <button
                type="button"
                onClick={() => setIsPlaying(true)}
                disabled={!mapData || filterLoading || isPlaying}
                aria-label="Play hourly traffic animation"
              >
                Play
              </button>
              <button
                type="button"
                onClick={() => setIsPlaying(false)}
                disabled={!isPlaying}
                aria-label="Pause hourly traffic animation"
              >
                Pause
              </button>
              <button
                type="button"
                onClick={() => {
                  setIsPlaying(false);
                  setSelectedHour(0);
                  setTrafficFloor(0);
                }}
                disabled={!mapData || (selectedHour === 0 && trafficFloor === 0 && !isPlaying)}
                aria-label="Reset hourly traffic animation"
              >
                Reset
              </button>
              <span>{isPlaying ? "Playing hourly records" : "Paused"}</span>
            </div>
            {mapData?.h3Scope === "all" && (
              <p className="scope-note">
                The selected date uses its actual H3 hour records. Changing hour filters the loaded
                day locally; playback does not fabricate or interpolate values.
              </p>
            )}
          </div>
        </article>

        <article className="panel traffic-panel">
          <div className="panel-heading">
            <div>
              <h2>Store footfall · hourly</h2>
              <p>Store-hour GPS pings; overlapping catchments can match one ping to multiple stores</p>
            </div>
          </div>
          {hourly.length > 0 ? (
            <div className="hour-chart" role="img" aria-label="Hourly GPS ping totals from Snowflake">
              {hourlyTotals.map((count, hour) => (
                <div className={`hour-column ${hour === selectedHour ? "hour-column-selected" : ""}`} key={hour} title={`${String(hour).padStart(2, "0")}:00 · ${count.toLocaleString()} pings`}>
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
              ? `${hourly.reduce((sum, row) => sum + Number(row.total_gps_pings || 0), 0).toLocaleString()} store-ping matches`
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
