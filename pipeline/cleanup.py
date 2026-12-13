"""Cache housekeeping: delete downloaded release tars once their date has been
completely analyzed (filter + convert succeeded, recorded as a marker file
work/done/<date>) and the tar was downloaded more than CACHE_MAX_AGE_DAYS ago.

work/filtered/ (all balloon traces, small) is kept, so convert/summarize can
be re-run without the tars.
"""
import datetime as dt
import pathlib
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / "cache" / "raw"
DONE_DIR = ROOT / "work" / "done"
CACHE_MAX_AGE_DAYS = 3


def mark_done(date_str: str):
    DONE_DIR.mkdir(parents=True, exist_ok=True)
    (DONE_DIR / date_str).write_text(dt.datetime.now(dt.timezone.utc).isoformat() + "\n")


def is_done(date_str: str) -> bool:
    return (DONE_DIR / date_str).exists()


def clean_cache(max_age_days: float = CACHE_MAX_AGE_DAYS, dry_run: bool = False) -> list[pathlib.Path]:
    """Delete analyzed tars older than max_age_days (by mtime = download time)."""
    cutoff = time.time() - max_age_days * 86400
    removed = []
    for tar in sorted(CACHE_DIR.glob("*.tar")):
        if not is_done(tar.stem):
            continue
        if tar.stat().st_mtime > cutoff:
            continue
        size_gb = tar.stat().st_size / 1e9
        if not dry_run:
            tar.unlink()
        print(f"[cleanup] {'would remove' if dry_run else 'removed'} {tar.name} ({size_gb:.1f} GB)")
        removed.append(tar)
    return removed


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--max-age-days", type=float, default=CACHE_MAX_AGE_DAYS)
    args = parser.parse_args()
    clean_cache(args.max_age_days, args.dry_run)
