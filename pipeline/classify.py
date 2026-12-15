"""Heuristic: is a t=BALL flight actually a balloon?

The aircraft database marks some jets, light aircraft etc. as BALL (wrong
type, reused hex, ...). No single signal separates them reliably, so a
flight is flagged as non-balloon only when at least two independent signals
agree:

  fast      median speed derived from *positions* > FAST_KT. Reported
            ground speed is not used: some balloon transponders report
            garbage gs (300+ kt while drifting at 5 kt). The threshold is
            high enough to keep gas balloons riding the jet stream.
  airdata   >= AIRDATA_MIN_MSGS messages carrying tas/ias/mach, i.e. an air
            data computer - which balloons do not have. A few isolated
            garbled messages (seen on real balloons, with 400+ kt TAS at
            2 kt) are ignored by the count threshold and a plausibility
            check against the position-derived speed.
  category  ADS-B emitter category is a powered/rotor type (A1-A7) rather
            than lighter-than-air (B2). Supporting evidence only: many
            balloons transmit A1/A2 by misconfiguration.

Non-destructive: the result is written into the summary markers and the
app hides flagged flights behind a toggle.
"""
import collections
import math
import statistics

FAST_KT = 120
AIRDATA_MIN_MSGS = 3
AIRDATA_MAX_DEVIATION_KT = 200  # |airspeed - position speed| beyond this is garbage
SPEED_MIN_INTERVAL_S = 60  # sample positions at least this far apart (mlat jitter)
POWERED_CATEGORIES = {"A1", "A2", "A3", "A4", "A5", "A6", "A7"}

EARTH_RADIUS_NM = 3440.065


def _distance_nm(a, b):
    lon1, lat1, lon2, lat2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_NM * math.asin(math.sqrt(h))


def position_speed_kt(coords, times):
    """Median speed in knots from positions sampled >= SPEED_MIN_INTERVAL_S apart, or None."""
    speeds = []
    anchor = 0
    for i in range(1, len(coords)):
        dt = times[i] - times[anchor]
        if dt >= SPEED_MIN_INTERVAL_S:
            speeds.append(_distance_nm(coords[anchor], coords[i]) / dt * 3600)
            anchor = i
    return statistics.median(speeds) if speeds else None


def track_length_km(coords, times):
    """Track length in km over positions sampled >= SPEED_MIN_INTERVAL_S apart
    (plus the last position), so position jitter does not add up."""
    nm = 0.0
    anchor = 0
    for i in range(1, len(coords)):
        if times[i] - times[anchor] >= SPEED_MIN_INTERVAL_S or i == len(coords) - 1:
            nm += _distance_nm(coords[anchor], coords[i])
            anchor = i
    return nm * 1.852


def classify(feature: dict) -> dict:
    props = feature["properties"]
    geom = feature["geometry"]
    coords = geom["coordinates"] if geom["type"] == "LineString" else [geom["coordinates"]]
    times = props["times"]
    extras = [e for e in props.get("extra", []) if isinstance(e, dict)]

    speed = position_speed_kt(coords, times)

    airspeeds = [e[k] for e in extras for k in ("tas", "ias") if isinstance(e.get(k), (int, float))]
    n_air = sum(1 for e in extras if any(k in e for k in ("tas", "ias", "mach")))
    plausible = (
        speed is None
        or not airspeeds
        or abs(statistics.median(airspeeds) - speed) <= AIRDATA_MAX_DEVIATION_KT
    )

    cats = collections.Counter(e["category"] for e in extras if e.get("category"))
    category = cats.most_common(1)[0][0] if cats else None

    reasons = []
    if speed is not None and speed > FAST_KT:
        reasons.append("fast")
    if n_air >= AIRDATA_MIN_MSGS and plausible:
        reasons.append("airdata")
    if category in POWERED_CATEGORIES:
        reasons.append("category")

    return {
        "nonballoon": len(reasons) >= 2,
        "reasons": reasons,
        "speed_kt": round(speed, 1) if speed is not None else None,
        "airdata_msgs": n_air,
        "category": category,
    }


if __name__ == "__main__":
    import json
    import pathlib
    import sys

    root = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "data/flights")
    tally = collections.Counter()
    for path in sorted(root.rglob("*.geojson")):
        feature = json.loads(path.read_text())
        c = classify(feature)
        p = feature["properties"]
        tally[c["nonballoon"]] += 1
        print(f"{'NON ' if c['nonballoon'] else 'BALL'} {p['r'] or p['icao']:10} {str(p['desc'])[:34]:34} "
              f"cat={c['category']} spd={c['speed_kt']} air={c['airdata_msgs']} {','.join(c['reasons'])}")
    print(dict(tally))
