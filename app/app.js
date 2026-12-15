const DATA_ROOT = "data/";

const map = L.map("map", { worldCopyJump: true }).setView([20, 0], 2);
L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
  maxZoom: 19,
}).addTo(map);

const markersLayer = L.layerGroup().addTo(map);
let activeTrackLayer = null;
let activeListItem = null;

const statusEl = document.getElementById("status");
const listEl = document.getElementById("flight-list");
const startInput = document.getElementById("start-date");
const endInput = document.getElementById("end-date");
const applyBtn = document.getElementById("apply-range");
const searchBox = document.getElementById("search-box");
const showNonBalloon = document.getElementById("show-nonballoon");
const settingsToggle = document.getElementById("settings-toggle");
const settingsPanel = document.getElementById("settings");
const formatSelect = document.getElementById("download-format");

const SETTINGS_KEY = "balloon-history.settings";
const settings = Object.assign(
  { downloadFormat: "geojson", showNonBalloon: false },
  JSON.parse(localStorage.getItem(SETTINGS_KEY) || "{}")
);
function saveSettings() {
  localStorage.setItem(SETTINGS_KEY, JSON.stringify(settings));
}
formatSelect.value = settings.downloadFormat;
showNonBalloon.checked = settings.showNonBalloon;

let currentRangeFeatures = [];

function fmtTime(epochSeconds) {
  return new Date(epochSeconds * 1000).toISOString().replace("T", " ").replace(".000Z", "Z");
}

function fmtDuration(startSeconds, endSeconds) {
  const totalMin = Math.round((endSeconds - startSeconds) / 60);
  const h = Math.floor(totalMin / 60);
  const m = totalMin % 60;
  return h > 0 ? `${h}h ${m}m` : `${m}m`;
}

async function fetchJSON(path) {
  const resp = await fetch(path);
  if (!resp.ok) throw new Error(`failed to fetch ${path}: ${resp.status}`);
  return resp.json();
}

async function loadIndex() {
  return fetchJSON(DATA_ROOT + "summaries/index.json");
}

async function loadMarkersForRange(startDate, endDate) {
  const startYear = Number(startDate.slice(0, 4));
  const endYear = Number(endDate.slice(0, 4));
  const years = [];
  for (let y = startYear; y <= endYear; y++) years.push(y);

  const collections = await Promise.all(
    years.map((y) =>
      fetchJSON(DATA_ROOT + `summaries/year/${y}.geojson`).catch(() => ({ features: [] }))
    )
  );

  const features = collections.flatMap((c) => c.features);
  return features.filter((f) => {
    const d = f.properties.date;
    return d >= startDate && d <= endDate;
  });
}

function clearTrack() {
  if (activeTrackLayer) {
    map.removeLayer(activeTrackLayer);
    activeTrackLayer = null;
  }
  if (activeListItem) {
    activeListItem.classList.remove("active");
    activeListItem = null;
  }
}

async function selectFlight(props, listItem) {
  clearTrack();
  if (listItem) {
    listItem.classList.add("active");
    listItem.scrollIntoView({ block: "center", behavior: "smooth" });
    activeListItem = listItem;
  }
  try {
    const feature = await fetchJSON(DATA_ROOT + props.path);
    activeTrackLayer = L.geoJSON(feature, {
      style: { color: "#c0392b", weight: 3 },
      pointToLayer: (f, latlng) => L.circleMarker(latlng, { radius: 6, color: "#c0392b" }),
    }).addTo(map);
    const bounds = activeTrackLayer.getBounds();
    if (bounds.isValid()) map.fitBounds(bounds, { maxZoom: 10 });
  } catch (err) {
    console.error(err);
  }
}

function popupHtml(props) {
  return `<strong>${props.r ?? props.icao}</strong>${props.callsign ? ` (${props.callsign})` : ""}<br/>
    ${props.desc ?? ""}<br/>
    ${props.ownOp ?? ""}<br/>
    ${fmtTime(props.start_time)} &ndash; ${fmtTime(props.end_time)}<br/>
    Duration: ${fmtDuration(props.start_time, props.end_time)}${
      props.length_km != null ? `, track: ${props.length_km.toFixed(1)} km` : ""
    }${
      props.nonballoon ? `<br/><em>suspected non-balloon: ${(props.nb_reasons ?? []).join(", ")}</em>` : ""
    }`;
}

