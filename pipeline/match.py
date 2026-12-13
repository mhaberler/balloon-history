"""Decide whether a readsb trace belongs to a balloon.

The database type "BALL" alone misses balloons that are not in the aircraft
database or carry a wrong type. match() returns the reasons for inclusion
(empty list = not a balloon):

  type      t == "BALL"
  listed    hex, registration or callsign is in a balloon register
  category  ADS-B emitter category B2 (lighter than air)
  series    registration or callsign in a series reserved for balloons

For t != "BALL" the flight must also be slow. With no type, any one of
listed/category/series is enough; with a different type, only a register
entry, or category and series together.
"""
import collections
import functools
import re

import registries
from classify import FAST_KT, position_speed_kt

# D-O: Germany, HB-B / HB-Q: Switzerland, SP-B: Poland. OO-B is not included:
# Belgium also uses it for powered aircraft.
SERIES_RE = re.compile(r"^(DO[A-Z]{3}|HB[BQ][A-Z]{2}|SPB[A-Z]{2})$")


@functools.cache
def _registry():
    return registries.load()


def _most_common(trace, key):
    counts = collections.Counter(
        p[8][key].strip() for p in trace if isinstance(p[8], dict) and p[8].get(key)
    )
    return counts.most_common(1)[0][0] if counts else None


def match(obj: dict) -> list[str]:
    kind = obj.get("t")
    if kind == "BALL":
        return ["type"]

    trace = obj.get("trace") or []
    hexes, regs = _registry()
    idents = {registries.normalize(obj.get("r")), registries.normalize(_most_common(trace, "flight"))} - {""}

    reasons = []
    if obj.get("icao") in hexes or idents & regs:
        reasons.append("listed")
    if _most_common(trace, "category") == "B2":
        reasons.append("category")
    if any(SERIES_RE.match(i) for i in idents):
        reasons.append("series")

    accepted = bool(reasons) and (not kind or "listed" in reasons or {"category", "series"} <= set(reasons))
    if not accepted:
        return []

    points = sorted(trace, key=lambda p: p[0])
    speed = position_speed_kt([(p[2], p[1]) for p in points], [p[0] for p in points])
    return reasons if speed is None or speed <= FAST_KT else []
