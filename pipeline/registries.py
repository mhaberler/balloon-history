"""Balloon tail numbers and ICAO hexes from external registers, plus a manual list.

  FAA      official bulk download, MASTER.txt rows with TYPE AIRCRAFT 2
  G-DASH   UK Balloon Register (g-dash.co.uk), registrations only
  Austria  pipeline/balloons_oe.txt (OeAeC/FAA register extract, Stand 30.11.2016, plus earlier list)
  manual   pipeline/balloons_extra.txt
  learned  work/registries/learned.txt, hexes seen on past balloon flights (learned.py)

Downloads are cached in work/registries/ and refreshed after MAX_AGE_DAYS.
A failed or implausibly small download keeps the previous copy.

ballonregister.nl and ballonregister.ch are deliberately not scraped: their
terms forbid any use of the data without written permission.
"""
import csv
import io
import pathlib
import re
import time
import urllib.parse
import zipfile

import requests

ROOT = pathlib.Path(__file__).resolve().parent.parent
CACHE = ROOT / "work" / "registries"
# committed lists
STATIC = [pathlib.Path(__file__).resolve().parent / f"balloons_{n}.txt" for n in ("oe", "extra")]
MAX_AGE_DAYS = 7
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; balloon-history)"}
FAA_URL = "https://registry.faa.gov/database/ReleasableAircraft.zip"
GDASH_URL = "https://www.g-dash.co.uk/"
HEX_RE = re.compile(r"^[0-9a-f]{6}$")


def normalize(reg: str | None) -> str:
    """Comparable form of a registration or callsign: upper case, no hyphens."""
    return (reg or "").upper().replace("-", "").strip()


def _get(url):
    resp = requests.get(url, headers=HEADERS, timeout=120)
    resp.raise_for_status()
    return resp


def fetch_faa() -> list[str]:
    """'<hex> <N-number>' for every registered balloon."""
    with zipfile.ZipFile(io.BytesIO(_get(FAA_URL).content)) as zf:
        text = zf.read("MASTER.txt").decode("utf-8-sig", errors="replace")
    reader = csv.reader(io.StringIO(text))
    header = [h.strip() for h in next(reader)]
    number, kind, hexid = (header.index(h) for h in ("N-NUMBER", "TYPE AIRCRAFT", "MODE S CODE HEX"))
    return [f"{row[hexid].strip().lower()} N{row[number].strip()}" for row in reader if row[kind].strip() == "2"]


def fetch_gdash() -> list[str]:
    """Registrations of the balloons pictured on the register's G- pages.

    Only photo titles count: headings and page titles also contain strings shaped
    like registrations (range labels such as G-LAAA, and the site name G-DASH).
    """
    home = _get(GDASH_URL + "index.html").text
    pages = sorted(set(re.findall(r'href="(g-[a-z]/[^"#?]*index\.html)"', home)))
    regs = set()
    for page in pages:
        time.sleep(1)
        regs.update(re.findall(r'title="\s*(G-[A-Z]{4})', _get(urllib.parse.urljoin(GDASH_URL, page)).text))
    return sorted(regs)


# name -> (fetcher, minimum plausible number of entries)
SOURCES = {"faa": (fetch_faa, 1000), "gdash": (fetch_gdash, 500)}


def refresh(max_age_days: float = MAX_AGE_DAYS):
    CACHE.mkdir(parents=True, exist_ok=True)
    for name, (fetch, minimum) in SOURCES.items():
        path = CACHE / f"{name}.txt"
        if path.exists() and time.time() - path.stat().st_mtime < max_age_days * 86400:
            continue
        try:
            entries = fetch()
            if len(entries) < minimum:
                raise ValueError(f"only {len(entries)} entries")
        except Exception as e:  # a register being down must not stop the daily run
            print(f"[registries] WARNING: {name} not refreshed: {e}")
            continue
        path.write_text("\n".join(entries) + "\n")
        print(f"[registries] {name}: {len(entries)} entries")


def load(learned: bool = True) -> tuple[set[str], set[str]]:
    """(hexes, normalized registrations) from all cached sources and the committed lists,
    plus the learned hexes unless learned=False."""
    hexes, regs = set(), set()
    paths = [CACHE / f"{name}.txt" for name in SOURCES] + STATIC
    if learned:
        paths.append(CACHE / "learned.txt")
    for path in paths:
        if not path.exists():
            continue
        for line in path.read_text().splitlines():
            for token in line.split("#")[0].split():
                if HEX_RE.match(token.lower()):
                    hexes.add(token.lower())
                else:
                    regs.add(normalize(token))
    return hexes, regs


if __name__ == "__main__":
    refresh()
    hexes, regs = load()
    print(f"{len(hexes)} hexes, {len(regs)} registrations")
