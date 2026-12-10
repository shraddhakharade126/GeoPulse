const fs = require("fs");
const path = require("path");
const h3 = require("h3-js");

const PROJECT_ROOT = path.resolve(__dirname, "../..");
const GPS_PATH = path.join(PROJECT_ROOT, "data", "gps_pings.csv");
const STORES_PATH = path.join(PROJECT_ROOT, "data", "store_locations.csv");
const OUTPUT_DIRECTORY = path.join(PROJECT_ROOT, "output", "h3");
const H3_RESOLUTION = 8;
const STORE_RADIUS_METERS = 500;
const EARTH_RADIUS_METERS = 6371008.8;
const TIMEZONE = "Asia/Kolkata";

function parseCsv(filePath) {
  const text = fs.readFileSync(filePath, "utf8").replace(/^\uFEFF/, "");
  const rows = [];
  let row = [];
  let field = "";
  let quoted = false;
  for (let index = 0; index < text.length; index += 1) {
    const character = text[index];
    if (quoted) {
      if (character === '"' && text[index + 1] === '"') {
        field += '"';
        index += 1;
      } else if (character === '"') {
        quoted = false;
      } else {
        field += character;
      }
    } else if (character === '"' && field === "") {
      quoted = true;
    } else if (character === ",") {
      row.push(field);
      field = "";
    } else if (character === "\n" || character === "\r") {
      if (character === "\r" && text[index + 1] === "\n") index += 1;
      row.push(field);
      if (row.some((value) => value !== "")) rows.push(row);
      row = [];
      field = "";
    } else {
      field += character;
    }
  }
  if (quoted) throw new Error(`Unclosed quoted field in ${filePath}`);
  if (field !== "" || row.length > 0) {
    row.push(field);
    if (row.some((value) => value !== "")) rows.push(row);
  }
  if (rows.length === 0) throw new Error(`CSV has no header: ${filePath}`);
  const headers = rows.shift();
  return rows.map((values, rowIndex) => {
    if (values.length !== headers.length) {
      throw new Error(
        `CSV row ${rowIndex + 2} has ${values.length} fields; expected ${headers.length}.`,
      );
    }
    return Object.fromEntries(headers.map((header, index) => [header, values[index]]));
  });
}

function validateGps(rows) {
  if (rows.length === 0) throw new Error("GPS dataset is empty.");
  const required = ["DeviceID", "Latitude", "Longitude", "Timestamp", "Location_Type"];
  const missingColumns = required.filter(
    (column) => !Object.prototype.hasOwnProperty.call(rows[0], column),
  );
  if (missingColumns.length) {
    throw new Error(`GPS dataset is missing columns: ${missingColumns.join(", ")}`);
  }
  const keys = new Set();
  let missingValues = 0;
  let invalidCoordinates = 0;
  let duplicateRecords = 0;
  for (const [index, ping] of rows.entries()) {
    if (required.some((column) => ping[column].trim() === "")) missingValues += 1;
    const latitude = Number(ping.Latitude);
    const longitude = Number(ping.Longitude);
    if (
      !Number.isFinite(latitude) ||
      !Number.isFinite(longitude) ||
      latitude < -90 ||
      latitude > 90 ||
      longitude < -180 ||
      longitude > 180
    ) {
      invalidCoordinates += 1;
    }
    if (!/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$/.test(ping.Timestamp)) {
      missingValues += 1;
    } else {
      const timestamp = new Date(`${ping.Timestamp.replace(" ", "T")}Z`);
      if (
        Number.isNaN(timestamp.getTime()) ||
        timestamp.toISOString().slice(0, 19).replace("T", " ") !== ping.Timestamp
      ) {
        missingValues += 1;
      }
    }
    const key = `${ping.DeviceID}\u0000${ping.Timestamp}`;
    if (keys.has(key)) duplicateRecords += 1;
    keys.add(key);
    if (index > Number.MAX_SAFE_INTEGER) throw new Error("Unexpected GPS row count.");
  }
  const errors = [];
  if (missingValues) errors.push(`${missingValues} missing or invalid required values`);
  if (invalidCoordinates) errors.push(`${invalidCoordinates} invalid coordinates`);
  if (duplicateRecords) errors.push(`${duplicateRecords} duplicate device/timestamp records`);
  if (errors.length) throw new Error(`GPS validation failed: ${errors.join("; ")}`);
}

