"""Find and download 'prod-0' globe_history release tars from adsblol's per-year repos."""
import datetime as dt
import pathlib

import requests

API = "https://api.github.com"
ORG = "adsblol"
CACHE_DIR = pathlib.Path(__file__).resolve().parent.parent / "cache" / "raw"


def repo_for_year(year: int) -> str:
    return f"globe_history_{year}"


def tag_for_date(date: dt.date) -> str:
    return f"v{date:%Y.%m.%d}-planes-readsb-prod-0"


def get_release(date: dt.date) -> dict | None:
    repo = repo_for_year(date.year)
    tag = tag_for_date(date)
    resp = requests.get(f"{API}/repos/{ORG}/{repo}/releases/tags/{tag}", timeout=30)
    if resp.status_code == 404:
        return None
    resp.raise_for_status()
    return resp.json()


def find_last_n_dates_with_release(n: int, max_lookback_days: int = 30) -> list[tuple[dt.date, dict]]:
    """Walk backwards from today (UTC) and collect the n most recent dates with a prod-0 release."""
    found = []
    today = dt.datetime.now(dt.timezone.utc).date()
    for offset in range(max_lookback_days):
        date = today - dt.timedelta(days=offset)
        release = get_release(date)
        if release is not None:
            found.append((date, release))
            if len(found) == n:
                break
    return found


def download_release_tar(date: dt.date, release: dict, force: bool = False) -> pathlib.Path:
    """Download and concatenate all tar.* parts of a release into a single tar file in CACHE_DIR."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    dest = CACHE_DIR / f"{date:%Y-%m-%d}.tar"

    assets = sorted(release["assets"], key=lambda a: a["name"])
    tar_assets = [a for a in assets if ".tar" in a["name"]]
    if not tar_assets:
        raise RuntimeError(f"no tar assets found in release {release['tag_name']}")

    total_size = sum(a["size"] for a in tar_assets)
    if not force and dest.exists() and dest.stat().st_size == total_size:
        print(f"[fetch] {dest.name} already cached ({total_size} bytes), skipping download")
        return dest

    tmp_dest = dest.with_suffix(".tar.part")
    with open(tmp_dest, "wb") as out:
        for asset in tar_assets:
            print(f"[fetch] downloading {asset['name']} ({asset['size']} bytes)")
            with requests.get(asset["browser_download_url"], stream=True, timeout=60) as r:
                r.raise_for_status()
                for chunk in r.iter_content(chunk_size=1024 * 1024 * 8):
                    out.write(chunk)
    tmp_dest.rename(dest)
    print(f"[fetch] wrote {dest} ({dest.stat().st_size} bytes)")
    return dest


def fetch_last_n_days(n: int = 3, force: bool = False) -> list[tuple[dt.date, pathlib.Path]]:
    dates_releases = find_last_n_dates_with_release(n)
    if len(dates_releases) < n:
        raise RuntimeError(f"only found {len(dates_releases)} prod-0 releases in lookback window")
    results = []
    for date, release in dates_releases:
        path = download_release_tar(date, release, force=force)
        results.append((date, path))
    return results


if __name__ == "__main__":
    import sys

    n = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    for date, path in fetch_last_n_days(n):
        print(f"{date}: {path}")
