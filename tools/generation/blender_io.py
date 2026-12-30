"""Synthetic reference or GLB/OBJ import, in an isolated Blender process."""
import bpy, sys, json, math, os
from pathlib import Path
from mathutils import Matrix, Vector
src, folder=sys.argv[sys.argv.index("--")+1:]
root=Path(folder)
bpy.ops.wm.read_factory_settings(use_empty=True)
scene=bpy.context.scene
if src=="reference":
    def part(name,p,size,color,bevel=.02,angle=0):
        bpy.ops.mesh.primitive_cube_add(size=1,location=p)
        o=bpy.context.object
        o.name=name
        o.dimensions=size
        bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
        o.rotation_euler.y=angle
        m=o.modifiers.new("edge","BEVEL")
        m.width=bevel
        m.segments=4
        bpy.ops.object.modifier_apply(modifier=m.name)
        mat=bpy.data.materials.new(name)
        mat.use_nodes=True
        mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value=(*color,1)
        o.data.materials.append(mat)
    green=(.018,.17,.15)
    brass=(.75,.39,.095)
    dark=(.012,.02,.022)
    part("cast iron",(0,0,0),(1.45,.75,1.84),green,.12)
    part("base",(0,0,-.91),(1.55,.85,.14),dark,.04)
    part("cap",(0,0,.89),(1.62,.92,.2),green,.08)
    part("lip",(0,0,.805),(1.56,.88,.05),brass)
    part("slot trim",(0,-.40,.48),(1.12,.08,.25),brass,.035)
    part("slot",(0,-.45,.48),(.96,.04,.13),dark)
    part("rim",(0,-.39,-.25),(1.21,.08,.93),dark,.035)
    part("door",(0,-.43,-.25),(1.15,.07,.87),green,.03)
    part("letter",(0,-.48,-.2),(.57,.045,.34),brass)
    for s in [-1,1]:
        part("fold",(.133*s,-.507,-.13),(.31,.015,.025),dark,.005,-.53*s)
        part("hinge",(-.56,-.48,-.25+.28*s),(.09,.08,.14),brass)
    part("lock",(.45,-.49,-.26),(.105,.08,.16),brass)
    bpy.ops.export_scene.gltf(filepath=str(root/"control.glb"),export_format="GLB")
    bpy.ops.object.camera_add(location=(2.6,-6,1.8))
    cam=bpy.context.object
    scene.camera=cam
    cam.rotation_euler=(-cam.location).to_track_quat("-Z","Y").to_euler()
    cam.data.type="ORTHO"
    cam.data.ortho_scale=2.85
    scene.world=bpy.data.worlds.new("studio")
    scene.world.color=(.55,.55,.55)
    bpy.ops.object.light_add(type="AREA",location=(-2,-4,4))
    l=bpy.context.object
    l.rotation_euler=(-l.location).to_track_quat("-Z","Y").to_euler()
    l.data.energy=500
    l.data.size=4
    scene.render.engine="CYCLES"
    scene.cycles.samples=6
    scene.render.resolution_x=scene.render.resolution_y=512
    scene.render.resolution_percentage=100
    scene.render.film_transparent=True
    scene.render.image_settings.color_mode="RGBA"
    scene.render.filepath=str(root/"mailbox.png")
    bpy.ops.render.render(write_still=True)