function cellGeometry(h3Index) {
  const boundary = h3.h3ToGeoBoundary(h3Index);
  const coordinates = boundary.map(([latitude, longitude]) => [longitude, latitude]);
  coordinates.push(coordinates[0]);
  return { type: "Polygon", coordinates: [coordinates] };
}

function addAggregate(map, key, h3Index, ping, date = "", hour = "", timestamp = "") {
  let aggregate = map.get(key);
  if (!aggregate) {
    const [latitude, longitude] = h3.h3ToGeo(h3Index);
    aggregate = {
      h3_index: h3Index,
      latitude,
      longitude,
      timestamp,
      date,
      hour,
      total_pings: 0,
      devices: new Set(),
    };
    map.set(key, aggregate);
  }
  aggregate.total_pings += 1;
  aggregate.devices.add(ping.DeviceID);
}

function publicAggregate(aggregate) {
  return {
    h3_index: aggregate.h3_index,
    latitude: aggregate.latitude,
    longitude: aggregate.longitude,
    timestamp: aggregate.timestamp,
    date: aggregate.date,
    hour: aggregate.hour,
    total_pings: aggregate.total_pings,
    unique_devices: aggregate.devices.size,
    geometry: cellGeometry(aggregate.h3_index),
  };
}

function csvEscape(value) {
  const text = value === null || value === undefined ? "" : String(value);
  return /[",\r\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

function writeCellDataset(name, aggregates) {
  const columns = [
    "h3_index",
    "latitude",
    "longitude",
    "timestamp",
    "date",
    "hour",
    "total_pings",
    "unique_devices",
    "geometry",
  ];
  const records = [...aggregates.values()]
    .map(publicAggregate)
    .sort((left, right) =>
      `${left.date}|${left.hour}|${left.h3_index}`.localeCompare(
        `${right.date}|${right.hour}|${right.h3_index}`,
      ),
    );
  const csv = [
    columns.join(","),
    ...records.map((record) =>
      columns.map((column) => csvEscape(
        column === "geometry" ? JSON.stringify(record.geometry) : record[column],
      )).join(","),
    ),
  ].join("\n");
  fs.writeFileSync(
    path.join(OUTPUT_DIRECTORY, `h3_cell_${name}_traffic.csv`),
    `${csv}\n`,
    "utf8",
  );
  fs.writeFileSync(
    path.join(OUTPUT_DIRECTORY, `h3_cell_${name}_traffic.geojson`),
    `${JSON.stringify({
      type: "FeatureCollection",
      features: records.map((record) => ({
        type: "Feature",
        geometry: record.geometry,
        properties: {
          h3_index: record.h3_index,
          h3_resolution: H3_RESOLUTION,
          latitude: record.latitude,
          longitude: record.longitude,
          timestamp: record.timestamp || null,
          date: record.date || null,
          hour: record.hour === "" ? null : record.hour,
          total_pings: record.total_pings,
          unique_devices: record.unique_devices,
        },
      })),
      metadata: {
        h3_resolution: H3_RESOLUTION,
        timezone: TIMEZONE,
        source: "Existing GPS CSV",
      },
    }, null, 2)}\n`,
    "utf8",
  );
  return records.length;
}

function haversineMeters(latitudeA, longitudeA, latitudeB, longitudeB) {
  const radians = Math.PI / 180;
  const latitudeDelta = (latitudeB - latitudeA) * radians;
  const longitudeDelta = (longitudeB - longitudeA) * radians;
  const latitude1 = latitudeA * radians;
  const latitude2 = latitudeB * radians;
  const a =
    Math.sin(latitudeDelta / 2) ** 2 +
    Math.cos(latitude1) * Math.cos(latitude2) * Math.sin(longitudeDelta / 2) ** 2;
  return 2 * EARTH_RADIUS_METERS * Math.asin(Math.sqrt(Math.min(1, Math.max(0, a))));
}

function writeDashboardOutputs(gpsRows, storeRows) {
  const aggregates = new Map();
  let matchedRows = 0;
  for (const store of storeRows) {
    const storeLatitude = Number(store.Latitude);
    const storeLongitude = Number(store.Longitude);
    if (
      !Number.isFinite(storeLatitude) ||
      !Number.isFinite(storeLongitude) ||
      storeLatitude < -90 ||
      storeLatitude > 90 ||
      storeLongitude < -180 ||
      storeLongitude > 180
    ) {
      throw new Error(`Store ${store.StoreID} has invalid coordinates.`);
    }
    for (const ping of gpsRows) {
      const latitude = Number(ping.Latitude);
      const longitude = Number(ping.Longitude);
      if (
        haversineMeters(latitude, longitude, storeLatitude, storeLongitude) >
        STORE_RADIUS_METERS
      ) {
        continue;
      }
      matchedRows += 1;
      const date = ping.Timestamp.slice(0, 10);
      const hour = Number(ping.Timestamp.slice(11, 13));
      const h3Index = h3.geoToH3(latitude, longitude, H3_RESOLUTION);
      const key = `${date}|${hour}|${store.StoreID}|${h3Index}`;
      let aggregate = aggregates.get(key);
      if (!aggregate) {
        aggregate = {
          visit_date: date,
          hour,
          store_id: store.StoreID,
          store_name: store.StoreName,
          h3_index: h3Index,
          total_gps_pings: 0,
          devices: new Set(),
        };
        aggregates.set(key, aggregate);
      }
      aggregate.total_gps_pings += 1;
      aggregate.devices.add(ping.DeviceID);
    }
  }

  const features = [...aggregates.values()].map((aggregate) => ({
    type: "Feature",
    geometry: cellGeometry(aggregate.h3_index),
    properties: {
      h3_index: aggregate.h3_index,
      h3_resolution: H3_RESOLUTION,
      visit_date: aggregate.visit_date,
      hour: aggregate.hour,
      store_id: aggregate.store_id,
      store_name: aggregate.store_name,
      total_gps_pings: aggregate.total_gps_pings,
      unique_devices: aggregate.devices.size,
    },
  }));
  const lines = [
    "VisitDate,Hour,StoreID,StoreName,H3Index,TotalGPSPings,UniqueDevices",
    ...[...aggregates.values()].map((aggregate) =>
      [
        aggregate.visit_date,
        aggregate.hour,
        aggregate.store_id,
        aggregate.store_name,
        aggregate.h3_index,
        aggregate.total_gps_pings,
        aggregate.devices.size,
      ].map(csvEscape).join(","),
    ),
  ];
  fs.writeFileSync(
    path.join(OUTPUT_DIRECTORY, "h3_hourly_traffic.csv"),
    `${lines.join("\n")}\n`,
    "utf8",
  );
  fs.writeFileSync(
    path.join(OUTPUT_DIRECTORY, "h3_hourly_traffic.geojson"),
    `${JSON.stringify({
      type: "FeatureCollection",
      features,
      metadata: {
        h3_resolution: H3_RESOLUTION,
        store_radius_meters: STORE_RADIUS_METERS,
        timezone: TIMEZONE,
        source: "Existing synthetic GPS CSV",
      },
    }, null, 2)}\n`,
    "utf8",
  );
  return { matchedRows, featureCount: features.length };
}

function main() {
  const gpsRows = parseCsv(GPS_PATH);
  validateGps(gpsRows);
  const storeRows = parseCsv(STORES_PATH);
  const hourly = new Map();
  const daily = new Map();
  const total = new Map();
  const h3Indexes = new Set();

  for (const ping of gpsRows) {
    const latitude = Number(ping.Latitude);
    const longitude = Number(ping.Longitude);
    const h3Index = h3.geoToH3(latitude, longitude, H3_RESOLUTION);
    if (!h3.h3IsValid(h3Index)) {
      throw new Error(`H3 returned an invalid cell for source row ${ping.DeviceID}.`);
    }
    h3Indexes.add(h3Index);
    const date = ping.Timestamp.slice(0, 10);
    const hour = Number(ping.Timestamp.slice(11, 13));
    const timestamp = `${date} ${String(hour).padStart(2, "0")}:00:00`;
    addAggregate(hourly, `${date}|${hour}|${h3Index}`, h3Index, ping, date, hour, timestamp);
    addAggregate(daily, `${date}|${h3Index}`, h3Index, ping, date);
    addAggregate(total, h3Index, h3Index, ping);
  }

  let missingIndexes = 0;
  for (const cell of h3Indexes) {
    if (!h3.h3IsValid(cell)) missingIndexes += 1;
  }
  const hourlyPings = [...hourly.values()].reduce((sum, item) => sum + item.total_pings, 0);
  const dailyPings = [...daily.values()].reduce((sum, item) => sum + item.total_pings, 0);
  const totalPings = [...total.values()].reduce((sum, item) => sum + item.total_pings, 0);
  if (hourlyPings !== gpsRows.length || dailyPings !== gpsRows.length || totalPings !== gpsRows.length) {
    throw new Error(
      `Aggregate count mismatch: source=${gpsRows.length}, hourly=${hourlyPings}, ` +
      `daily=${dailyPings}, total=${totalPings}.`,
    );
  }
  if (missingIndexes) throw new Error(`${missingIndexes} missing or invalid H3 indexes.`);

  fs.mkdirSync(OUTPUT_DIRECTORY, { recursive: true });
  const hourlyRows = writeCellDataset("hourly", hourly);
  const dailyRows = writeCellDataset("daily", daily);
  const totalRows = writeCellDataset("total", total);
  const dashboard = writeDashboardOutputs(gpsRows, storeRows);
  const report = {
    status: "passed",
    source: "data/gps_pings.csv",
    source_rows: gpsRows.length,
    unique_devices: new Set(gpsRows.map((ping) => ping.DeviceID)).size,
    invalid_coordinates: 0,
    missing_h3_indexes: missingIndexes,
    duplicate_device_timestamp_records: 0,
    hourly_aggregate_rows: hourlyRows,
    daily_aggregate_rows: dailyRows,
    total_cell_rows: totalRows,
    hourly_total_pings: hourlyPings,
    daily_total_pings: dailyPings,
    total_pings: totalPings,
    h3_resolution: H3_RESOLUTION,
    resolution_rationale:
      "Resolution 8 has an average edge length of about 461 m and average cell area of about 0.737 km2; it provides local retail-scale visualization while remaining comparable to the existing 500 m store catchments.",
    timezone: TIMEZONE,
    dashboard_store_matched_rows: dashboard.matchedRows,
  };
  fs.writeFileSync(
    path.join(OUTPUT_DIRECTORY, "h3_validation_report.json"),
    `${JSON.stringify(report, null, 2)}\n`,
    "utf8",
  );

  console.log(`H3 resolution ${H3_RESOLUTION}: ${report.resolution_rationale}`);
  console.log(
    `Validated GPS rows: ${gpsRows.length.toLocaleString()}; ` +
    `hourly=${hourlyRows.toLocaleString()}, daily=${dailyRows.toLocaleString()}, ` +
    `total cells=${totalRows.toLocaleString()}; input count reconciliation passed.`,
  );
  console.log(
    `Preserved store-filtered dashboard output: ${dashboard.featureCount.toLocaleString()} ` +
    `features from ${dashboard.matchedRows.toLocaleString()} GPS/store matches.`,
  );
  console.log(path.join(OUTPUT_DIRECTORY, "h3_validation_report.json"));
}

main();
