"""Summarize raw TripoSR mesh runs and assemble a matched-view contact sheet."""
import argparse
import json
from pathlib import Path

import numpy as np
import trimesh
from PIL import Image, ImageDraw


def mesh_metrics(path):
    mesh = trimesh.load(path, force="mesh", process=False)
    edge_counts = np.bincount(mesh.edges_unique_inverse)
    return {
        "vertices": len(mesh.vertices),
        "triangles": len(mesh.faces),
        "extent_xyz": mesh.extents.tolist(),
        "bounds_xyz": mesh.bounds.tolist(),
        "surface_area": float(mesh.area),
        "signed_volume": float(mesh.volume),
        "components": int(len(trimesh.graph.connected_components(
            mesh.face_adjacency, nodes=np.arange(len(mesh.faces))
        ))),
        "watertight": bool(mesh.is_watertight),
        "winding_consistent": bool(mesh.is_winding_consistent),
        "boundary_edges": int(np.count_nonzero(edge_counts == 1)),
        "edges_with_more_than_two_faces": int(np.count_nonzero(edge_counts > 2)),
        "faces_area_le_1e_12": int(np.count_nonzero(mesh.area_faces <= 1e-12)),
        "color_kind": mesh.visual.kind,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("experiment", type=Path)
    root = parser.parse_args().experiment
    rows = []
    for resolution in (96, 128, 192, 256):
        case = root / f"r{resolution}"
        if not (case / "run.json").is_file():
            continue
        run = json.loads((case / "run.json").read_text())
        row = {"resolution": resolution, **run}
        mesh = case / "0/mesh.glb"
        if mesh.is_file():
            row["geometry"] = mesh_metrics(mesh)
            blender_info = case / "mesh.json"
            if blender_info.is_file():
                bounds = np.asarray(row["geometry"]["bounds_xyz"])
                # glTF is Y-up. Blender imports it as +X, -Z, +Y.
                expected = np.array([
                    [bounds[0, 0], -bounds[1, 2], bounds[0, 1]],
                    [bounds[1, 0], -bounds[0, 2], bounds[1, 1]],
                ])
                actual = json.loads(blender_info.read_text())["world_bounds"]
                row["blender_axis_transform_max_error"] = float(np.max(np.abs(expected - actual)))
        rows.append(row)
    (root / "benchmark.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")

    complete = [row for row in rows if row["status"] == "ok"]
    if not complete:
        return
    size = 320
    sheet = Image.new("RGB", (size * len(complete), size * 2 + 48), "#222222")
    draw = ImageDraw.Draw(sheet)
    for index, row in enumerate(complete):
        resolution = row["resolution"]
        x = size * index
        draw.text((x + 12, 10), f"{resolution}  |  {row['geometry']['triangles']:,} triangles",
                  fill="white")
        for offset, view in enumerate(("b", "c")):
            path = root / f"r{resolution}" / f"preview-{view}.png"
            with Image.open(path) as preview:
                sheet.paste(preview.convert("RGB").resize((size, size), Image.Resampling.LANCZOS),
                            (x, 28 + offset * size))
    sheet.save(root / "comparacao.png")


if __name__ == "__main__":
    main()
