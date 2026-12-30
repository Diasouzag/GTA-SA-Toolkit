"""Measure retopology topology, silhouette, and projected limb separation."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
import trimesh

from compare_postprocess import project


def read_mesh(path):
    mesh = trimesh.load(path, force="mesh", process=False)
    mesh.merge_vertices(merge_tex=True, merge_norm=True, digits_vertex=7)
    return mesh


def loops(mesh, bounds, ratio):
    z=bounds[0,2]+ratio*(bounds[1,2]-bounds[0,2])
    cut=mesh.section(plane_origin=[0,0,z],plane_normal=[0,0,1])
    if cut is None:
        return 0
    return len(cut.discrete)


def run(root):
    report=json.loads((root/"report.json").read_text())
    source=Path(report["source"])
    high=read_mesh(source)
    # Original TripoSR coordinates are Z-up, with front +X in this experiment.
    xyz=high.vertices.copy()
    lo,hi=xyz.min(axis=0),xyz.max(axis=0)
    xyz-=np.array([(lo[0]+hi[0])/2,(lo[1]+hi[1])/2,lo[2]])
    xyz*=1.8/(hi[2]-lo[2])
    yaw=np.deg2rad(report["front_yaw_degrees"])
    rot=np.array([[np.cos(yaw),-np.sin(yaw),0],[np.sin(yaw),np.cos(yaw),0],[0,0,1]])
    high.vertices=xyz@rot.T
    lower=high.bounds[0]-.035
    extent=float(high.extents.max()+.07)
    views=((0,2),(1,2),(0,1))
    refs=[project(high,high.vertices,axes,lower,extent,320) for axes in views]
    cuts=(.12,.23,.35,.53,.60,.68)
    result={"source_sha256":hashlib.sha256(source.read_bytes()).hexdigest(),
            "section_heights":cuts,"source_loops":[loops(high,high.bounds,z) for z in cuts],"variants":[]}
    for row in sorted(report["variants"],key=lambda r:(r["method"],r["target"])):
        folder=root/f"{row['method']}{row['target']}"
        mesh=read_mesh(folder/"malha.glb")
        mesh.vertices=mesh.vertices[:,[0,2,1]]*[1,-1,1]
        counts=np.bincount(mesh.edges_unique_inverse)
        parts=trimesh.graph.connected_components(mesh.face_adjacency,nodes=np.arange(len(mesh.faces)))
        iou=[]
        for axes,ref in zip(views,refs):
            seen=project(mesh,mesh.vertices,axes,lower,extent,320)
            iou.append(float((seen & ref).sum()/(seen | ref).sum()))
        result["variants"].append({**row,"silhouette_front_side_top_iou":iou,
            "closed_section_loops":[loops(mesh,high.bounds,z) for z in cuts],
            "boundary_edges":int(np.count_nonzero(counts==1)),
            "non_manifold_edges":int(np.count_nonzero(counts>2)),
            "degenerate_faces":int(np.count_nonzero(mesh.area_faces<=1e-12)),
            "components":len(parts),"watertight":bool(mesh.is_watertight),
            "atlas_bytes":{str(size):(folder/f"atlas-{size}.png").stat().st_size for size in (256,512)},
            "winding_consistent":bool(mesh.is_winding_consistent)})
    controls = root/"Controles"
    if controls.is_dir():
        result["controls"] = {}
        for path in sorted(controls.glob("*.glb")):
            mesh=read_mesh(path)
            mesh.vertices=mesh.vertices[:,[0,2,1]]*[1,-1,1]
            iou=[]
            for axes,ref in zip(views,refs):
                seen=project(mesh,mesh.vertices,axes,lower,extent,320)
                iou.append(float((seen & ref).sum()/(seen | ref).sum()))
            result["controls"][path.stem]=dict(triangles=len(mesh.faces),watertight=bool(mesh.is_watertight),
                silhouette_front_side_top_iou=iou,
                closed_section_loops=[loops(mesh,high.bounds,z) for z in cuts])
    (root/"metricas.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    size=256
    for label,files in {"frente":("frente-256.png","frente-512.png"),
                        "wire":("wire-frente.png","wire-lateral.png"),
                        "perfis":("costas-512.png","lateral-512.png")}.items():
        sheet=Image.new("RGB",(size*len(result["variants"]),(size+27)*2),"#222222")
        draw=ImageDraw.Draw(sheet)
        for x,row in enumerate(result["variants"]):
            folder=root/f"{row['method']}{row['target']}"
            for y,file in enumerate(files):
                dx,dy=x*size,y*(size+27)
                draw.text((dx+8,dy+7),f"{folder.name}: {row['triangles']} tris / {file[:-4]}",fill="white")
                with Image.open(folder/file) as img:
                    sheet.paste(img.resize((size,size),Image.Resampling.LANCZOS),(dx,dy+27))
        sheet.save(root/f"comparacao-{label}.png")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    run(p.parse_args().folder)
