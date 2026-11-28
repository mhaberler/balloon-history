"""Build day/month/year summary GeoJSON files: one Point marker (flight centroid)
per flight, pooled at increasingly wide date ranges (no rollup - same markers,
just more of them per file as the range widens).

Also writes summaries/index.json, a small list of available dates, so the
Leaflet app can populate a date picker without probing the filesystem.
"""
import datetime as dt
import itertools
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DATA_FLIGHTS = DATA_DIR / "flights"
DATA_SUMMARIES = DATA_DIR / "summaries"


def iter_flight_markers():
    for path in sorted(DATA_FLIGHTS.rglob("*.geojson")):
        feature = json.loads(path.read_text())
        props = feature["properties"]
        start_dt = dt.datetime.fromtimestamp(props["start_time"], tz=dt.timezone.utc)
        rel_path = path.relative_to(DATA_DIR).as_posix()
        marker = {
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": props["centroid"]},
            "properties": {
                "flight_id": props["flight_id"],
                "icao": props["icao"],
                "callsign": props.get("callsign"),
                "r": props["r"],
                "desc": props["desc"],
                "ownOp": props["ownOp"],
                "date": start_dt.strftime("%Y-%m-%d"),
                "start_time": props["start_time"],
                "end_time": props["end_time"],
                "path": rel_path,
            },
        }
        yield start_dt.date(), marker


def write_collection(path: pathlib.Path, markers: list[dict]):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"type": "FeatureCollection", "features": markers}))
    print(f"[summarize] {path} ({len(markers)} marker(s))")


def build_summaries():
    by_date = {}
    for date, marker in iter_flight_markers():
        by_date.setdefault(date, []).append(marker)

    if not by_date:
        print("[summarize] no flights found, nothing to summarize")
        return

    dates = sorted(by_date)

    for date in dates:
        write_collection(DATA_SUMMARIES / "day" / f"{date:%Y-%m-%d}.geojson", by_date[date])

    def month_key(d):
        return (d.year, d.month)

    for (year, month), group in itertools.groupby(dates, key=month_key):
        markers = [m for d in group for m in by_date[d]]
        write_collection(DATA_SUMMARIES / "month" / f"{year:04d}-{month:02d}.geojson", markers)

    def year_key(d):
        return d.year

    for year, group in itertools.groupby(dates, key=year_key):
        markers = [m for d in group for m in by_date[d]]
        write_collection(DATA_SUMMARIES / "year" / f"{year:04d}.geojson", markers)

    index_path = DATA_SUMMARIES / "index.json"
    index_path.write_text(json.dumps({"dates": [f"{d:%Y-%m-%d}" for d in dates]}))
    print(f"[summarize] {index_path} ({len(dates)} date(s))")


if __name__ == "__main__":
    build_summaries()
