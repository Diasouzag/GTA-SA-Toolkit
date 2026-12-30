"""Compare deformation under identical local bone rotations in Blender."""
import argparse,sys,json,math
from pathlib import Path
import bpy
p=argparse.ArgumentParser()
p.add_argument("--baseline",required=True);p.add_argument("--refined",required=True);p.add_argument("--output",required=True)
a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
if not bpy.app.background or bpy.app.online_access: raise RuntimeError("offline background required")
bpy.ops.preferences.addon_enable(module="bl_ext.user_default.dragonff")
def measure(path):
 bpy.ops.object.select_all(action="SELECT"); bpy.ops.object.delete(use_global=False)
 result=bpy.ops.import_scene.dff(filepath=path,load_images=False)
 if "FINISHED" not in result: raise RuntimeError(str(result))
 rigs=[o for o in bpy.context.scene.objects if o.type=="ARMATURE"]
 meshes=[o for o in bpy.context.scene.objects if o.type=="MESH" and any(m.type=="ARMATURE" for m in o.modifiers)]
 if len(rigs)!=1 or not meshes: raise RuntimeError("rig missing")
 rig=rigs[0]
 def coords(obj):
  bpy.context.view_layer.update()
  ev=obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
  mesh=ev.to_mesh()
  points=[v.co.copy() for v in mesh.vertices]
  edges=[tuple(e.vertices) for e in mesh.edges]
  ev.to_mesh_clear()
  return points,edges
 rest=[coords(o) for o in meshes]
 results={}
 for bone_id,angle in [(22,.7),(23,.7),(42,.7),(43,.4),(52,.7),(53,.4)]:
  bones=[b for b in rig.data.bones if b.get("bone_id")==bone_id]
  if len(bones)!=1: continue
  pb=rig.pose.bones[bones[0].name]
  pb.rotation_mode="XYZ"; pb.rotation_euler[0]=angle
  ratios=[]
  for obj,(points,edges) in zip(meshes,rest):
   posed,_=coords(obj)
   for i,j in edges:
    d=(points[i]-points[j]).length
    if d>1e-6: ratios.append((posed[i]-posed[j]).length/d)
  pb.rotation_euler[0]=0
  ratios.sort()
  results[str(bone_id)]={"angle":angle,"p95_edge_ratio":ratios[int(.95*(len(ratios)-1))] if ratios else None,
                         "max_edge_ratio":max(ratios,default=None)}
 return results
report={"baseline":measure(a.baseline),"refined":measure(a.refined)}
Path(a.output).write_text(json.dumps(report,indent=2),encoding="utf8")
print(json.dumps(report))
