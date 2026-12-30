"""Measure the raw human mesh and label the four orthographic preview views."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
import trimesh

from summarize_benchmark import mesh_metrics


def silhouette_iou(mesh, image, horizontal_axis, direction=1):
    """Compare silhouettes after normalizing only vertical size and centering."""
    width = 384
    height = 360
    with Image.open(image) as reference:
        alpha = reference.getchannel("A").point(lambda a: 255 if a >= 128 else 0)
        crop = alpha.crop(alpha.getbbox())
        scaled = crop.resize((round(crop.width*height/crop.height),height),Image.Resampling.NEAREST)
    ref = Image.new("1",(width,height+24))
    ref.paste(scaled.convert("1"),((width-scaled.width)//2,12))
    xy = mesh.vertices[:,[horizontal_axis,2]].copy()
    xy[:,0] *= direction
    xy[:,0] -= (xy[:,0].max()+xy[:,0].min())/2
    xy[:,1] -= xy[:,1].min()
    xy *= (height-1)/xy[:,1].max()
    xy[:,0] += width/2
    xy[:,1] = height+11-xy[:,1]
    generated = Image.new("1",ref.size)
    draw = ImageDraw.Draw(generated)
    for face in mesh.faces:
        draw.polygon([tuple(point) for point in xy[face]],fill=1)
    a,b = np.asarray(ref,dtype=bool),np.asarray(generated,dtype=bool)
    return float(np.count_nonzero(a & b)/np.count_nonzero(a | b))


def analyze(root, view_names, resolution):
    run = root/f"r{resolution}"
    glb = run/"0/mesh.glb"
    mesh = trimesh.load(glb,force="mesh",process=False)
    result = mesh_metrics(glb)
    sizes = sorted((len(m.faces) for m in mesh.split(only_watertight=False)),reverse=True)
    result["face_counts_by_component"] = sizes
    result["normalized_silhouette_iou"] = {
        "front": silhouette_iou(mesh,root/"Referencia/reference.png",1),
        "back": silhouette_iou(mesh,root/"Referencia/control-back.png",1,-1),
        "side": silhouette_iou(mesh,root/"Referencia/control-side.png",0,-1),
    }
    result["rgb_p05_p50_p95"] = np.percentile(mesh.visual.vertex_colors[:,:3],[5,50,95],axis=0).tolist()
    lower = mesh.bounds[0,2]
    height = mesh.extents[2]
    sections = []
    for ratio in (.12,.22,.35,.43,.48,.53,.58,.63,.68,.73,.82,.9):
        z = lower + height*ratio
        plane = mesh.section(plane_origin=[0,0,z],plane_normal=[0,0,1])
        rings = [] if plane is None else [
            [float(polyline[:,1].min()),float(polyline[:,1].max())]
            for polyline in plane.discrete
        ]
        sections.append({"relative_height":ratio,"closed_loops":len(rings),"y_intervals":sorted(rings)})
    result["horizontal_sections"] = sections
    (run/"geometria.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    side = 384
    sheet = Image.new("RGB",(side*4,side+28),"#222222")
    draw = ImageDraw.Draw(sheet)
    for index,(name,axis) in enumerate(zip(("Frente","Costas","Lateral 1","Lateral 2"),view_names)):
        draw.text((index*side+12,8),name,fill="white")
        with Image.open(run/f"preview-{axis}.png") as img:
            sheet.paste(img.convert("RGB").resize((side,side),Image.Resampling.LANCZOS),(index*side,28))
    sheet.save(run/"vistas.png")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("experiment",type=Path)
    p.add_argument("--views",nargs=4,required=True)
    p.add_argument("--resolution",type=int,default=192)
    args=p.parse_args()
    analyze(args.experiment,args.views,args.resolution)