function matchesSearch(props, term) {
  if (!term) return true;
  return (props.callsign ?? "").toLowerCase().includes(term) || (props.icao ?? "").toLowerCase().includes(term);
}

function applySearch(features) {
  const term = searchBox.value.trim().toLowerCase();
  return features.filter(
    (f) => matchesSearch(f.properties, term) && (showNonBalloon.checked || !f.properties.nonballoon)
  );
}

async function downloadClicked(props, btn) {
  btn.disabled = true;
  try {
    const feature = await fetchJSON(DATA_ROOT + props.path);
    downloadFlight(feature, settings.downloadFormat);
  } catch (err) {
    console.error(err);
    alert(`Download failed: ${err.message}`);
  } finally {
    btn.disabled = false;
  }
}

function renderMarkers(features) {
  markersLayer.clearLayers();
  listEl.innerHTML = "";
  clearTrack();

  features.sort((a, b) => a.properties.start_time - b.properties.start_time);

  for (const feature of features) {
    const props = feature.properties;
    const [lon, lat] = feature.geometry.coordinates;

    const marker = L.circleMarker([lat, lon], {
      radius: 5,
      color: props.nonballoon ? "#999" : "#2c7fb8",
      fillOpacity: 0.7,
    }).bindPopup(popupHtml(props));
    markersLayer.addLayer(marker);

    const li = document.createElement("li");
    if (props.nonballoon) li.classList.add("nonballoon");
    li.innerHTML = `<span class="reg">${props.r ?? props.icao}</span>${props.callsign ? ` <span class="callsign">${props.callsign}</span>` : ""}
      ${props.nonballoon ? `<span class="flag" title="${(props.nb_reasons ?? []).join(", ")}">non-balloon?</span>` : ""}
      <span class="meta">${props.date} &middot; ${props.desc ?? ""}</span>`;
    const dl = document.createElement("button");
    dl.className = "download";
    dl.textContent = "\u2913";
    dl.title = `Download (${settings.downloadFormat.toUpperCase()})`;
    dl.addEventListener("click", (ev) => {
      ev.stopPropagation();
      downloadClicked(props, dl);
    });
    li.appendChild(dl);
    listEl.appendChild(li);

    const activate = () => {
      marker.openPopup();
      selectFlight(props, li);
    };
    marker.on("click", activate);
    li.addEventListener("click", activate);
  }

  const hidden = showNonBalloon.checked ? 0 : currentRangeFeatures.filter((f) => f.properties.nonballoon).length;
  statusEl.textContent = `${features.length} flight(s)` + (hidden ? ` (${hidden} suspected non-balloon hidden)` : "");
}

async function applyRange() {
  const start = startInput.value;
  const end = endInput.value;
  if (!start || !end) return;
  statusEl.textContent = "Loading…";
  currentRangeFeatures = await loadMarkersForRange(start, end);
  renderMarkers(applySearch(currentRangeFeatures));
}

function applySearchOnly() {
  renderMarkers(applySearch(currentRangeFeatures));
}

async function init() {
  try {
    const { dates } = await loadIndex();
    if (dates.length === 0) {
      statusEl.textContent = "No data available.";
      return;
    }
    const minDate = dates[0];
    const maxDate = dates[dates.length - 1];
    startInput.min = minDate;
    startInput.max = maxDate;
    endInput.min = minDate;
    endInput.max = maxDate;
    startInput.value = minDate;
    endInput.value = maxDate;
    await applyRange();
  } catch (err) {
    statusEl.textContent = "Failed to load data.";
    console.error(err);
  }
}

applyBtn.addEventListener("click", applyRange);
searchBox.addEventListener("input", applySearchOnly);
showNonBalloon.addEventListener("change", () => {
  settings.showNonBalloon = showNonBalloon.checked;
  saveSettings();
  applySearchOnly();
});
settingsToggle.addEventListener("click", () => {
  settingsPanel.hidden = !settingsPanel.hidden;
  settingsToggle.setAttribute("aria-expanded", String(!settingsPanel.hidden));
});
formatSelect.addEventListener("change", () => {
  settings.downloadFormat = formatSelect.value;
  saveSettings();
  for (const btn of listEl.querySelectorAll(".download")) {
    btn.title = `Download (${settings.downloadFormat.toUpperCase()})`;
  }
});
init();
