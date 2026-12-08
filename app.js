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

const pages = {
  overview: {
    label: "Overview",
    eyebrow: "VERIFIED LOCAL CALCULATION · 15 NOVEMBER 2026",
    method: "HAVERSINE 500 M",
    title: "Local activity at a glance",
    description: "Store catchment activity calculated from the local synthetic GPS dataset.",
  },
  locations: {
    label: "Locations",
    eyebrow: "STORE LOCATIONS",
    method: "500 M CATCHMENTS",
    title: "Store locations",
    description: "Explore store locations and their 500-meter catchments.",
  },
  mobility: {
    label: "Mobility",
    eyebrow: "HOURLY FOOTFALL",
    method: "PUNE LOCAL TIME",
    title: "Mobility patterns",
    description: "Review hourly GPS activity across the selected analysis day.",
  },
  reports: {
    label: "Reports",
    eyebrow: "LOCAL SYNTHETIC AUDIT · 15 NOVEMBER 2026",
    method: "VERIFIED SUMMARY",
    title: "Reports and insights",
    description: "Review the local visitor summary and export its analysis notes.",
  },
};

const pageLinks = [...document.querySelectorAll("[data-page-link]")];
const pageSections = [...document.querySelectorAll("[data-pages]")];
const primaryGrid = document.querySelector(".primary-grid");
const pageTitle = document.querySelector("[data-page-title]");
const pageEyebrow = document.querySelector("[data-page-eyebrow]");
const pageMethod = document.querySelector("[data-page-method]");
const pageDescription = document.querySelector("[data-page-description]");

function showCurrentPage() {
  const requestedPage = window.location.hash.slice(1).toLowerCase();
  const page = Object.prototype.hasOwnProperty.call(pages, requestedPage)
    ? requestedPage
    : "overview";
  const content = pages[page];

  pageLinks.forEach((link) => {
    const active = link.dataset.pageLink === page;
    link.classList.toggle("active", active);
    if (active) {
      link.setAttribute("aria-current", "page");
    } else {
      link.removeAttribute("aria-current");
    }
  });

  pageSections.forEach((section) => {
    section.hidden = !section.dataset.pages.split(/\s+/).includes(page);
  });

  primaryGrid.classList.toggle("single-panel", page !== "overview");
  pageTitle.textContent = content.title;
  pageEyebrow.textContent = content.eyebrow;
  pageMethod.textContent = content.method;
  pageDescription.textContent = content.description;
  document.querySelector(".breadcrumb strong").textContent = content.label;
  document.title = `GeoPulse — ${content.label}`;

  if (page !== "locations" && mapPanel.classList.contains("is-expanded")) {
    mapPanel.classList.remove("is-expanded");
    mapExpandButton.setAttribute("aria-expanded", "false");
    mapExpandButton.setAttribute("aria-label", "Expand activity map");
  }

  if (activityMap && (page === "overview" || page === "locations")) {
    window.requestAnimationFrame(() => activityMap.invalidateSize());
  }
}

window.addEventListener("hashchange", showCurrentPage);
showCurrentPage();
