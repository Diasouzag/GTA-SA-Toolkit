"""Print a metadata report to stdout. No assets are written."""

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys

from dff_inspector import inspect_dff
from . import compare_dff_textures, inspect_dxt1_transparency, inspect_txd


def main(argv=None):
    parser = argparse.ArgumentParser(description="Inspect a PC RenderWare TXD in read-only mode.")
    parser.add_argument("txd", type=Path)
    parser.add_argument("--dff", type=Path, help="compare material references with this DFF")
    parser.add_argument("--check-dxt1", action="store_true", help="scan DXT1 transparent selectors")
    args = parser.parse_args(argv)
    try:
        dictionary = inspect_txd(args.txd)
        output = asdict(dictionary)
        if args.check_dxt1:
            with args.txd.open("rb") as stream:
                for texture, entry in zip(dictionary.textures, output["textures"]):
                    if texture.compression == "DXT1":
                        entry["dxt1_transparency"] = [
                            asdict(inspect_dxt1_transparency(stream, mip)) for mip in texture.mipmaps]
        if args.dff:
            matches = compare_dff_textures(inspect_dff(args.dff), dictionary)
            output["material_matches"] = [dict(asdict(m), status=m.status) for m in matches]
        print(json.dumps(output, indent=2, ensure_ascii=True))
        return 0
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
