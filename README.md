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
   traces where `"t": "BALL"`.
3. **convert** — turn each trace into one GeoJSON Feature per flight,
   splitting on gaps > 1h between fixes; written to
   `data/flights/yyyy/mm/dd/<hex>_<start>.geojson`.
4. **summarize** — build Point-marker (flight centroid) summary
   FeatureCollections per day/month/year under `data/summaries/`, plus
   `data/summaries/index.json` listing available dates.
5. **deploy** — rsync `app/` and `data/` to the static web root
   (`/var/www/history`), served by Caddy.

Everything is static: the Leaflet app fetches GeoJSON directly, no backend.

## Layout

```
pipeline/           processing scripts (Python)
  fetch.py            find/download prod-0 release tars
  filter_balloons.py  extract BALL traces from a tar
  convert.py          traces -> per-flight GeoJSON
  summarize.py        per-flight GeoJSON -> day/month/year summaries
  run_range.py        run fetch->filter->convert for an explicit list of dates
  daily_update.py      cron entry point: process "yesterday" + deploy
app/                static Leaflet frontend (index.html, app.js, style.css)
data/               generated output (gitignored) - flights/ + summaries/
work/               intermediate filtered JSON + logs (gitignored)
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
