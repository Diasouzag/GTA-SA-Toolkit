"""Procedural original low-poly courier. Run inside Blender background."""
import argparse
import math
from pathlib import Path
import sys
import json
import random

sys.dont_write_bytecode = True
import bpy
from mathutils import Vector

p = argparse.ArgumentParser()
p.add_argument("--output", required=True)
p.add_argument("--project", required=True)
p.add_argument("--addon", default="bl_ext.user_default.dragonff")
args = p.parse_args(sys.argv[sys.argv.index("--")+1:])
out = Path(args.output).resolve()
out.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, args.project)
if not bpy.app.background or bpy.app.online_access:
    raise RuntimeError("Offline background required")
bpy.ops.preferences.addon_enable(module=args.addon)
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)
scene = bpy.context.scene

# Coordinates in meters, front facing -Y. Bone IDs follow GTA SA conventions.
bones = [
 ("Root",0,None,(0,0,0),(0,0,.12)),
 ("Pelvis",1,"Root",(0,0,.87),(0,0,1.04)),
 ("Spine",2,"Pelvis",(0,0,1.04),(0,0,1.22)),
 ("Spine1",3,"Spine",(0,0,1.22),(0,0,1.43)),
 ("Neck",4,"Spine1",(0,0,1.43),(0,0,1.53)),
 ("Head",5,"Neck",(0,0,1.53),(0,0,1.78))]
for side, sign, base in [("L",1,21),("R",-1,31)]:
    s=sign
    bones += [(side+" Clavicle",base,"Neck",(0,0,1.42),(s*.19,0,1.42)),
              (side+" UpperArm",base+1,side+" Clavicle",(s*.19,0,1.42),(s*.42,0,1.21)),
              (side+" Forearm",base+2,side+" UpperArm",(s*.42,0,1.21),(s*.57,-.02,1.01)),
              (side+" Hand",base+3,side+" Forearm",(s*.57,-.02,1.01),(s*.60,-.02,.91))]
for side,s,base in [("L",1,41),("R",-1,51)]:
    bones += [(side+" Thigh",base,"Pelvis",(s*.105,0,.9),(s*.11,-.01,.49)),
              (side+" Calf",base+1,side+" Thigh",(s*.11,-.01,.49),(s*.11,0,.10)),
              (side+" Foot",base+2,side+" Calf",(s*.11,0,.10),(s*.11,-.15,.055)),
              (side+" Toe",base+3,side+" Foot",(s*.11,-.15,.055),(s*.11,-.22,.05))]
arm=bpy.data.armatures.new("CourierRig")
rig=bpy.data.objects.new("CourierRig",arm)
scene.collection.objects.link(rig)
bpy.context.view_layer.objects.active=rig
rig.select_set(True)
bpy.ops.object.mode_set(mode="EDIT")
for name,idx,parent,h,t in bones:
    b=arm.edit_bones.new(name)
    b.head=h
    b.tail=t
    if parent: b.parent=arm.edit_bones[parent]
bpy.ops.object.mode_set(mode="OBJECT")
for name,idx,*_ in bones:
    arm.bones[name]["bone_id"]=idx
    arm.bones[name]["type"]=0

# Original palette atlas with subtle deterministic woven variations.
palette=[(0.09,.27,.28),(.15,.38,.36),(.09,.13,.18),(.27,.20,.15),
         (.62,.36,.22),(.22,.12,.075),(.83,.65,.36),(.75,.53,.34),
         (.12,.17,.22),(.35,.42,.39),(.86,.79,.62),(.045,.055,.07),
         (.39,.24,.15),(.16,.32,.34),(.55,.32,.16),(.78,.56,.27)]
