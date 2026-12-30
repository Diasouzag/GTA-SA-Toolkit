"""Build contact sheets and check silhouette retention of static-object variants."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
import trimesh


def project(mesh, vertices, axes, lower, span, size=160):
    xy = (vertices[:, axes] - lower[list(axes)]) / span * (size-8) + 4
    image = Image.new("1",(size,size))
    draw = ImageDraw.Draw(image)
    for face in mesh.faces:
        draw.polygon([tuple(v) for v in xy[face]], fill=1)
    return np.asarray(image, dtype=bool)


def compare(root):
    report = json.loads((root/"report.json").read_text())
    high = trimesh.load(report["source"],force="mesh",process=False)
    raw = high.vertices.copy()
    if not report["axis_correction"]:
        raw = raw[:,[0,2,1]] * [1,-1,1]
    lo, hi = raw.min(axis=0), raw.max(axis=0)
    pivot = np.array([(lo[0]+hi[0])/2,(lo[1]+hi[1])/2,lo[2]])
    high_xyz = (raw-pivot) * report["height"] / (hi[2]-lo[2])
    lower = high_xyz.min(axis=0) - .04
    span = float(np.ptp(high_xyz,axis=0).max()+.08)
    views = ((0,1),(0,2),(1,2))
    reference = [project(high,high_xyz,pair,lower,span) for pair in views]
    topology = {}
    for target in (250,500,1000,2000):
        glb = next((root/f"t{target}"/"tex256").glob("*.glb"))
        mesh = trimesh.load(glb,force="mesh",process=False)
        xyz = mesh.vertices[:,[0,2,1]] * [1,-1,1]
        iou = []
        for pair, truth in zip(views,reference):
            observed = project(mesh,xyz,pair,lower,span)
            iou.append(float(np.count_nonzero(observed & truth)/np.count_nonzero(observed | truth)))
        # glTF duplicates positions at UV seams. Weld only for this read-only diagnostic.
        mesh.merge_vertices(merge_tex=True, merge_norm=True)
        counts = np.bincount(mesh.edges_unique_inverse)
        topology[str(target)] = dict(iou_xy_xz_yz=iou, watertight=bool(mesh.is_watertight),
            non_manifold_edges=int(np.count_nonzero(counts > 2)),
            boundary_edges=int(np.count_nonzero(counts == 1)),
            degenerate_faces=int(np.count_nonzero(mesh.area_faces <= 1e-12)),
            gltf_blender_height=float(np.ptp(xyz[:,2])))
    (root/"silhouette.json").write_text(json.dumps(topology,indent=2))

    rows = {(r["target"],r["texture"]):r for r in report["variants"]}
    for angle in ("front","back"):
        cell = 224
        sheet = Image.new("RGB",(cell*3,(cell+24)*4),"#222222")
        draw = ImageDraw.Draw(sheet)
        for i,target in enumerate((250,500,1000,2000)):
            for j,size in enumerate((128,256,512)):
                r = rows[target,size]
                left, top = j*cell, i*(cell+24)
                draw.text((left+8,top+5),f"{r['triangles']} tris / {size} px",fill="white")
                path = root/f"t{target}"/f"tex{size}"/f"{angle}.png"
                with Image.open(path) as image:
                    sheet.paste(image.resize((cell,cell),Image.Resampling.LANCZOS),(left,top+24))
        sheet.save(root/f"comparacao-{angle}.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("experiment",type=Path)
    compare(parser.parse_args().experiment)
