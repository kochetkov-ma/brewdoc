"""Measure all document tools once on the sealed PDFs, which have no reference answers:
measure.py WORK OUT SEALED.tar --brewdoc VERSION [--baseline VERSION] [--wait-quiet MINUTES]"""

import argparse
import csv
import fcntl
import json
from pathlib import Path
import subprocess
import sys
import tarfile

HERE = Path(__file__).resolve().parent
LIST = HERE / "list.tsv"
sys.path.insert(0, str(HERE.parent))
import run


def claim(opened: Path, this: dict) -> None:
    """Open the set once: only an interrupted run of the same versions and the same wheel may continue."""
    if not opened.exists():
        with opened.open("x", encoding="utf-8") as stream:
            json.dump({"utc": run.now(), **this}, stream, indent=1)
        return
    first = json.loads(opened.read_text(encoding="utf-8"))
    if first != {"utc": first.get("utc"), **this}:
        raise SystemExit(f"the sealed set was used already: {first}")


def main() -> int:
    """Capture every tool on every file with the runner of the competitor benchmark, then compare with Poppler."""
    parser = argparse.ArgumentParser(
        description=__doc__, allow_abbrev=False, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("work", type=Path, help="folder made by setup.py")
    parser.add_argument("out", type=Path, help="result folder")
    parser.add_argument("sealed", type=Path, help="archive with ID.pdf for every row of the list")
    parser.add_argument("--brewdoc", required=True, metavar="VERSION", help="installed from the candidate wheel")
    parser.add_argument("--baseline", metavar="VERSION")
    parser.add_argument("--wait-quiet", type=float, default=0, metavar="MINUTES")
    parser.add_argument("--list", type=Path, default=LIST, help="other files, only for trying the measurement")
    parser.add_argument("--settings", nargs="+", metavar="NAME", help="only with another list")
    args = parser.parse_args()
    if args.settings and args.list == LIST:
        parser.error("the sealed files are measured with all settings")
    folder = args.work.resolve() / "data/sealed"
    with args.list.open(encoding="utf-8", newline="") as stream:
        rows = [
            {
                "set": "sealed",
                "id": item["id"],
                "format": "pdf",
                "path": folder / f"{item['id']}.pdf",
                "sha256": item["sha256"],
            }
            for item in csv.DictReader(stream, delimiter="\t")
        ]
    run.MANIFEST["sealed"] = {
        name: spec
        for name, spec in run.MANIFEST["documents"].items()
        if "sets" not in spec and "pdf" in spec.get("formats", ["pdf"]) and spec["kind"] != "readable only"
    }
    run.INPUTS["sealed"] = lambda _work, _args: rows
    plan = argparse.Namespace(**vars(args), part="sealed", inputs=None, split="test", pages=run.LIVE)
    with (args.work / "lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("another part is running with this WORK folder") from None
        runner = run.Runner(plan)
        runner.interpreters()
        wheel = runner.sizes()[f"brewdoc@{args.brewdoc}"].get("wheel_sha256")
        if wheel is None:
            raise SystemExit(f"BrewDoc {args.brewdoc} was not installed from a wheel file")
        claim(
            args.sealed.with_name("opened.json"),
            {"out": str(runner.out), "settings": list(runner.settings), "wheel_sha256": wheel},
        )
        runner.out.mkdir(parents=True, exist_ok=True)
        folder.mkdir(parents=True, exist_ok=True)
        with tarfile.open(args.sealed) as archive:
            archive.extractall(folder, filter="data")
        runner.run()
    python = runner.work / "venvs/scorer/bin/python"
    return subprocess.run([python, "-B", HERE / "compare.py", runner.work, runner.out, args.list.resolve()]).returncode


if __name__ == "__main__":
    sys.exit(main())
