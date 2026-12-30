"""Reimport DFF candidates and localize the most affected posed regions."""
from collections import Counter
import json
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Vector

sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from repair_human import intersections
from rig_human import active_surface, evaluated, pose, regions


def inspect_case(case):
    bpy.ops.wm.open_mainfile(filepath=str(case/"rig.blend"))
    obj,=(o for o in bpy.context.scene.objects if o.type=="MESH")
    rig,=(o for o in bpy.context.scene.objects if o.type=="ARMATURE")
    spec={int(b["bone_id"]):{"name":b.name} for b in rig.data.bones}
    result=json.loads((case/"poses.json").read_text())
    points={int(i):Vector(v) for i,v in result["landmarks"].items()}
    h=result["height"]
    rest,tris,_=active_surface(obj.data)
    diagnostics={}
    for name in result["poses"]:
        pose(rig,spec,points,name)
        vertices=evaluated(obj)
        hits=intersections(vertices,tris)
        labels=[]
        for a,b in hits:
            names=[]
            for f in (a,b):
                v=sum((rest[i] for i in tris[f]),Vector())/3
                region,side=regions(v,points,h)
                label=region if region=="body" else f"{region}:{side}"
                names.append(label)
            labels.append("/".join(sorted(names)))
        diagnostics[name]=dict(intersections_by_rest_region=dict(Counter(labels)))

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.preferences.addon_enable(module="bl_ext.user_default.dragonff")
    outcome=bpy.ops.import_scene.dff(filepath=str(case/"fam1.dff"),load_images=False)
    assert "FINISHED" in outcome,outcome
    arm,=(o for o in bpy.context.scene.objects if o.type=="ARMATURE")
    mesh,=(o for o in bpy.context.scene.objects if o.type=="MESH"
                            and any(m.type=="ARMATURE" for m in o.modifiers))
    assert {b["bone_id"] for b in arm.data.bones}==set(spec)
    for modifier in mesh.modifiers:
        if modifier.type!="ARMATURE":
            modifier.show_viewport=False
    bpy.context.view_layer.update()
    base=np.array([tuple(v.co) for v in mesh.data.vertices])
    posed=np.array(evaluated(mesh))
    max_drift=float(np.linalg.norm(base-posed,axis=1).max())
    if max_drift>1e-4:
        raise ValueError(f"DFF rest drift {max_drift}")
    return dict(import_bones=len(arm.data.bones),import_vertices=len(mesh.data.vertices),
                import_rest_max_drift=max_drift,pose_regions=diagnostics)


if __name__=="__main__":
    root=Path(sys.argv[sys.argv.index("--")+1])
    results={n:inspect_case(root/n) for n in ("A2000","B2000")}
    (root/"roundtrip.json").write_text(json.dumps(results,indent=2))
