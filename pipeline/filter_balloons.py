"""Stream through a globe_history tar, decompress each trace_full_*.json.gz member
in memory, and keep only balloon traces (see match.py).

Matches are written out as plain (ungzipped) JSON files into work/filtered/<date>/,
ready for the next stage (GeoJSON conversion).
"""
import gzip
import json
import pathlib
import sys
import tarfile

from match import match

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORK_FILTERED = ROOT / "work" / "filtered"


def iter_balloon_traces(tar_path: pathlib.Path):
    """Yield (member_name, trace_dict) for every balloon trace.

    Trace files live at traces/<xx>/trace_full_<hex>.json. Despite the .json
    extension they are gzip-compressed. Tilde-prefixed names (trace_full_~<hex>.json)
    are readsb temp/in-progress files and are skipped.
    """
    with tarfile.open(tar_path, mode="r:") as tf:
        for member in tf:
            if not member.isfile():
                continue
            basename = pathlib.PurePosixPath(member.name).name
            if not basename.startswith("trace_full_") or not basename.endswith(".json"):
                continue
            if "~" in basename:
                continue
            fileobj = tf.extractfile(member)
            if fileobj is None:
                continue
            try:
                with gzip.GzipFile(fileobj=fileobj) as gz:
                    raw = gz.read()
            except OSError:
                # not actually gzip, or corrupt member - skip
                continue
            try:
                obj = json.loads(raw)
            except json.JSONDecodeError:
                continue
            reasons = match(obj)
            if reasons:
                obj["match"] = reasons
                yield member.name, obj


def filter_tar(tar_path: pathlib.Path, date_str: str) -> list[pathlib.Path]:
    out_dir = WORK_FILTERED / date_str
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for name, obj in iter_balloon_traces(tar_path):
        hex_id = obj.get("icao", pathlib.Path(name).stem.removesuffix(".json"))
        out_path = out_dir / f"{hex_id}.json"
        out_path.write_text(json.dumps(obj))
        written.append(out_path)
        print(f"[filter] balloon {hex_id} ({obj.get('r')}, {obj.get('desc')}, {','.join(obj['match'])}) -> {out_path}")
    print(f"[filter] {tar_path.name}: {len(written)} balloon traces found")
    return written


if __name__ == "__main__":
    tar_path = pathlib.Path(sys.argv[1])
    date_str = sys.argv[2] if len(sys.argv) > 2 else tar_path.stem
    filter_tar(tar_path, date_str)
