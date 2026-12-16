# balloon-history

Searchable history of balloon tracks (hot air balloons, aerostats, etc.)
extracted from adsblol's `globe_history_<year>` ADS-B archive releases,
browsable in a Leaflet map by date or date range, with search by callsign
or ICAO hex.

Live at https://balloon-history.mah.priv.at/

## How it works

adsblol publishes a daily `prod-0` release per year-repo
(`adsblol/globe_history_<year>`, tag `v<date>-planes-readsb-prod-0`)
containing one `trace_full_<hex>.json` per aircraft seen that day (gzip
despite the `.json` extension). The pipeline:

1. **fetch** — download and reassemble a release's (possibly multi-part)
   tar asset.
2. **filter** — stream the tar, gunzip each trace in memory, keep only
   balloon traces (see "Which traces count as balloons" below).
3. **convert** — turn each trace into one GeoJSON Feature per flight,
   splitting on gaps > 1h between fixes; written to
   `data/flights/yyyy/mm/dd/<hex>_<start>.geojson`.
4. **summarize** — build Point-marker (flight centroid) summary
   FeatureCollections per day/month/year under `data/summaries/`, plus
   `data/summaries/index.json` listing available dates. Each marker carries
   a `nonballoon` flag from `classify.py` (see below).
5. **deploy** — rsync `app/` and `data/` to the static web root
   (`/var/www/history`), served by Caddy.
6. **cleanup** — delete raw tars from `cache/raw/` once their date is
   marked done (`work/done/<date>`, written after convert succeeds) and the
   tar was downloaded more than 3 days ago. `work/filtered/` is kept, so
   convert/summarize can be re-run without the tars.

## Which traces count as balloons

`"t": "BALL"` alone misses balloons that are not in the aircraft database
(their tail number is only in the ADS-B callsign) or carry a wrong type.
`match.py` includes a trace if it is typed `BALL`, or if it is slow (median
<= 120 kt) and:

- **listed** — hex, registration or callsign is in a balloon register: FAA
  bulk download, G-DASH (UK), the Dutch ILT register (open data, with Mode S
  hexes), the Austrian register
  (`pipeline/balloons_oe.txt`: OeAeC extract as of 30.11.2016 plus an earlier list),
  the OpenSky aircraft database (`pipeline/balloons_opensky.txt`, see below), or
  `pipeline/balloons_extra.txt` (add tail numbers or hexes there by hand), or a
  hex learned from earlier flights (see below)
- **category** — ADS-B emitter category B2 (lighter than air)
- **series** — D-O, HB-B, HB-Q or SP-B registration/callsign

With no database type, any one of these is enough. With a different type it
takes a register entry, or category and series together. The reasons are
stored as `match` in each flight and summary marker.

`registries.py` caches the registers in `work/registries/` and refreshes them
weekly. ballonregister.nl and ballonregister.ch are not scraped: their terms
forbid use of the data without written permission; the official Dutch
register is used instead. Finland is not covered: Traficom's open data has no
registration marks, and neither country reserves a balloon series.

## OpenSky aircraft database

