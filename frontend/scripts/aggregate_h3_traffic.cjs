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

function parseCsv(filePath) {
  const text = fs.readFileSync(filePath, "utf8");
  const lines = text.replace(/\r/g, "").split("\n").filter(Boolean);
  const headers = lines.shift().split(",");
  return lines.map((line) => {
    const values = line.split(",");
    return Object.fromEntries(headers.map((header, index) => [header, values[index]]));
  });
}

function haversineMeters(latitudeA, longitudeA, latitudeB, longitudeB) {
  const radians = Math.PI / 180;
  const latitudeDelta = (latitudeB - latitudeA) * radians;
  const longitudeDelta = (longitudeB - longitudeA) * radians;
  const lat1 = latitudeA * radians;
  const lat2 = latitudeB * radians;
  const a =
    Math.sin(latitudeDelta / 2) ** 2 +
    Math.cos(lat1) * Math.cos(lat2) * Math.sin(longitudeDelta / 2) ** 2;
  return 2 * EARTH_RADIUS_METERS * Math.asin(Math.sqrt(Math.min(1, Math.max(0, a))));
}

const gpsRows = parseCsv(GPS_PATH);
const storeRows = parseCsv(STORES_PATH);
const aggregates = new Map();

for (const store of storeRows) {
  const storeLatitude = Number(store.Latitude);
  const storeLongitude = Number(store.Longitude);
  for (const ping of gpsRows) {
    const latitude = Number(ping.Latitude);
    const longitude = Number(ping.Longitude);
    if (haversineMeters(latitude, longitude, storeLatitude, storeLongitude) > STORE_RADIUS_METERS) {
      continue;
    }
    const timestamp = ping.Timestamp;
    const visitDate = timestamp.slice(0, 10);
    const hour = Number(timestamp.slice(11, 13));
    const h3Index = h3.geoToH3(latitude, longitude, H3_RESOLUTION);
    const key = `${visitDate}|${hour}|${store.StoreID}|${h3Index}`;
    const current = aggregates.get(key) || {
      visit_date: visitDate,
      hour,
      store_id: store.StoreID,
      store_name: store.StoreName,
      h3_index: h3Index,
      total_gps_pings: 0,
      devices: new Set(),
    };
    current.total_gps_pings += 1;
    current.devices.add(ping.DeviceID);
    aggregates.set(key, current);
  }
}

const features = [];
for (const aggregate of aggregates.values()) {
  const boundary = h3.h3ToGeoBoundary(aggregate.h3_index);
  const coordinates = boundary.map(([latitude, longitude]) => [longitude, latitude]);
  coordinates.push(coordinates[0]);
  features.push({
    type: "Feature",
    geometry: { type: "Polygon", coordinates: [coordinates] },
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
  });
}

fs.mkdirSync(OUTPUT_DIRECTORY, { recursive: true });
const geojson = {
  type: "FeatureCollection",
  features,
  metadata: {
    h3_resolution: H3_RESOLUTION,
    store_radius_meters: STORE_RADIUS_METERS,
    timezone: "Asia/Kolkata",
    source: "Existing synthetic GPS CSV",
  },
};
fs.writeFileSync(
  path.join(OUTPUT_DIRECTORY, "h3_hourly_traffic.geojson"),
  JSON.stringify(geojson, null, 2) + "\n",
);

const csvLines = [
  "VisitDate,Hour,StoreID,StoreName,H3Index,TotalGPSPings,UniqueDevices",
];
for (const aggregate of aggregates.values()) {
  csvLines.push([
    aggregate.visit_date,
    aggregate.hour,
    aggregate.store_id,
    `"${aggregate.store_name.replace(/"/g, '""')}"`,
    aggregate.h3_index,
    aggregate.total_gps_pings,
    aggregate.devices.size,
  ].join(","));
}
fs.writeFileSync(
  path.join(OUTPUT_DIRECTORY, "h3_hourly_traffic.csv"),
  csvLines.join("\n") + "\n",
);

console.log("H3 resolution 8: average edge length is approximately 460 meters.");
console.log(`Hourly H3 features: ${features.length}`);
console.log(path.join(OUTPUT_DIRECTORY, "h3_hourly_traffic.geojson"));
