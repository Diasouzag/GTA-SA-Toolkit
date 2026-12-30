"""Flag overlapping triangles without shared vertices in exported retopology meshes."""
import json
from pathlib import Path
import sys

import bmesh
import bpy
from mathutils.bvhtree import BVHTree


def measure(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(path))
    obj, = [o for o in bpy.context.selected_objects if o.type=="MESH"]
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm,verts=list(bm.verts),dist=1e-6)
    bmesh.ops.triangulate(bm,faces=list(bm.faces))
    bm.verts.index_update()
    verts=[v.co.copy() for v in bm.verts]
    faces=[tuple(v.index for v in f.verts) for f in bm.faces]
    face_sets=[set(f) for f in faces]
    tree=BVHTree.FromPolygons(verts,faces,all_triangles=True,epsilon=0)
    overlaps=[(a,b) for a,b in tree.overlap(tree) if a<b and not face_sets[a]&face_sets[b]]
    bm.free()
    return {"triangle_pairs_without_shared_vertices":len(overlaps)}


def main():
    root=Path(sys.argv[sys.argv.index("--")+1])
    assets=[p/"malha.glb" for p in sorted(root.iterdir()) if (p/"malha.glb").is_file()]
    assets += sorted((root/"Controles").glob("*.glb"))
    report={str(p.relative_to(root)):measure(p) for p in assets}
    (root/"sobreposicoes.json").write_text(json.dumps(report,indent=2))


if __name__=="__main__":
    main()
