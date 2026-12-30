"""Small method controls for nearest-surface Shrinkwrap and voxel remesh."""
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Matrix

sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from retopo_human import anatomical_landmarks, structured
from postprocess_object import activate, source_mesh, surface


def main():
    input_path,dest=map(Path,sys.argv[sys.argv.index("--")+1:])
    dest.mkdir()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    source,_,_=source_mesh(input_path,"triposr-raw",1.8)
    source.data.transform(Matrix.Rotation(math.radians(-90),4,"Z"))
    tree=surface(source.data)[0]
    height,sections,measured=anatomical_landmarks(source,tree)
    base,_=structured(tree,height,sections,measured,2000,use_projection=False)
    activate(base)
    modifier=base.modifiers.new("Nearest surface control","SHRINKWRAP")
    modifier.target=source
    modifier.wrap_method="NEAREST_SURFACEPOINT"
    modifier.offset=.001
    bpy.ops.object.modifier_apply(modifier=modifier.name)
    bpy.ops.export_scene.gltf(filepath=str(dest/"shrinkwrap.glb"),use_selection=True,export_yup=True)
    voxel=source.copy()
    voxel.data=source.data.copy()
    bpy.context.collection.objects.link(voxel)
    activate(voxel)
    voxel.data.remesh_voxel_size=.018
    bpy.ops.object.voxel_remesh()
    voxel.data.calc_loop_triangles()
    initial=len(voxel.data.loop_triangles)
    if initial>2000:
        modifier=voxel.modifiers.new("Comparable triangle budget","DECIMATE")
        modifier.ratio=2000/initial
        modifier.use_collapse_triangulate=True
        bpy.ops.object.modifier_apply(modifier=modifier.name)
    bpy.ops.export_scene.gltf(filepath=str(dest/"voxel.glb"),use_selection=True,export_yup=True)
    (dest/"metodos.json").write_text(json.dumps(
        dict(shrinkwrap="NEAREST_SURFACEPOINT, offset 0.001",voxel_size=.018,
             voxel_triangles_before_reduction=initial),indent=2))


if __name__=="__main__":
    main()
