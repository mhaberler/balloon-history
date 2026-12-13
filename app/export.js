// Client-side conversion of a stored flight Feature into downloadable formats.
// The site is static, so GPX and CZML are generated in the browser.

const FT_TO_M = 0.3048;

// Altitude in metres per point: geometric (alt_geom) where present, else
// barometric (alt_baro); "ground"/missing values carry the last known value
// forward (0 at the start).
function altitudesMetres(props) {
  const out = [];
  let last = null;
  for (let i = 0; i < props.times.length; i++) {
    const geom = props.alt_geom?.[i];
    const baro = props.alt_baro?.[i];
    let ft = typeof geom === "number" ? geom : typeof baro === "number" ? baro : null;
    if (ft !== null) last = ft * FT_TO_M;
    out.push(ft !== null ? ft * FT_TO_M : last);
  }
  // back-fill any leading nulls with the first known value
  const first = out.find((v) => v !== null) ?? 0;
  return out.map((v) => (v === null ? first : v));
}

function flightCoords(feature) {
  const g = feature.geometry;
  return g.type === "LineString" ? g.coordinates : [g.coordinates];
}

function flightName(props) {
  return [props.r ?? props.icao, props.callsign].filter(Boolean).join(" ");
}

function isoTime(epochSeconds) {
  return new Date(epochSeconds * 1000).toISOString().replace(".000Z", "Z");
}

function xmlEscape(s) {
  return String(s).replace(/[<>&'"]/g, (c) => ({ "<": "&lt;", ">": "&gt;", "&": "&amp;", "'": "&apos;", '"': "&quot;" })[c]);
}

function toGPX(feature) {
  const props = feature.properties;
  const coords = flightCoords(feature);
  const alts = altitudesMetres(props);
  const pts = coords
    .map(
      ([lon, lat], i) =>
        `      <trkpt lat="${lat}" lon="${lon}"><ele>${alts[i].toFixed(1)}</ele><time>${isoTime(props.times[i])}</time></trkpt>`
    )
    .join("\n");
  const desc = [props.desc, props.ownOp, `icao ${props.icao}`].filter(Boolean).join(", ");
  return `<?xml version="1.0" encoding="UTF-8"?>
<gpx version="1.1" creator="balloon-history" xmlns="http://www.topografix.com/GPX/1/1">
  <metadata><name>${xmlEscape(flightName(props))}</name><time>${isoTime(props.start_time)}</time></metadata>
  <trk>
    <name>${xmlEscape(flightName(props))}</name>
    <desc>${xmlEscape(desc)}</desc>
    <trkseg>
${pts}
    </trkseg>
  </trk>
</gpx>
`;
}

function toCZML(feature) {
  const props = feature.properties;
  const coords = flightCoords(feature);
  const alts = altitudesMetres(props);
  const epoch = isoTime(props.start_time);
  const interval = `${epoch}/${isoTime(props.end_time)}`;
  const samples = [];
  coords.forEach(([lon, lat], i) => samples.push(props.times[i] - props.start_time, lon, lat, alts[i]));
  const doc = [
    {
      id: "document",
      name: flightName(props),
      version: "1.0",
      clock: { interval, currentTime: epoch, multiplier: 60, range: "LOOP_STOP", step: "SYSTEM_CLOCK_MULTIPLIER" },
    },
    {
      id: props.flight_id,
      name: flightName(props),
      description: [props.desc, props.ownOp, `icao ${props.icao}`].filter(Boolean).join("<br/>"),
      availability: interval,
      position: { epoch, cartographicDegrees: samples },
      point: { pixelSize: 8, color: { rgba: [192, 57, 43, 255] } },
      path: {
        material: { solidColor: { color: { rgba: [192, 57, 43, 255] } } },
        width: 2,
        leadTime: 0,
        trailTime: props.end_time - props.start_time,
        resolution: 30,
      },
    },
  ];
  return JSON.stringify(doc, null, 1);
}

const EXPORT_FORMATS = {
  geojson: { ext: "geojson", mime: "application/geo+json", convert: (f) => JSON.stringify(f) },
  gpx: { ext: "gpx", mime: "application/gpx+xml", convert: toGPX },
  czml: { ext: "czml", mime: "application/json", convert: toCZML },
};

function downloadFlight(feature, format) {
  const fmt = EXPORT_FORMATS[format] ?? EXPORT_FORMATS.geojson;
  const blob = new Blob([fmt.convert(feature)], { type: fmt.mime });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `${feature.properties.flight_id}.${fmt.ext}`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
