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

from classify import classify, track_length_km

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DATA_FLIGHTS = DATA_DIR / "flights"
DATA_SUMMARIES = DATA_DIR / "summaries"


def iter_flight_markers():
    for path in sorted(DATA_FLIGHTS.rglob("*.geojson")):
        feature = json.loads(path.read_text())
        props = feature["properties"]
        verdict = classify(feature)
        start_dt = dt.datetime.fromtimestamp(props["start_time"], tz=dt.timezone.utc)
        rel_path = path.relative_to(DATA_DIR).as_posix()
        geom = feature["geometry"]
        coords = geom["coordinates"] if geom["type"] == "LineString" else [geom["coordinates"]]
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
                "match": props.get("match", ["type"]),
                "date": start_dt.strftime("%Y-%m-%d"),
                "start_time": props["start_time"],
                "end_time": props["end_time"],
                "length_km": round(track_length_km(coords, props["times"]), 1),
                "path": rel_path,
                "nonballoon": verdict["nonballoon"],
                "nb_reasons": verdict["reasons"],
                "speed_kt": verdict["speed_kt"],
                "category": verdict["category"],
            },
        }
        yield start_dt.date(), marker


def flag_aircraft(markers: list[dict]):
    """Flag every flight of a hex when most of its flights are flagged: catches
    the parked/taxi segments of a jet, which on their own trip only one signal."""
    by_icao = {}
    for m in markers:
        by_icao.setdefault(m["properties"]["icao"], []).append(m["properties"])
    for flights in by_icao.values():
        flagged = sum(1 for p in flights if p["nonballoon"])
        if flagged * 2 > len(flights):
            for p in flights:
                if not p["nonballoon"]:
                    p["nonballoon"] = True
                    p["nb_reasons"] = p["nb_reasons"] + ["aircraft"]


def write_collection(path: pathlib.Path, markers: list[dict]):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"type": "FeatureCollection", "features": markers}))
    print(f"[summarize] {path} ({len(markers)} marker(s))")


def build_summaries():
    by_date = {}
    all_markers = []
    for date, marker in iter_flight_markers():
        by_date.setdefault(date, []).append(marker)
        all_markers.append(marker)
    flag_aircraft(all_markers)
    print(f"[summarize] {sum(m['properties']['nonballoon'] for m in all_markers)} of "
          f"{len(all_markers)} flight(s) flagged as suspected non-balloon")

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