size=256
img=bpy.data.images.new("courier_atlas",width=size,height=size,alpha=True)
pixels=[]
rng=random.Random(42)
for y in range(size):
    for x in range(size):
        cell=(y//64)*4+x//64
        c=palette[cell]
        d=1+rng.uniform(-.035,.035)+(.025 if (x+y)%7==0 else 0)
        pixels.extend([min(1,v*d) for v in c]+[1.0])
img.pixels.foreach_set(pixels)
img.update()
img.filepath_raw=str(out/"courier_atlas.png")
img.file_format="PNG"
img.save()
img.pack()
mat=bpy.data.materials.new("CourierAtlas")
mat.use_nodes=True
nodes=mat.node_tree.nodes
tex=nodes.new("ShaderNodeTexImage")
tex.image=img
bs=nodes.get("Principled BSDF")
bs.inputs["Roughness"].default_value=.85
mat.node_tree.links.new(tex.outputs["Color"],bs.inputs["Base Color"])

verts=[]; faces=[]; colors=[]; weights=[]
def ringpart(rings, color, weight, n=8):
    """Elliptical horizontal rings (x,y,z,rx,ry), capped and triangulated."""
    start=len(verts)
    for x,y,z,rx,ry in rings:
        for j in range(n):
            a=2*math.pi*j/n
            v=(x+rx*math.cos(a),y+ry*math.sin(a),z)
            verts.append(v)
            weights.append(weight(v) if callable(weight) else {weight:1.0})
    def face(f):
        faces.append(tuple(f)); colors.append(color)
    face([start+j for j in reversed(range(n))])
    for k in range(len(rings)-1):
        for j in range(n):
            a=start+k*n+j; b=start+k*n+(j+1)%n
            face((a,b,b+n,a+n))
    end=start+(len(rings)-1)*n
    face([end+j for j in range(n)])
def blend(a,b,axis,lo,hi):
    def fn(v):
        t=max(0.,min(1.,(v[axis]-lo)/(hi-lo)))
        return {a:1-t,b:t}
    return fn
def oval(x,y,z,rx,ry,rz,c,b,n=8):
    ringpart([(x,y,z-rz,rx*.48,ry*.48),(x,y,z-rz*.55,rx*.88,ry*.88),
              (x,y,z,rx,ry),(x,y,z+rz*.55,rx*.88,ry*.88),
              (x,y,z+rz,rx*.45,ry*.45)],c,b,n)

ringpart([(0,0,.82,.17,.11),(0,0,.96,.19,.12),(0,0,1.05,.15,.105)],2,"Pelvis")
ringpart([(0,0,1.01,.16,.11),(0,0,1.18,.18,.115),
          (0,0,1.37,.235,.125),(0,0,1.44,.16,.10)],0,
         blend("Spine","Spine1",2,1.10,1.33))
ringpart([(0,0,1.02,.17,.115),(0,0,1.055,.165,.113)],3,"Pelvis")
ringpart([(0,0,1.42,.075,.07),(0,0,1.55,.07,.065)],4,"Neck")
oval(0,-.012,1.655,.108,.105,.145,4,"Head",10)
oval(0,-.11,1.655,.033,.042,.04,4,"Head",6)
oval(0,.01,1.755,.115,.108,.064,5,"Head",10)
# Forehead band and hair crest
ringpart([(0,.008,1.729,.114,.109),(0,.008,1.75,.116,.11)],6,"Head",10)
for s,side in [(1,"L"),(-1,"R")]:
    oval(s*.108,0,1.645,.026,.03,.048,4,"Head",6)
    oval(s*.044,-.102,1.68,.026,.013,.016,10,"Head",8)
    oval(s*.044,-.114,1.68,.011,.007,.013,11,"Head",6)
    oval(s*.044,-.102,1.703,.033,.012,.009,5,"Head",6)
    # trousers and joint rings, blended around knees
    ringpart([(s*.11,0,.49,.071,.079),(s*.11,0,.62,.087,.09),
              (s*.10,0,.83,.095,.10),(s*.10,0,.9,.085,.09)],2,
             blend(side+" Calf",side+" Thigh",2,.44,.56))
    ringpart([(s*.11,0,.13,.053,.06),(s*.11,.01,.29,.071,.08),
              (s*.11,0,.43,.071,.075),(s*.11,0,.51,.068,.075)],2,
             blend(side+" Calf",side+" Thigh",2,.44,.56))
    ringpart([(s*.11,-.065,.025,.075,.16),(s*.11,-.065,.07,.077,.16),
              (s*.11,-.025,.13,.062,.105)],3,side+" Foot")
    ringpart([(s*.11,-.065,.018,.077,.163),(s*.11,-.065,.038,.077,.163)],9,side+" Foot")
    for yy in [-.145,-.115,-.085]:
        oval(s*.11,yy,.112,.038,.008,.009,6,side+" Foot",6)
    # sleeves, cuffs and hands
    ringpart([(s*.42,0,1.20,.065,.072),(s*.33,0,1.30,.084,.088),
              (s*.21,0,1.41,.091,.095)],1,side+" UpperArm")
    ringpart([(s*.565,-.02,1.025,.047,.055),(s*.50,-.01,1.11,.060,.066),
              (s*.42,0,1.21,.065,.072)],4,
             blend(side+" Forearm",side+" UpperArm",2,1.16,1.25))
    ringpart([(s*.56,-.02,1.02,.05,.057),(s*.55,-.02,1.055,.052,.059)],6,side+" Forearm")
    oval(s*.587,-.02,.956,.048,.054,.084,4,side+" Hand")
    oval(s*.552,-.055,.967,.021,.025,.046,4,side+" Hand",6)
    oval(s*.19,0,1.405,.088,.096,.079,1,side+" UpperArm")
oval(0,-.103,1.607,.038,.012,.008,5,"Head",8)
ringpart([(0,0,1.427,.105,.083),(0,0,1.455,.095,.077)],1,"Neck")
# Courier cross-body strap, chest pocket and back satchel
ringpart([(0,.13,1.08,.14,.075),(0,.15,1.28,.15,.075),
          (0,.13,1.35,.12,.06)],3,"Spine1")
oval(0,.205,1.29,.13,.035,.08,6,"Spine1")
oval(-.11,-.112,1.31,.073,.028,.08,6,"Spine1")
# diagonal strap made as flat strips on front
start=len(verts)
for i in range(6):
    t=i/5
    x=-.16+.30*t; z=1.42-.36*t; y=-.117-.015*math.sin(math.pi*t)
    for dx in [-.021,.021]:
        verts.append((x+dx,y-.009,z))
        weights.append({"Spine1":1.0})
for i in range(5):
    a=start+2*i
    faces.append((a,a+1,a+3,a+2)); colors.append(3)
mesh=bpy.data.meshes.new("CourierMesh")
mesh.from_pydata(verts,[],faces)
mesh.update()
obj=bpy.data.objects.new("Courier",mesh)
scene.collection.objects.link(obj)
obj.parent=rig
obj.data.materials.append(mat)
uv=mesh.uv_layers.new(name="AtlasUV")
for poly,c in zip(mesh.polygons,colors):
    # Each face gets a small nonzero UV patch within its palette tile.
    cx=(c%4+.5)/4; cy=(c//4+.5)/4
    count=len(poly.loop_indices)
    for j,li in enumerate(poly.loop_indices):
        a=2*math.pi*j/count
        uv.data[li].uv=(cx+.085*math.cos(a),cy+.085*math.sin(a))
for name,*_ in bones: obj.vertex_groups.new(name=name)
for i,w in enumerate(weights):
    for name,value in w.items():
        if value>0: obj.vertex_groups[name].add([i],value,"REPLACE")
mod=obj.modifiers.new("Skin","ARMATURE")
mod.object=rig
bpy.ops.object.select_all(action="DESELECT")
obj.select_set(True); rig.select_set(True)
bpy.context.view_layer.objects.active=rig
# Triangulate for consistent export.
tri=obj.modifiers.new("Triangles","TRIANGULATE")
bpy.context.view_layer.objects.active=obj
bpy.ops.object.modifier_move_up(modifier=tri.name)
bpy.ops.object.modifier_apply(modifier=tri.name)
# Export before adding preview-only objects.
r=bpy.ops.export_dff.scene(filepath=str(out/"courier.dff"),export_version="0x36003",
                           export_coll=False,only_selected=False)
if "FINISHED" not in r: raise RuntimeError("DFF export failed")
sys.path.insert(0,args.project)
from txd_inspector.writer import write_txd
# Blender stores rows bottom-up; RenderWare expects top-down.
values=list(img.pixels)
rgba=bytearray()
for y in range(size-1,-1,-1):
    rgba.extend(max(0,min(255,round(v*255))) for v in values[y*size*4:(y+1)*size*4])
(out/"courier.txd").write_bytes(write_txd("courier_atlas",size,size,rgba,"BC1"))
from dff_inspector import inspect_dff
from txd_inspector import inspect_txd,compare_dff_textures
from pedestrian_validator import validate_reports
d=inspect_dff(out/"courier.dff"); t=inspect_txd(out/"courier.txd")
v=validate_reports(d,t)
report={"structurally_valid":v.structurally_valid,"complete":v.complete,
        "vertices":sum(g.vertex_count for g in d.geometries),
        "triangles":sum(g.triangle_count for g in d.geometries),
        "textures":len(t.textures),"findings":[{"category":f.category,"code":f.code,"message":f.message} for f in v.findings]}
(out/"validation.json").write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf8")
# Check representative deformation in evaluated mesh, then restore rest.
pose=rig.pose.bones["L Forearm"]
pose.rotation_mode="XYZ"
pose.rotation_euler[0]=.65
bpy.context.view_layer.update()
ev=obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
deformed=ev.to_mesh()
delta=max((a.co-b.co).length for a,b in zip(mesh.vertices,deformed.vertices))
ev.to_mesh_clear()
pose.rotation_euler[0]=0
bpy.context.view_layer.update()
poses=[{"pose":"L Forearm x 0.65 rad","max_displacement":delta}]
for bone_name,angle in [("L UpperArm",.65),("R Thigh",.55),("R Calf",.8)]:
    pb=rig.pose.bones[bone_name]
    pb.rotation_mode="XYZ"
    pb.rotation_euler[0]=angle
    bpy.context.view_layer.update()
    evaluated=obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    posed=evaluated.to_mesh()
    displacement=max((a.co-b.co).length for a,b in zip(mesh.vertices,posed.vertices))
    evaluated.to_mesh_clear()
    poses.append({"bone":bone_name,"angle_radians":angle,"max_displacement":displacement})
    pb.rotation_euler[0]=0
    bpy.context.view_layer.update()
(out/"deformation.json").write_text(json.dumps(poses,indent=2),encoding="utf8")
# Preview scene objects are excluded from exported assets.
rig.hide_set(True)
def point(o,target):
    o.rotation_euler=(Vector(target)-o.location).to_track_quat("-Z","Y").to_euler()
bpy.ops.mesh.primitive_plane_add(size=200,location=(0,0,0))
floor=bpy.context.object
floor.name="Preview floor"
fm=bpy.data.materials.new("Preview floor"); fm.diffuse_color=(.12,.15,.19,1)
floor.data.materials.append(fm)
fm.use_nodes=True
fm.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value=(.12,.15,.19,1)
bpy.ops.object.camera_add()
cam=bpy.context.object; scene.camera=cam
cam.data.type="ORTHO"; cam.data.ortho_scale=2.25
for pos,power,color,size in [((2,-3,4),450,(1,.84,.67),3),((-2,-2,2.7),300,(.65,.8,1),2),((0,2,3),400,(1,.9,.75),2)]:
    bpy.ops.object.light_add(type="AREA",location=pos)
    light=bpy.context.object; light.data.energy=power; light.data.color=color; light.data.shape="DISK"; light.data.size=size
    point(light,(0,0,1))
scene.render.engine="CYCLES"
scene.cycles.samples=16
scene.cycles.use_denoising=True
scene.render.resolution_x=640; scene.render.resolution_y=720; scene.render.resolution_percentage=100
scene.world.color=(.22,.22,.22)
for label,pos in [("front",(0,-4,1.45)),("three_quarter",(2.6,-3,1.65)),("back",(0,4,1.5))]:
    cam.location=pos; point(cam,(0,0,.91))
    scene.render.image_settings.file_format="PNG"
    scene.render.filepath=str(out/("preview_"+label+".png"))
    bpy.ops.render.render(write_still=True)
bpy.context.preferences.filepaths.save_version=0
rig.hide_set(False)
bpy.ops.wm.save_as_mainfile(filepath=str(out/"courier.blend"))
print("PRODUCTION",json.dumps(report))
