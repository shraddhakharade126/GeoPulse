const periodSelect = document.querySelector("#period-select");
const periodLabels = { 1: "15 November 2026 · 24 hours" };
const periodMetrics = {
  1: {
    footfall: "54,439",
    area: "Viman Nagar Square",
    peak: "6–7 PM",
    dwell: "12",
  },
};

const hourlyMatchedPings = [625, 516, 434, 443, 622, 986, 1832, 3002, 3309, 3084, 1922, 1897, 3299, 3775, 3430, 2078, 2071, 4106, 4654, 4404, 4075, 1906, 1162, 807];

const mapElement = document.querySelector("#activity-map");
const mapPanel = document.querySelector(".map-panel");
const mapExpandButton = document.querySelector(".map-expand");
let activityMap = null;

if (window.L && mapElement) {
  activityMap = L.map(mapElement, { scrollWheelZoom: false }).setView([18.5204, 73.8567], 12);
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
  }).addTo(activityMap);

  [
    { name: "Viman Nagar Square", coordinates: [18.567, 73.914], level: "High", color: "#23876d", radius: 500, devices: 6393 },
    { name: "Seasons Market", coordinates: [18.515, 73.927], level: "High", color: "#23876d", radius: 500, devices: 5934 },
    { name: "Amanora Retail Park", coordinates: [18.519, 73.925], level: "High", color: "#23876d", radius: 500, devices: 4734 },
    { name: "Camp Central Shops", coordinates: [18.5196, 73.8553], level: "Medium", color: "#d4a449", radius: 500, devices: 4300 },
    { name: "Baner High Street", coordinates: [18.559, 73.786], level: "Medium", color: "#d4a449", radius: 500, devices: 3906 },
    { name: "Kothrud Arcade", coordinates: [18.506, 73.807], level: "Medium", color: "#d4a449", radius: 500, devices: 3014 },
    { name: "Phoenix East Market", coordinates: [18.562, 73.916], level: "Medium", color: "#d4a449", radius: 500, devices: 3009 },
    { name: "Koregaon Park Market", coordinates: [18.5362, 73.894], level: "Low", color: "#7e9eb6", radius: 500, devices: 2266 },
    { name: "Westend Mall", coordinates: [18.564, 73.812], level: "Low", color: "#7e9eb6", radius: 500, devices: 1492 },
    { name: "FC Road Plaza", coordinates: [18.5236, 73.8417], level: "Low", color: "#7e9eb6", radius: 500, devices: 1244 },
    { name: "Deccan Square", coordinates: [18.5165, 73.841], level: "Low", color: "#7e9eb6", radius: 500, devices: 1029 },
    { name: "Pavilion Market", coordinates: [18.536, 73.828], level: "Low", color: "#7e9eb6", radius: 500, devices: 960 },
  ].forEach(({ name, coordinates, level, color, radius, devices }) => {
    L.circle(coordinates, {
      radius,
      color,
      fillColor: color,
      fillOpacity: 0.18,
      weight: 1,
    })
      .bindPopup(`<strong>${name}</strong>${level} activity rank<br>${devices.toLocaleString()} unique matched devices<br>500 m catchment · synthetic data`)
      .addTo(activityMap);
  });
} else if (mapElement) {
  document.querySelector("#map-status").hidden = false;
}

mapExpandButton.addEventListener("click", () => {
  const expanded = mapPanel.classList.toggle("is-expanded");
  mapExpandButton.setAttribute("aria-expanded", String(expanded));
  mapExpandButton.setAttribute("aria-label", expanded ? "Collapse activity map" : "Expand activity map");
  if (activityMap) {
    window.requestAnimationFrame(() => activityMap.invalidateSize());
  }
});

const activityChart = document.querySelector(".activity-chart");
if (activityChart) {
  const width = 700;
  const height = 214;
  const maximum = Math.max(...hourlyMatchedPings);
  const points = hourlyMatchedPings.map((value, hour) => ({
    x: (hour / (hourlyMatchedPings.length - 1)) * width,
    y: height - (value / maximum) * (height - 18),
  }));
  const linePath = points.map((point, index) =>
    `${index === 0 ? "M" : "L"}${point.x.toFixed(1)} ${point.y.toFixed(1)}`
  ).join(" ");
  const areaPath = `${linePath} L${width} ${height} L0 ${height} Z`;
  activityChart.querySelector(".chart-line").setAttribute("d", linePath);
  activityChart.querySelector(".chart-area-fill").setAttribute("d", areaPath);
  const peakPoint = points[18];
  const chartPoint = activityChart.querySelector(".chart-point");
  chartPoint.setAttribute("cx", peakPoint.x.toFixed(1));
  chartPoint.setAttribute("cy", peakPoint.y.toFixed(1));
}

document.querySelector(".notice-close").addEventListener("click", () => {
  document.querySelector(".notice").hidden = true;
});

document.querySelector("#export-button").addEventListener("click", () => {
  const report = [
    "GeoPulse — Local synthetic footfall audit",
    "Reporting period: 15 November 2026 · 24 hours",
    "Matched GPS pings within 500 m: 54,439",
    "Matched source pings: 54.439% of 100,000",
    "Busiest store: Viman Nagar Square (6,393 unique devices)",
    "Peak matched hour: 18:00 (4,654 GPS pings)",
    "Store locations analyzed: 12",
    "Method: vectorized Haversine great-circle distance",
    "",
    "Note: Data is synthetic. This is an independent local calculation, not a Snowflake or dbt production result.",
  ].join("\n");
  const link = document.createElement("a");
  const reportUrl = URL.createObjectURL(new Blob([report], { type: "text/plain" }));
  link.href = reportUrl;
  link.download = "geopulse-local-footfall-audit.txt";
  document.body.append(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(reportUrl), 1000);
});