else:
    op=bpy.ops.import_scene.gltf if src.lower().endswith(".glb") else bpy.ops.wm.obj_import
    if "FINISHED" not in op(filepath=src): raise RuntimeError("import failed")
    if os.environ.get("TRIPOSR_SOURCE_AXES_PREVIEW") == "1":
        # Undo the glTF import basis change for this diagnostic only.
        correction = Matrix.Rotation(-math.pi / 2, 4, "X")
        for imported in scene.objects:
            if imported.parent is None:
                imported.matrix_world = correction @ imported.matrix_world
        bpy.context.view_layer.update()
    meshes=[o.data for o in scene.objects if o.type=="MESH"]
    if not meshes or not all(math.isfinite(c) for m in meshes for v in m.vertices for c in v.co):
        raise ValueError("invalid mesh")
    stats=dict(source=src,vertices=sum(len(m.vertices) for m in meshes),
               triangles=sum(len(m.loop_triangles) for m in meshes),
               uv_layers=sum(len(m.uv_layers) for m in meshes),
               color_layers=sum(len(m.color_attributes) for m in meshes),
               materials=len(bpy.data.materials))
    if not stats["triangles"]: raise ValueError("empty mesh")
    (root/"mesh.json").write_text(json.dumps(stats,indent=2))
    bpy.ops.wm.save_as_mainfile(filepath=str(root/"inspection.blend"))

    if root.joinpath("generation.log").is_file() or os.environ.get("TRIPOSR_FIXED_BENCHMARK_CAMERA") == "1":
        objects = [obj for obj in scene.objects if obj.type == "MESH"]
        corners = [obj.matrix_world @ Vector(co) for obj in objects for co in obj.bound_box]
        lo = Vector(tuple(min(co[i] for co in corners) for i in range(3)))
        hi = Vector(tuple(max(co[i] for co in corners) for i in range(3)))
        center = (lo + hi) / 2
        span = max(hi - lo)
        if os.environ.get("TRIPOSR_FIXED_BENCHMARK_CAMERA") == "1":
            center = Vector((0, 0, 0))
            span = 1.2
        stats["world_bounds"] = [list(lo), list(hi)]
        (root / "mesh.json").write_text(json.dumps(stats, indent=2))

        # Expose the imported vertex colors directly in the preview.
        for mesh in meshes:
            if not mesh.color_attributes:
                continue
            material = bpy.data.materials.new("Preview vertex colors")
            material.use_nodes = True
            nodes = material.node_tree.nodes
            color = nodes.new("ShaderNodeVertexColor")
            color.layer_name = mesh.color_attributes[0].name
            material.node_tree.links.new(color.outputs["Color"], nodes["Principled BSDF"].inputs["Base Color"])
            mesh.materials.clear()
            mesh.materials.append(material)
            for polygon in mesh.polygons:
                polygon.material_index = 0

        scene.world = bpy.data.worlds.new("Preview studio")
        scene.world.use_nodes = True
        scene.world.node_tree.nodes["Background"].inputs["Color"].default_value = (.3, .3, .3, 1)
        scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value = .5
        for offset, energy in [((3, -4, 5), 110), ((-4, 2, 2), 65), ((1, 4, 4), 90)]:
            bpy.ops.object.light_add(type="AREA", location=center + Vector(offset) * span)
            light = bpy.context.object
            light.rotation_euler = (center - light.location).to_track_quat("-Z", "Y").to_euler()
            light.data.energy = energy * span ** 2
            light.data.size = 4 * span
        bpy.ops.object.camera_add()
        camera = bpy.context.object
        camera.data.type = "ORTHO"
        camera.data.ortho_scale = span * 1.45
        scene.camera = camera
        scene.render.engine = "CYCLES"
        scene.cycles.device = "CPU"
        scene.cycles.samples = 12
        scene.cycles.use_denoising = True
        scene.render.resolution_x = scene.render.resolution_y = 512
        scene.render.resolution_percentage = 100
        views = [("a",(2,-5,1.4)),("b",(5,2,1.4)),("c",(-2,5,1.4)),("d",(-5,-2,1.4))]
        if os.environ.get("TRIPOSR_HUMAN_ORTHO_VIEWS") == "1":
            views = [("minus-y",(0,-5,0)),("plus-y",(0,5,0)),
                     ("plus-x",(5,0,0)),("minus-x",(-5,0,0))]
            camera.data.ortho_scale = span * 1.12
        for name, offset in views:
            camera.location = center + Vector(offset) * span
            camera.rotation_euler = (center - camera.location).to_track_quat("-Z", "Y").to_euler()
            scene.render.filepath = str(root / f"preview-{name}.png")
            bpy.ops.render.render(write_still=True)
