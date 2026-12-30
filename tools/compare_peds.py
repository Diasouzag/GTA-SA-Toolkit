"""Compare selected IDE-defined pedestrians from an IMG with an optional DFF.

Outputs metadata only to stdout. All input files are opened read-only.
"""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

from dff_inspector import (affine, frame_world_matrices, identity_residual,
                           inspect_dff, multiply)
from img_inspector import read_directory, inspect_entry_dff, inspect_entry_txd
from txd_inspector import compare_dff_textures


def digest(path):
    h = sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def read_peds(path):
    result = {}
    active = False
    for line in path.read_text(encoding="latin-1").splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        if line.casefold() == "peds":
            active = True
            continue
        if active and line.casefold() == "end":
            break
        if active:
            fields = [x.strip() for x in line.split(",")]
            if len(fields) >= 3 and fields[0].isdigit():
                result[fields[1].casefold()] = (int(fields[0]), fields[1], fields[2])
    return result


def unique(directory, name):
    matches = directory.find(name)
    if len(matches) != 1:
        raise ValueError(f"{name}: expected one entry, found {len(matches)}")
    return matches[0]


def rig_summary(report):
    listing = report.frame_lists[0] if report.frame_lists else None
    frames = listing.frames if listing else ()
    parents = {f.hanim.bone_id: (frames[f.parent].hanim.bone_id
               if 0 <= f.parent < len(frames) and frames[f.parent].hanim else None)
               for f in frames if f.hanim}
    world = frame_world_matrices(listing) if listing else ()
    geometry = []
    for g, rig in zip(report.geometries, report.geometry_rigs):
        s = rig.skin
        products = []
        if s:
            for b in rig.bone_bindings:
                if b.frame_index is not None and 0 <= b.skin_index < len(s.inverse_matrices):
                    products.append(multiply(affine(s.inverse_matrices[b.skin_index]), world[b.frame_index]))
        residuals = [identity_residual(p) for p in products]
        def spread(matrices):
            if not matrices:
                return None
            base = matrices[0]
            return max(abs(m[i][j] - base[i][j]) for m in matrices for i in range(4) for j in range(4))
        geometry.append({
            "vertices": g.vertex_count, "triangles": g.triangle_count,
            "morph_targets": g.morph_target_count, "uv_sets": len(g.uv_layers),
            "normals": [len(t.normals) if t.normals else 0 for t in g.morph_targets],
            "dimensions": g.bounding_box.dimensions if g.bounding_box else None,
            "materials": [m.texture.name if m.texture else None for m in g.materials],
            "faces_by_material": dict(Counter(t.material_index for t in g.triangles)),
            "bin_mesh": [(b.material_index, len(b.indices)) for b in rig.bin_mesh.batches]
                        if rig.bin_mesh else None,
            "bin_comparison": vars(rig.bin_mesh.comparison) if rig.bin_mesh and rig.bin_mesh.comparison else None,
            "bones": s.bone_count if s else None,
            "declared_max_weights": s.declared_max_weights if s else None,
            "influence_histogram": dict(Counter(sum(w != 0 for w in ws) for ws in s.weights)) if s else {},
            "vertex_usage": vars(rig.vertex_usage),
            "binding_residual_first": residuals[0] if residuals else None,
            "binding_residual_other_max": max(residuals[1:], default=None),
            "binding_product_spread": spread(products),
            "binding_product_spread_except_first": spread(products[1:]),
            "warnings": list(rig.warnings) + (list(s.warnings) if s else [])
                        + (list(rig.bin_mesh.warnings) if rig.bin_mesh else []),
        })
    return {"frames": len(frames), "parents_by_bone_id": parents, "geometries": geometry}


def matrix_map(report):
    if not report.geometry_rigs or not report.geometry_rigs[0].skin:
        return {}
    rig = report.geometry_rigs[0]
    return {b.bone_id: affine(rig.skin.inverse_matrices[b.skin_index])
            for b in rig.bone_bindings if 0 <= b.skin_index < len(rig.skin.inverse_matrices)}


def compare_matrices(actual, reference):
    common = actual.keys() & reference.keys()
    deltas = [max(abs(actual[k][i][j] - reference[k][i][j])
                  for i in range(4) for j in range(4)) for k in common]
    return {"common_bone_ids": len(common), "within_1e_5": sum(d <= 1e-5 for d in deltas),
            "max_absolute_difference": max(deltas, default=None)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("img", type=Path)
    parser.add_argument("ide", type=Path)
    parser.add_argument("models", nargs="+")
    parser.add_argument("--reference-dff", type=Path)
    parser.add_argument("--sha256", action="store_true", help="hash inputs before and after")
    args = parser.parse_args(argv)
    paths = [args.img, args.ide] + ([args.reference_dff] if args.reference_dff else [])
    try:
        before = [digest(p) for p in paths] if args.sha256 else None
        peds = read_peds(args.ide)
        reference = inspect_dff(args.reference_dff) if args.reference_dff else None
        ref = rig_summary(reference) if reference else None
        results = []
        with args.img.open("rb") as stream:
            directory = read_directory(stream)
            for name in args.models:
                ident, model_name, txd_name = peds[name.casefold()]
                de = unique(directory, model_name + ".dff")
                te = unique(directory, txd_name + ".txd")
                dff = inspect_entry_dff(stream, de)
                txd = inspect_entry_txd(stream, te)
                summary = rig_summary(dff)
                results.append({
                    "ide_id": ident, "model": model_name, "txd": txd_name,
                    "entries": [{"name": e.name, "offset": e.offset, "size": e.size} for e in (de, te)],
                    "dff": summary,
                    "textures": [{"name": t.name, "width": t.width, "height": t.height,
                                  "format": t.d3d_format, "levels": len(t.mipmaps)}
                                 for t in txd.textures],
                    "matches": [(m.reference, m.status) for m in compare_dff_textures(dff, txd)],
                    "same_bone_parent_map_as_reference":
                        summary["parents_by_bone_id"] == ref["parents_by_bone_id"] if ref else None,
                    "inverse_matrices_vs_reference":
                        compare_matrices(matrix_map(dff), matrix_map(reference)) if reference else None,
                })
        output = {"archive": str(args.img), "version": directory.version,
                  "entries_total": len(directory.entries), "models": results}
        if before is not None:
            after = [digest(p) for p in paths]
            output["integrity"] = [{"path": str(p), "before": b, "after": a, "equal": b == a}
                                   for p, b, a in zip(paths, before, after)]
        print(json.dumps(output, indent=2, ensure_ascii=True))
        return 0
    except (ValueError, OSError, KeyError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
