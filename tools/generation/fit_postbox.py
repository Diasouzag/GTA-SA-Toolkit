"""Fit the AI postbox to the original DFF envelope and export its collision."""
import json
from pathlib import Path
import sys

import bpy
from mathutils import Vector
import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from postprocess_object import activate, bounds, collision, setup_preview


def main():
    assets, experiment = map(Path,sys.argv[sys.argv.index("--")+1:])
    target = json.loads((experiment/"report.json").read_text())
    dst = experiment/"Ajuste"
    dst.mkdir()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.preferences.addon_enable(module="bl_ext.user_default.dragonff")
    from bl_ext.user_default.dragonff.gtaLib.col import coll
    original_col = coll()
    original_col.load_file(str(experiment/"01-Controle/dynamic2.col"))
    native, = (m for m in original_col.models if m.model_name.casefold()=="cj_postbox")
    (dst/"colisao-nativa.json").write_text(json.dumps(
        dict(version=native.version,model_id=native.model_id,bounds=native.bounds,
             boxes=native.boxes,spheres=native.spheres,
             vertices=native.mesh_verts,faces=native.mesh_faces),indent=2))
    bpy.ops.import_scene.gltf(filepath=str(assets/"mailbox.glb"))
    obj, = (o for o in bpy.context.selected_objects if o.type=="MESH")
    if obj.get("gta_pipeline_axes")!="gltf-y-up-v1":
        raise ValueError("Expected normalized GLB")
    bpy.context.view_layer.update()
    world = obj.matrix_world.copy()
    obj.parent = None
    from mathutils import Matrix
    obj.matrix_world = Matrix.Identity(4)
    obj.data.transform(world)
    lo,hi = bounds(obj)
    stock_min,stock_max = np.asarray(target["bounds"])
    scale = (stock_max-stock_min)/(hi-lo)
    for vertex in obj.data.vertices:
        vertex.co = Vector(stock_min + (np.asarray(vertex.co)-lo)*scale)
    obj.name="CJ_POSTBOX_L0"
    obj.data.update()
    material = bpy.data.materials.new("PostboxAtlas")
    material.use_nodes = True
    texture = material.node_tree.nodes.new("ShaderNodeTexImage")
    texture.image = bpy.data.images.load(str(assets/"mailbox_bc1.png"), check_existing=False)
    texture.label = "mailbox"
    shader = material.node_tree.nodes["Principled BSDF"]
    shader.inputs["Roughness"].default_value = .85
    material.node_tree.links.new(texture.outputs["Color"],shader.inputs["Base Color"])
    obj.data.materials.clear()
    obj.data.materials.append(material)
    for polygon in obj.data.polygons:
        polygon.material_index = 0
    activate(obj)
    result = bpy.ops.export_dff.scene(filepath=str(dst/"cj_postbox.dff"),export_version="0x36003",
                                     export_coll=False,only_selected=True)
    if "FINISHED" not in result:
        raise RuntimeError("DFF export failed")
    collision(obj,dst,"cj_postbox")
    center,cam = setup_preview(float(stock_max[2]-stock_min[2]))
    center = Vector((stock_min+stock_max)/2)
    cam.location = center+Vector((2,-5,1.3))*1.3
    cam.rotation_euler = (center-cam.location).to_track_quat("-Z","Y").to_euler()
    bpy.context.scene.render.filepath=str(dst/"previa.png")
    bpy.ops.render.render(write_still=True)
    (dst/"encaixe.json").write_text(json.dumps(
        dict(source_min=lo.tolist(),source_max=hi.tolist(),scale=scale.tolist(),
             fitted_bounds=[v.tolist() for v in bounds(obj)],axis_correction="already canonical"),
        indent=2))


if __name__=="__main__":
    main()
