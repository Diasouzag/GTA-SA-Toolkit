"""Read-only pedestrian validation, with JSON output to the terminal."""

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys

from dff_inspector import inspect_dff
from img_inspector import read_directory, inspect_entry_dff, inspect_entry_txd
from . import make_baseline, validate_paths, validate_reports


def unique(directory, name):
    matches = directory.find(name)
    if len(matches) != 1:
        raise ValueError(f"{name}: expected one IMG entry, found {len(matches)}")
    return matches[0]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--dff", type=Path)
    source.add_argument("--img", type=Path)
    parser.add_argument("--txd", type=Path)
    parser.add_argument("--model", help="IMG model name without extension")
    parser.add_argument("--txd-name", help="IMG texture dictionary name without extension")
    parser.add_argument("--baseline-img", type=Path)
    parser.add_argument("--baseline-models", nargs="+")
    args = parser.parse_args(argv)
    if bool(args.img) != bool(args.model) or (args.img and args.txd):
        parser.error("--img requires --model and cannot be combined with --txd")
    if bool(args.baseline_img) != bool(args.baseline_models):
        parser.error("--baseline-img and --baseline-models must be supplied together")
    try:
        baseline = None
        if args.baseline_img:
            with args.baseline_img.open("rb") as stream:
                directory = read_directory(stream)
                dffs = [inspect_entry_dff(stream, unique(directory, name + ".dff"))
                        for name in args.baseline_models]
                txds = [inspect_entry_txd(stream, unique(directory, name + ".txd"))
                        for name in args.baseline_models]
                baseline = make_baseline(dffs, txds)
        if args.img:
            with args.img.open("rb") as stream:
                directory = read_directory(stream)
                dff = inspect_entry_dff(stream, unique(directory, args.model + ".dff"))
                txd = inspect_entry_txd(stream, unique(directory, (args.txd_name or args.model) + ".txd"))
                report = validate_reports(dff, txd, baseline)
        else:
            report = validate_paths(args.dff, args.txd, baseline)
        print(json.dumps(dict(asdict(report), structurally_valid=report.structurally_valid),
                         indent=2, ensure_ascii=True))
        return 0 if report.structurally_valid and report.complete else 1
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
