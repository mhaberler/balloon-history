"""Convert filtered balloon trace JSON (work/filtered/<date>/<hex>.json) into
one GeoJSON Feature per flight, split on gaps > 1hr, written into a
yyyy/mm/dd hierarchy under data/flights/.

Trace point layout (readsb trace_full format), index -> meaning:
  0 offset seconds since the file's top-level `timestamp` (midnight UTC)
  1 lat
  2 lon
  3 alt_baro (number, or the string "ground")
  4 gs (ground speed)
  5 track
  6 flags (undecoded readsb bitfield)
  7 vert_rate (baro)
  8 extra (dict with ias/mach/headings/nic/etc., or null - only present on change)
  9 source ("adsb_icao", "mlat", ...)
  10 alt_geom (geometric altitude)
  11 geom_rate (geometric vertical rate)
  12 ias
  13 extra2 (observed always null; kept for completeness)
"""
import collections
import datetime as dt
import json
import pathlib

GAP_THRESHOLD_SECONDS = 3600

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORK_FILTERED = ROOT / "work" / "filtered"
DATA_FLIGHTS = ROOT / "data" / "flights"


def alt_to_coord(v):
    return 0 if v == "ground" else v


def extract_callsign(segment) -> str | None:
    """Most frequent non-empty ADS-B 'flight' callsign among the segment's points.

    This is distinct from registration (r): a balloon can report several
    operational callsigns in one trace (e.g. CJT2384, CJT580).
    """
    counts = collections.Counter()
    for _, p in segment:
        extra = p[8]
        if isinstance(extra, dict) and extra.get("flight"):
            counts[extra["flight"].strip()] += 1
    return counts.most_common(1)[0][0] if counts else None


def split_segments(trace: list, day_start: float, gap_threshold: int = GAP_THRESHOLD_SECONDS):
    points = sorted(trace, key=lambda p: p[0])
    segments = []
    current = []
    last_time = None
    for p in points:
        t = day_start + p[0]
        if last_time is not None and (t - last_time) > gap_threshold:
            segments.append(current)
            current = []
        current.append((t, p))
        last_time = t
    if current:
        segments.append(current)
    return segments


def build_feature(hex_id: str, meta: dict, segment: list) -> tuple[str, dt.datetime, dict]:
    times = [t for t, _ in segment]
    lats = [p[1] for _, p in segment]
    lons = [p[2] for _, p in segment]
    coords = [[p[2], p[1], alt_to_coord(p[3])] for _, p in segment]

    start_dt = dt.datetime.fromtimestamp(times[0], tz=dt.timezone.utc)
    flight_id = f"{hex_id}_{start_dt.strftime('%Y%m%dT%H%M%SZ')}"

    geometry = (
        {"type": "Point", "coordinates": coords[0]}
        if len(coords) == 1
        else {"type": "LineString", "coordinates": coords}
    )

    centroid = [(min(lons) + max(lons)) / 2, (min(lats) + max(lats)) / 2]

    properties = {
        "flight_id": flight_id,
        "icao": hex_id,
        "callsign": extract_callsign(segment),
        "r": meta.get("r"),
        "desc": meta.get("desc"),
        "ownOp": meta.get("ownOp"),
        "year": meta.get("year"),
        "dbFlags": meta.get("dbFlags"),
        "version": meta.get("version"),
        "match": meta.get("match", ["type"]),
        "start_time": times[0],
        "end_time": times[-1],
        "centroid": centroid,
        "times": times,
        "alt_baro": [p[3] for _, p in segment],
        "gs": [p[4] for _, p in segment],
        "track": [p[5] for _, p in segment],
        "flags": [p[6] for _, p in segment],
        "vert_rate": [p[7] for _, p in segment],
        "extra": [p[8] for _, p in segment],
        "source": [p[9] for _, p in segment],
        "alt_geom": [p[10] for _, p in segment],
        "geom_rate": [p[11] for _, p in segment],
        "ias": [p[12] for _, p in segment],
        "extra2": [p[13] if len(p) > 13 else None for _, p in segment],
    }

    feature = {"type": "Feature", "geometry": geometry, "properties": properties}
    return flight_id, start_dt, feature


def convert_file(path: pathlib.Path) -> list[pathlib.Path]:
    obj = json.loads(path.read_text())
    hex_id = obj["icao"]
    day_start = obj["timestamp"]
    segments = split_segments(obj["trace"], day_start)

    written = []
    for segment in segments:
        flight_id, start_dt, feature = build_feature(hex_id, obj, segment)
        out_dir = DATA_FLIGHTS / f"{start_dt:%Y}" / f"{start_dt:%m}" / f"{start_dt:%d}"
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / f"{flight_id}.geojson"
        out_path.write_text(json.dumps(feature))
        written.append(out_path)
        print(f"[convert] {hex_id} -> {out_path} ({len(segment)} points)")
    return written


def convert_date(date_str: str) -> list[pathlib.Path]:
    src_dir = WORK_FILTERED / date_str
    written = []
    for path in sorted(src_dir.glob("*.json")):
        written.extend(convert_file(path))
    print(f"[convert] {date_str}: {len(written)} flight(s) written")
    return written


if __name__ == "__main__":
    import sys

    for date_str in sys.argv[1:]:
        convert_date(date_str)