`pipeline/balloons_opensky.txt` lists every entry of the
[OpenSky aircraft database](https://opensky-network.org/data/aircraft)
(snapshot 2025-08, the latest published) with typecode BALL or SHIP, or with no
typecode and a balloon maker as manufacturer: about 12,400 hexes and
registrations. It mainly adds countries with no register above (France, Canada,
Belgium, Turkey, Finland, Denmark, Portugal) and hexes for UK balloons. OpenSky
is not a negative signal: it shares the readsb database's lineage and rarely
contradicts a BALL type.

Hexes get reassigned, so the extract is checked against
[tar1090-db](https://github.com/wiedehopf/tar1090-db) (where readsb's `t` comes
from): an entry is dropped when tar1090 has the same registration with another
type, and only its hex when the hex now belongs to another registration. The
slow-speed rule catches reassigned hexes that tar1090 does not know about yet.
Regenerate by hand when OpenSky publishes a new snapshot:

```sh
cd pipeline
python3 opensky_extract.py aircraft-database-complete-YYYY-MM.csv aircraft.csv.gz > balloons_opensky.txt
```

## Learned hexes

`learned.py` rebuilds `work/registries/learned.txt` from `data/flights/` on
every run. A hex is learned when one of its flights passed matching, is not
flagged as a non-balloon, and flew under a callsign (or else a database
registration) in a balloon register or balloon series. Later flights from that
hex count as **listed** even when the callsign is missing or junk. One hex can
carry several registrations because portable transponders move between
envelopes; the file lists every pair with its flight count and date range.

## Non-balloon filtering

Many `t: BALL` traces are really jets or light aircraft (wrong database
type). `classify.py` flags a flight when at least two of these agree:

- **fast** — median speed computed from positions > 120 kt (reported `gs`
  is unreliable on some balloon transponders; 120 kt keeps jet-stream gas
  balloons)
- **airdata** — >= 3 messages with TAS/IAS/mach, plausible against the
  position speed (an air data computer; balloons have none, but a few
  garbled messages do occur)
- **category** — ADS-B emitter category A1-A7 instead of B2
  (lighter-than-air); supporting evidence only

If most of a hex's flights are flagged, all of them are (catches parked or
taxiing segments). Nothing is deleted: the app hides flagged flights unless
"Show suspected non-balloons" is ticked. `python3 classify.py` prints the
verdict for every flight.

## App features

- date range and callsign/icao search
- per-flight download button; format (GeoJSON, GPX, CZML) chosen in the
  settings panel (gear icon), saved in the browser. GPX/CZML are generated
  client-side, altitude in metres from geometric altitude with barometric
  fallback.

Everything is static: the Leaflet app fetches GeoJSON directly, no backend.

## Layout

```
pipeline/           processing scripts (Python)
  fetch.py            find/download prod-0 release tars
  filter_balloons.py  extract balloon traces from a tar
  match.py            which traces count as balloons
  registries.py       balloon tail numbers from registers + committed lists
  opensky_extract.py  regenerate balloons_opensky.txt from an OpenSky snapshot
  learned.py          hexes learned from past balloon flights
  convert.py          traces -> per-flight GeoJSON
  summarize.py        per-flight GeoJSON -> day/month/year summaries
  classify.py         balloon / suspected non-balloon heuristic
  cleanup.py          done markers + delete analyzed tars after 3 days
  run_range.py        run fetch->filter->convert for an explicit list of dates
  daily_update.py      cron entry point: process "yesterday" + deploy
app/                static Leaflet frontend (index.html, app.js, export.js, style.css)
data/               generated output (gitignored) - flights/ + summaries/
work/               filtered JSON, done markers, logs (gitignored)
cache/              downloaded raw tars (gitignored)
```

## Running manually

```sh
cd pipeline
python3 run_range.py 2026-11-01 2026-11-02      # specific dates
python3 daily_update.py                          # yesterday (UTC) + deploy
python3 daily_update.py --date 2026-11-27        # reprocess one date + deploy
```

All stages are idempotent (deterministic output filenames, overwritten in
place), so re-running after a failure is safe.

## Daily cron job

adsblol publishes a date's `prod-0` release the following day. Checked
over 15 days, publish time was consistently 03:25-03:34 UTC (avg 03:29).
The cron job runs at **04:35 UTC** - over an hour past the latest observed
publish time - and skips (non-zero exit, logged) if the release isn't up
yet:

```cron
35 4 * * * /usr/bin/flock -n /home/mah/src/balloon-history/work/daily_update.lock \
  /usr/bin/python3 /home/mah/src/balloon-history/pipeline/daily_update.py \
  >> /home/mah/src/balloon-history/work/logs/daily_update.log 2>&1
```

`flock` prevents overlapping runs. Installed via `crontab -l` for the
`mah` user.

## Deployment

Static files served by Caddy from `/var/www/history`:

```
balloon-history.mah.priv.at {
	root * /var/www/history
	encode gzip zstd
	file_server
	import rolled_log balloon-history.log
}
```

Config lives in `/etc/caddy/Caddyfile` (outside this repo).
