"""Bake normalized static GLB meshes into GTA SA DFF, BC1 TXD and COL3."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import struct
import sys
import zlib

import bmesh
import bpy
from mathutils import Matrix, Vector, geometry
from mathutils.bvhtree import BVHTree
import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from dff_inspector import inspect_dff
from txd_inspector import compare_dff_textures, inspect_txd
from txd_inspector.writer import read_bc1_txd, write_txd

AXIS_TAG = "gta_pipeline_axes"
CANONICAL = "gltf-y-up-v1"
TARGETS = (250, 500, 1000, 2000)
SIZES = (128, 256, 512)


def activate(obj):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def bounds(obj):
    points = np.array([tuple(v.co) for v in obj.data.vertices])
    return points.min(axis=0), points.max(axis=0)


def clean(obj):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    before = len(bm.faces)
    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=1e-6)
    bmesh.ops.dissolve_degenerate(bm, edges=list(bm.edges), dist=1e-6)
    bmesh.ops.triangulate(bm, faces=list(bm.faces))
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.calc_area() <= 1e-12],
                     context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return before - len(obj.data.polygons)


def source_mesh(path, axes, height):
    bpy.ops.import_scene.gltf(filepath=str(path))
    objects = [o for o in bpy.context.selected_objects if o.type == "MESH"]
    if not objects:
        raise ValueError("GLB has no mesh")
    tags = {o.get(AXIS_TAG) for o in objects}
    if tags - {None, CANONICAL} or len(tags) != 1:
        raise ValueError("Unknown or mixed axis conventions")
    raw = axes == "triposr-raw" and tags == {None}
    correction = Matrix.Rotation(-math.pi / 2, 4, "X") if raw else Matrix.Identity(4)
    # Bake each imported world transform once, then work in local Z-up coords.
    for obj in objects:
        world = obj.matrix_world.copy()
        obj.data = obj.data.copy()
        obj.parent = None
        obj.matrix_world = Matrix.Identity(4)
        obj.data.transform(correction @ world)
    activate(objects[0])
    for obj in objects[1:]:
        obj.select_set(True)
    if len(objects) > 1:
        bpy.ops.object.join()
    obj = objects[0]
    removed = clean(obj)
    lo, hi = bounds(obj)
    if not np.isfinite([lo, hi]).all() or hi[2] - lo[2] <= 1e-6:
        raise ValueError("Invalid object bounds")
    origin = Vector(((lo[0]+hi[0])/2, (lo[1]+hi[1])/2, lo[2]))
    scale = height / (hi[2] - lo[2])
    for vertex in obj.data.vertices:
        vertex.co = (vertex.co - origin) * scale
    obj[AXIS_TAG] = CANONICAL
    obj.hide_render = True
    return obj, raw, removed


def simplified(source, target):
    obj = source.copy()
    obj.data = source.data.copy()
    bpy.context.collection.objects.link(obj)
    obj.hide_render = False
    activate(obj)
    # Collapse uses quadric error. Weight vertices away from sharp features more.
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.normal_update()
    weight = obj.vertex_groups.new(name="Collapse preference")
    protected = {v.index for e in bm.edges
                 if e.is_manifold and e.calc_face_angle() > math.radians(35)
                 for v in e.verts}
    weight.add(list(range(len(obj.data.vertices))), 1.0, "REPLACE")
    if protected:
        weight.add(sorted(protected), .20, "REPLACE")
    bm.free()
    mod = obj.modifiers.new("Quadric collapse", "DECIMATE")
    mod.ratio = min(1., target / len(obj.data.polygons))
    mod.use_collapse_triangulate = True
    mod.vertex_group = weight.name
    mod.vertex_group_factor = 1.0
    bpy.ops.object.modifier_apply(modifier=mod.name)
    clean(obj)
    obj.vertex_groups.clear()
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(68), island_margin=.02)
    bpy.ops.object.mode_set(mode="OBJECT")
    return obj


def surface(mesh):
    mesh.calc_loop_triangles()
    attr = mesh.color_attributes.active_color
    if attr is None:
        raise ValueError("Source mesh needs vertex colors")
    xyz = [v.co.copy() for v in mesh.vertices]
    triangles = [tuple(t.vertices) for t in mesh.loop_triangles]
    colors = np.asarray([[tuple(attr.data[i].color_srgb)[:3] for i in
                          (t.vertices if attr.domain == "POINT" else t.loops)]
                         for t in mesh.loop_triangles])
    return BVHTree.FromPolygons(xyz, triangles, all_triangles=True), xyz, triangles, colors


def bake(obj, high, size=512):
    tree, points, faces, colors = high
    mesh = obj.data
    mesh.calc_loop_triangles()
    uv = mesh.uv_layers.active.data
    rgb = np.zeros((size, size, 3), dtype=np.float32)
    covered = np.zeros((size, size), dtype=bool)
    distances = []
    for tri in mesh.loop_triangles:
        st = np.array([tuple(uv[i].uv) for i in tri.loops]) * size - .5
        lo = np.maximum(np.floor(st.min(axis=0)).astype(int), 0)
        hi = np.minimum(np.ceil(st.max(axis=0)).astype(int), size-1)
        a, b = st[1]-st[0], st[2]-st[0]
        det = a[0]*b[1]-a[1]*b[0]
        if abs(det) < 1e-10 or np.any(lo > hi):
            continue
        x, y = np.meshgrid(np.arange(lo[0], hi[0]+1), np.arange(lo[1], hi[1]+1))
        dx, dy = x-st[0,0], y-st[0,1]
        u, v = (dx*b[1]-dy*b[0])/det, (dy*a[0]-dx*a[1])/det
        inside = (u >= -1e-7) & (v >= -1e-7) & (u+v <= 1+1e-7)
        p0, p1, p2 = [mesh.vertices[i].co for i in tri.vertices]
        for ix, iy, s, t in zip(x[inside], y[inside], u[inside], v[inside]):
            point = p0 + (p1-p0)*float(s) + (p2-p0)*float(t)
            hit, _, face, distance = tree.find_nearest(point)
            q0, q1, q2 = (points[i] for i in faces[face])
            # Interpolate in the high triangle using a barycentric transform.
            weights = geometry.barycentric_transform(hit, q0, q1, q2,
                        Vector((1,0,0)), Vector((0,1,0)), Vector((0,0,1)))
            rgb[iy, ix] = np.asarray(weights) @ colors[face]
            covered[iy, ix] = True
            distances.append(distance)
    if not distances:
        raise ValueError("UV rasterization produced no texels")
    coverage = float(covered.mean())
    # Extend island colors into the gutter before generating lower resolutions.
    for _ in range(8):
        fill = covered.copy()
        for dst, src in [(np.s_[1:,:], np.s_[:-1,:]), (np.s_[:-1,:], np.s_[1:,:]),
                         (np.s_[:,1:], np.s_[:,:-1]), (np.s_[:,:-1], np.s_[:,1:])]:
            mask = covered[src] & ~fill[dst]
            rgb[dst][mask] = rgb[src][mask]
            fill[dst] |= mask
        covered = fill
    return rgb, coverage, float(np.percentile(distances, 95))


def png(path, pixels):
    height, width, _ = pixels.shape
    def chunk(name, data):
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" +
                     chunk(b"IHDR", struct.pack(">IIBBBBB", width,height,8,6,0,0,0)) +
                     chunk(b"IDAT", zlib.compress(b"".join(b"\0"+row.tobytes() for row in pixels))) +
                     chunk(b"IEND", b""))


def texture(atlas, size, folder, stem):
    factor = atlas.shape[0] // size
    rgb = atlas.reshape(size,factor,size,factor,3).mean(axis=(1,3))[::-1]
    rgba = np.full((size,size,4),255,dtype=np.uint8)
    rgba[:,:,:3] = np.uint8(np.clip(np.rint(rgb*255),0,255))
    path = folder / f"{stem}.png"
    png(path,rgba)
    txd = folder / f"{stem}.txd"
    txd.write_bytes(write_txd(stem,size,size,rgba.tobytes(),"BC1"))
    _, _, _, decoded = read_bc1_txd(txd)
    bc1 = np.frombuffer(decoded, dtype=np.uint8).reshape(size,size,4)
    preview = folder / f"{stem}_bc1.png"
    png(preview, bc1)
    valid = np.any(rgba[:,:,:3] > 0, axis=2)
    error = np.abs(rgba[:,:,:3].astype(float) - bc1[:,:,:3])
    return bpy.data.images.load(str(preview),check_existing=False), float(error[valid].mean())


def collision(source, root, stem):
    lo, hi = bounds(source)
    collection = bpy.data.collections.new(stem)
    bpy.context.scene.collection.children.link(collection)
    collection.dff.auto_bounds = True
    bpy.ops.mesh.primitive_cube_add(size=1, location=Vector((lo+hi)/2))
    box = bpy.context.object
    box.dimensions = hi-lo
    for original in list(box.users_collection):
        original.objects.unlink(box)
    collection.objects.link(box)
    box.dff.type = "COL"
    activate(box)
    path = root / f"{stem}.col"
    bpy.ops.export_col.scene(filepath=str(path),only_selected=True,export_version="3")
    payload = path.read_bytes()
    if payload[:4] != b"COL3" or struct.unpack_from("<I",payload,4)[0]+8 != len(payload):
        raise ValueError("Invalid COL3 container")
    from bl_ext.user_default.dragonff.gtaLib.col import coll
    parsed = coll()
    parsed.load_memory(payload)
    if len(parsed.models) != 1 or parsed.models[0].model_name != stem:
        raise ValueError("COL model name mismatch")
    model = parsed.models[0]
    if model.version != 3 or len(model.mesh_faces) != 12 or len(model.mesh_verts) != 8:
        raise ValueError("Unexpected collision box topology")
    actual = np.asarray(model.mesh_verts, dtype=float)
    if not np.allclose(actual.min(axis=0), lo, atol=.009) or not np.allclose(actual.max(axis=0), hi, atol=.009):
        raise ValueError("Collision box bounds differ from source")
    bpy.data.objects.remove(box,do_unlink=True)
    return path


def setup_preview(height):
    scene = bpy.context.scene
    center = Vector((0,0,height/2))
    scene.world = bpy.data.worlds.new("Studio")
    scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value = .45
    for direction, strength in [((3,-4,5),120),((-4,-2,2),80),((1,5,4),90)]:
        bpy.ops.object.light_add(type="AREA",location=center+Vector(direction)*height)
        light = bpy.context.object
        light.rotation_euler = (center-light.location).to_track_quat("-Z","Y").to_euler()
        light.data.energy = strength*height**2
        light.data.size = 3*height
    bpy.ops.object.camera_add()
    cam = bpy.context.object
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = 1.45*height
    scene.camera = cam
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 8
    scene.cycles.use_denoising = True
    scene.render.resolution_x = scene.render.resolution_y = 384
    scene.render.resolution_percentage = 100
    return center, cam


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--axes",choices=("triposr-raw","gltf"),required=True)
    parser.add_argument("--height",type=float,required=True)
    parser.add_argument("--name",required=True)
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    if not re.fullmatch(r"[a-z0-9_]{1,20}",args.name) or not math.isfinite(args.height) or args.height <= 0:
        parser.error("Provide a positive height and a short lowercase GTA name")
    allowed = (Path(os.environ.get("GTA_SA_TOOLKIT_LAB", Path.cwd())) / "Output/ExperimentosAtivos").resolve()
    if not args.output.resolve().is_relative_to(allowed):
        parser.error("Use Output/ExperimentosAtivos for generated files")
    args.output.mkdir(parents=True, exist_ok=False)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.preferences.addon_enable(module="bl_ext.user_default.dragonff")
    source, adjusted, removed = source_mesh(args.source,args.axes,args.height)
    high = surface(source.data)
    col = collision(source,args.output,args.name)
    center, camera = setup_preview(args.height)
    with args.source.open("rb") as file:
        sha = hashlib.file_digest(file,"sha256").hexdigest()
    report = dict(source=str(args.source),sha256=sha,axis_correction=adjusted,
                  height=args.height,removed_source_faces=removed,variants=[])
    for target in TARGETS:
        obj = simplified(source,target)
        obj.name = args.name
        atlas, coverage, distance = bake(obj,high)
        mat = bpy.data.materials.new(args.name)
        mat.use_nodes = True
        tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
        tex.label = args.name
        shader = mat.node_tree.nodes["Principled BSDF"]
        shader.inputs["Roughness"].default_value = .85
        mat.node_tree.links.new(tex.outputs["Color"],shader.inputs["Base Color"])
        obj.data.materials.clear()
        obj.data.materials.append(mat)
        for polygon in obj.data.polygons:
            polygon.material_index = 0
        dff_original = None
        for size in SIZES:
            folder = args.output / f"t{target}" / f"tex{size}"
            folder.mkdir(parents=True)
            tex.image, bc1_error = texture(atlas,size,folder,args.name)
            shutil.copyfile(col,folder/col.name)
            dff_path = folder / f"{args.name}.dff"
            activate(obj)
            if dff_original is None:
                result = bpy.ops.export_dff.scene(filepath=str(dff_path),export_version="0x36003",
                                                 export_coll=False,only_selected=True)
                if "FINISHED" not in result:
                    raise RuntimeError("DragonFF DFF export failed")
                dff_original = dff_path
            else:
                shutil.copyfile(dff_original,dff_path)
            dff = inspect_dff(dff_path)
            txd = inspect_txd(folder / f"{args.name}.txd")
            matches = compare_dff_textures(dff,txd)
            if not matches or any(m.status != "matched" for m in matches):
                raise ValueError(f"Texture mismatch: {matches}")
            if size == 256:
                bpy.ops.export_scene.gltf(filepath=str(folder / f"{args.name}.glb"),
                    export_format="GLB",export_yup=True,export_extras=True,use_selection=True)
            row = dict(target=target,texture=size,triangles=sum(g.triangle_count for g in dff.geometries),
                       vertices=sum(g.vertex_count for g in dff.geometries),
                       txd_bytes=(folder / f"{args.name}.txd").stat().st_size,
                       dff_bytes=dff_path.stat().st_size,coverage=coverage,
                       distance_p95=distance,bc1_mean_rgb_error=bc1_error,texture_status=[m.status for m in matches])
            report["variants"].append(row)
            (args.output/"report.json").write_text(json.dumps(report,indent=2))
            for angle, direction in [("front",(2,-5,1.3)),("back",(-2,5,1.3))]:
                camera.location = center+Vector(direction)*args.height
                camera.rotation_euler = (center-camera.location).to_track_quat("-Z","Y").to_euler()
                bpy.context.scene.render.filepath = str(folder/f"{angle}.png")
                bpy.ops.render.render(write_still=True)
        bpy.data.objects.remove(obj,do_unlink=True)


if __name__ == "__main__":
    main()
