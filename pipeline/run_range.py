"""Run fetch -> filter -> convert for an explicit list of ISO dates, then summarize once at the end."""
import datetime as dt
import sys

from fetch import get_release, download_release_tar
from filter_balloons import filter_tar
import registries
import learned
from convert import convert_date
from summarize import build_summaries
from cleanup import mark_done


def run(dates: list[dt.date]):
    registries.refresh()
    for date in dates:
        date_str = date.isoformat()
        release = get_release(date)
        if release is None:
            print(f"[run] {date_str}: no prod-0 release, skipping")
            continue
        tar_path = download_release_tar(date, release)
        filter_tar(tar_path, date_str)
        convert_date(date_str)
        mark_done(date_str)
        print(f"[run] {date_str}: done")
    learned.rebuild()
    build_summaries()


if __name__ == "__main__":
    dates = [dt.date.fromisoformat(d) for d in sys.argv[1:]]
    run(dates)
