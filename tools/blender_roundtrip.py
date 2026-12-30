"""Exercise DragonFF with an original, synthetic skinned triangle in memory."""

import argparse
import json
from pathlib import Path
import sys
import tempfile

sys.dont_write_bytecode = True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-root", required=True)
    parser.add_argument("--addon-module", required=True)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    import bpy

    if not bpy.app.background or getattr(bpy.app, "online_access", False):
        raise RuntimeError("Background and offline mode are required")
    if "FINISHED" not in bpy.ops.preferences.addon_enable(module=args.addon_module):
        raise RuntimeError("DragonFF could not be enabled")
    root = Path(args.output_root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    output = Path(tempfile.mkdtemp(prefix="roundtrip-", dir=root))
    dff_path, txd_path = output / "synthetic.dff", output / "synthetic.txd"

    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    armature = bpy.data.armatures.new("SyntheticRig")
    rig = bpy.data.objects.new("SyntheticRig", armature)
    bpy.context.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bone = armature.edit_bones.new("Root")
    bone.head, bone.tail = (0, 0, 0), (0, 0, 1)
    bpy.ops.object.mode_set(mode="OBJECT")
    armature.bones["Root"]["bone_id"] = 0
    armature.bones["Root"]["type"] = 0

    mesh = bpy.data.meshes.new("SyntheticMesh")
    mesh.from_pydata([(0, 0, 0), (1, 0, 0), (0, 0, 1)], [], [(0, 1, 2)])
    mesh.update()
    uv = mesh.uv_layers.new(name="UVMap")
    for loop, coord in zip(uv.data, ((0, 0), (1, 0), (0, 1))):
        loop.uv = coord
    obj = bpy.data.objects.new("SyntheticMesh", mesh)
    bpy.context.collection.objects.link(obj)
    obj.parent = rig
    modifier = obj.modifiers.new("Armature", "ARMATURE")
    modifier.object = rig
    group = obj.vertex_groups.new(name="Root")
    group.add([0, 1, 2], 1.0, "REPLACE")

    image = bpy.data.images.new("sample_tex", width=4, height=4, alpha=True)
    image.pixels[:] = [0.5, 0.25, 0.75, 1.0] * 16
    image.update()
    mat = bpy.data.materials.new("SyntheticMaterial")
    mat.use_nodes = True
    node = mat.node_tree.nodes.new("ShaderNodeTexImage")
    node.image, node.label = image, "sample_tex"
    shader = mat.node_tree.nodes.get("Principled BSDF")
    mat.node_tree.links.new(node.outputs["Color"], shader.inputs["Base Color"])
    mesh.materials.append(mat)

    result = bpy.ops.export_dff.scene(filepath=str(dff_path), export_version="0x36003",
                                      export_coll=False, only_selected=False)
    if "FINISHED" not in result or not dff_path.is_file():
        raise RuntimeError(f"DFF export failed: {result}")
    result = bpy.ops.scene.dragonff_txd_export(filepath=str(txd_path), only_used_textures=True)
    if "FINISHED" not in result or not txd_path.is_file():
        raise RuntimeError(f"TXD export failed: {result}")

    project = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(project))
    from dff_inspector import inspect_dff
    from txd_inspector import compare_dff_textures, inspect_txd
    from pedestrian_validator import validate_reports
    dff, txd = inspect_dff(dff_path), inspect_txd(txd_path)
    report = validate_reports(dff, txd)
    if not report.structurally_valid or not report.complete:
        raise RuntimeError(f"Validation failed: {report.findings}")
    matches = compare_dff_textures(dff, txd)
    if len(matches) != 1 or matches[0].status != "matched" or not dff.geometry_rigs[0].skin:
        raise RuntimeError("Exported skin or texture reference did not round-trip")

    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for path in (dff_path, txd_path):
        result = bpy.ops.import_scene.dff(filepath=str(path), load_images=False)
        if "FINISHED" not in result:
            raise RuntimeError(f"Import failed for {path.name}: {result}")
    imported_meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    imported_rigs = [o for o in bpy.context.scene.objects if o.type == "ARMATURE"]
    imported_image = bpy.data.images.get("synthetic.txd/sample_tex/0")
    if not imported_meshes or not imported_rigs or imported_image is None:
        raise RuntimeError("Reimport did not produce the expected mesh, armature and TXD image")
    if not any(m.type == "ARMATURE" for o in imported_meshes for m in o.modifiers):
        raise RuntimeError("Reimported mesh has no armature modifier")
    if not any(node.type == "TEX_IMAGE" and node.image == imported_image
               for o in imported_meshes for slot in o.material_slots if slot.material
               and slot.material.use_nodes for node in slot.material.node_tree.nodes):
        raise RuntimeError("Imported TXD image was not linked to the reimported material")
    print(json.dumps({"output": str(output), "vertices": dff.geometries[0].vertex_count,
                      "triangles": dff.geometries[0].triangle_count,
                      "textures": len(txd.textures), "complete": report.complete,
                      "structurally_valid": report.structurally_valid,
                      "findings": [f.code for f in report.findings],
                      "reimport_meshes": len(imported_meshes), "reimport_rigs": len(imported_rigs),
                      "reimport_image": imported_image.name}))


if __name__ == "__main__":
    main()
