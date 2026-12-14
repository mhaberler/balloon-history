"""Daily cron entry point: fetch+filter+convert the newest available prod-0
release, rebuild summaries, deploy to /var/www/history, then delete analyzed
tars older than 3 days from the cache (see cleanup.py).

prod-0 releases for date D are tagged v<D>-planes-readsb-prod-0 and published
by adsblol the following day. Checked over the last 15 days, publish time was
consistently 03:25-03:34 UTC (avg 03:29), so this job targets "yesterday"
(UTC) and is scheduled in cron with a >1h margin past that window (04:35 UTC)
to avoid racing the publish.

Safe to re-run: every stage (download/filter/convert) is keyed by deterministic
names and overwrites in place, so retries after a transient failure just redo
the same work.
"""
import argparse
import datetime as dt
import pathlib
import subprocess
import sys

from fetch import get_release, download_release_tar
from filter_balloons import filter_tar
import registries
import learned
from convert import convert_date
from summarize import build_summaries
from cleanup import mark_done, clean_cache

ROOT = pathlib.Path(__file__).resolve().parent.parent
APP_DIR = ROOT / "app"
DATA_DIR = ROOT / "data"
DEPLOY_DIR = pathlib.Path("/var/www/history")


def log(msg: str):
    ts = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    print(f"[{ts}] {msg}", flush=True)


def deploy():
    subprocess.run(
        ["rsync", "-a", "--delete", f"{APP_DIR}/", f"{DEPLOY_DIR}/", "--exclude=data"],
        check=True,
    )
    subprocess.run(
        ["rsync", "-a", "--delete", f"{DATA_DIR}/", f"{DEPLOY_DIR}/data/"],
        check=True,
    )
    log(f"deployed to {DEPLOY_DIR}")


def run(target_date: dt.date) -> bool:
    date_str = target_date.isoformat()
    log(f"checking for prod-0 release for {date_str}")
    release = get_release(target_date)
    if release is None:
        log(f"no prod-0 release for {date_str} yet - skipping this run")
        return False

    tar_path = download_release_tar(target_date, release)
    registries.refresh()
    filter_tar(tar_path, date_str)
    convert_date(date_str)
    mark_done(date_str)
    learned.rebuild()
    build_summaries()
    deploy()
    clean_cache()
    log(f"{date_str}: update complete")
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--date",
        type=dt.date.fromisoformat,
        default=None,
        help="process this date instead of yesterday (UTC), format YYYY-MM-DD",
    )
    args = parser.parse_args()

    target_date = args.date or (dt.datetime.now(dt.timezone.utc).date() - dt.timedelta(days=1))
    try:
        ok = run(target_date)
    except Exception:
        log(f"FAILED processing {target_date.isoformat()}")
        raise
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
