"""ICAO hexes learned from past flights, so a known balloon transponder is
recognized even when its callsign is missing or junk ("@@@@@@@@", "BALLOON").

A hex is learned when one of its flights:
  - was accepted by match.py and is not flagged by classify.py, and
  - flew under a callsign (or, failing that, a database registration) that is
    in a balloon register or a balloon series (match.SERIES_RE).

Balloon transponders are often portable and move between envelopes, so one
hex can have several registrations (484ca2 is PH-RKC in the database but flew
as PH-APS and PH-DLE). Only the hex is used for matching; the registrations
are kept as a comment for inspection.

The table is rebuilt from scratch from data/flights/ on every run, so it is
idempotent. A pair needs evidence independent of the table itself, so a flight
accepted only because of a learned hex never adds to it.

Output: work/registries/learned.txt, one line per (hex, registration):
  <hex>  # <registration> <flights> <first date> <last date>
registries.load() reads the hex and ignores the comment.
"""
import collections
import datetime as dt
import json
import pathlib

import registries
from classify import classify
from match import SERIES_RE

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA_FLIGHTS = ROOT / "data" / "flights"
PATH = registries.CACHE / "learned.txt"


def balloon_registration(props: dict, regs: set[str]) -> str | None:
    """The normalized registration this flight flew as, if it is a known balloon one."""
    for ident in (props.get("callsign"), props.get("r")):
        n = registries.normalize(ident)
        if n and (n in regs or SERIES_RE.match(n)):
            return n
    return None


def rebuild() -> int:
    _, regs = registries.load(learned=False)
    pairs = collections.defaultdict(list)  # (hex, reg) -> [dates]
    for path in DATA_FLIGHTS.rglob("*.geojson"):
        feature = json.loads(path.read_text())
        props = feature["properties"]
        reg = balloon_registration(props, regs)
        if reg is None or classify(feature)["nonballoon"]:
            continue
        date = dt.datetime.fromtimestamp(props["start_time"], tz=dt.timezone.utc).date().isoformat()
        pairs[(props["icao"], reg)].append(date)

    lines = [
        f"{hexid}  # {reg} {len(dates)} {min(dates)} {max(dates)}"
        for (hexid, reg), dates in sorted(pairs.items())
    ]
    PATH.parent.mkdir(parents=True, exist_ok=True)
    PATH.write_text("\n".join(lines) + "\n")
    n_hex = len({h for h, _ in pairs})
    print(f"[learned] {n_hex} hex(es), {len(pairs)} hex/registration pair(s) -> {PATH}")
    return n_hex


if __name__ == "__main__":
    rebuild()
