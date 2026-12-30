"""Rig a front -Y, Z-up A-pose humanoid using a reference HAnim profile."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import struct
import sys
import zlib

import bpy
from mathutils import Matrix, Quaternion, Vector, geometry
from mathutils.bvhtree import BVHTree
import numpy as np

sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from postprocess_object import activate, bounds
from repair_human import intersections
from retopo_human import anatomical_landmarks, render_setup, render
from dff_inspector import affine, frame_world_matrices, inspect_dff, multiply
from txd_inspector import compare_dff_textures, inspect_txd
from txd_inspector.writer import write_txd
from pedestrian_validator import make_baseline, validate_reports

TO_GAME=Matrix(((0,0,1),(0,-1,0),(1,0,0)))
POSES=("repouso","caminhada","corrida","joelhos","cotovelos","tronco","bracos")


def profile(reference):
    doc=inspect_dff(reference)
    listing,=doc.frame_lists
    world=frame_world_matrices(listing)
    frames={f.hanim.bone_id:f for f in listing.frames if f.hanim}
    table,=(f.hanim.nodes for f in frames.values() if f.hanim.nodes)
    if len(table)!=32:
        raise ValueError("Expected 32 reference bones")
    result={}
    for node in sorted(table,key=lambda n:n.index):
        frame=frames[node.bone_id]
        parent=listing.frames[frame.parent] if frame.parent>=0 else None
        parent_id=parent.hanim.bone_id if parent is not None and parent.hanim else None
        result[node.bone_id]=dict(name=f"{node.bone_id:03d} {frame.name.strip()}",
            parent=parent_id,flags=node.flags,matrix=Matrix(world[frame.index]).transposed())
    return doc,result


def active_surface(mesh):
    mesh.calc_loop_triangles()
    points=[v.co.copy() for v in mesh.vertices]
    triangles=[tuple(t.vertices) for t in mesh.loop_triangles]
    return points,triangles,BVHTree.FromPolygons(points,triangles,all_triangles=True)


def fitted_points(obj):
    verts,_,tree=active_surface(obj.data)
    lo,hi=bounds(obj)
    height,_,measure=anatomical_landmarks(obj,tree)
    if abs(height-1.8)>.12 or abs(lo[2])>.08:
        raise ValueError("Expected normalized, grounded A pose")
    h=float(hi[2])
    def center(x,level):
        z=h*level
        front=tree.ray_cast(Vector((x,lo[1]-.5,z)),Vector((0,1,0)))[0]
        back=tree.ray_cast(Vector((x,hi[1]+.5,z)),Vector((0,-1,0)))[0]
        return Vector((x,(front.y+back.y)/2 if front is not None and back is not None else 0,z))
    p={1:center(0,.49),2:center(0,.55),3:center(0,.665),4:center(0,.795),5:center(0,.84)}
    p[0]=p[1].copy()
    p[8]=p[5]+Vector((0,-h*.026,h*.014))
    p[6]=p[5]+Vector((h*.022,-h*.033,h*.070))
    p[7]=p[5]+Vector((-h*.022,-h*.033,h*.070))
    p[201]=p[2]+Vector((0,-h*.021,0))
    p[302]=p[3]+Vector((h*.040,-h*.028,h*.022))
    p[301]=p[3]+Vector((-h*.040,-h*.028,h*.022))
    for sign,arm,leg in [(1,31,41),(-1,21,51)]:
        def limb(z,default,minimum):
            measured=measure(z,sign,minimum)
            return center(measured[0] if measured else sign*h*default,z)
        p[arm]=center(sign*h*.038,.755)
        p[arm+1]=center(sign*h*.129,.720)
        p[arm+2]=limb(.612,.250,3)
        p[arm+3]=limb(.510,.335,3)
        p[arm+4]=limb(.487,.350,3)
        # Keep the last hand chain on the observed fused silhouette.
        along=(p[arm+4]-p[arm+3]).normalized()
        p[arm+5]=p[arm+4]+along*h*.014
        p[leg]=center(sign*h*.064,.464)
        p[leg+1]=limb(.271,.102,2)
        p[leg+2]=limb(.067,.125,2)
        shoe=[v for v in verts if sign*v.x>0 and v.z<h*.065]
        toe_y=float(np.percentile([v.y for v in shoe],8)) if shoe else p[leg+2].y-h*.07
        p[leg+3]=Vector((p[leg+2].x,toe_y,h*.028))
    return p,h


def make_armature(spec, points, height):
    arm=bpy.data.armatures.new("HAnim 32")
    rig=bpy.data.objects.new("Human01-HAnim32",arm)
    bpy.context.collection.objects.link(rig)
    activate(rig)
    bpy.ops.object.mode_set(mode="EDIT")
    next_id={1:2,2:3,3:4,4:5,21:22,22:23,23:24,24:25,25:26,
             31:32,32:33,33:34,34:35,35:36,41:42,42:43,43:44,51:52,52:53,53:54}
    edit={}
    for bone_id,native in spec.items():
        b=arm.edit_bones.new(native["name"])
        original=TO_GAME.transposed() @ native["matrix"].to_3x3()
        orientation=original
        child=next_id.get(bone_id)
        length=height*.035
        if child is not None:
            a=TO_GAME.transposed() @ (spec[child]["matrix"].translation-native["matrix"].translation)
            direction=points[child]-points[bone_id]
            if a.length>1e-6 and direction.length>1e-6:
                orientation=a.normalized().rotation_difference(direction.normalized()).to_matrix()@original
                length=direction.length
        b.head=points[bone_id]
        b.tail=b.head+orientation.col[1].normalized()*max(length,.025)
        b.align_roll(orientation.col[2])
        if native["parent"] is not None:
            b.parent=edit[native["parent"]]
            b.use_connect=False
        edit[bone_id]=b
    bpy.ops.object.mode_set(mode="OBJECT")
    for bone_id,native in spec.items():
        b=arm.bones[native["name"]]
        b["bone_id"]=bone_id
        b["type"]=native["flags"]
    return rig


def smoothstep(x):
    x=max(0.,min(1.,x))
    return x*x*(3-2*x)


def segment_distance(v,a,b):
    q=b-a
    t=max(0.,min(1.,(v-a).dot(q)/max(1e-10,q.length_squared)))
    return (v-a-q*t).length


def regions(v,points,h):
    sign=1 if v.x>=0 else -1
    arm=31 if sign==1 else 21
    leg=41 if sign==1 else 51
    arm_dist=min(segment_distance(v,points[a],points[b]) for a,b in
                 ((arm+1,arm+2),(arm+2,arm+3),(arm+3,arm+5)))
    if h*.41<v.z<h*.79 and abs(v.x)>h*.079 and arm_dist<h*.093:
        return "arm",arm
    if v.z<h*.49:
        return "leg",leg
    return "body",arm


def field(v,points,h):
    region,base=regions(v,points,h)
    if region=="leg":
        upper=smoothstep((v.z-(points[base+1].z-h*.05))/(h*.10))
        calf=smoothstep((v.z-(points[base+2].z-h*.029))/(h*.058))
        hips=smoothstep((v.z-h*.397)/(h*.094))
        toe=smoothstep((points[base+2].y-v.y-h*.020)/(h*.052))*(1-calf)
        return {1:hips,base:(1-hips)*upper,base+1:(1-hips)*(1-upper)*calf,
                base+2:(1-hips)*(1-upper)*(1-calf)*(1-toe),
                base+3:(1-hips)*(1-upper)*(1-calf)*toe}
    if region=="arm":
        a,b,c=points[base+1],points[base+2],points[base+3]
        upper=smoothstep(.50+(b-v).dot((b-a).normalized())/(h*.086))
        fore=smoothstep(.50+(c-v).dot((c-b).normalized())/(h*.050))
        torso=1-smoothstep((abs(v.x)-h*.077)/(h*.116))
        return {3:torso*.65,base:torso*.35,base+1:(1-torso)*upper,
                base+2:(1-torso)*(1-upper)*fore,base+3:(1-torso)*(1-upper)*(1-fore)}
    centers=[(.475,1),(.552,2),(.670,3),(.806,4),(.873,5)]
    z=v.z/h
    if z<=centers[0][0]:
        return {1:1.}
    for (low,a),(high,b) in zip(centers,centers[1:]):
        if z<=high:
            s=smoothstep((z-low)/(high-low))
            return {a:1-s,b:s}
    return {5:1.}


def normalize_weights(weights, allowed):
    pairs=sorted(((i,max(0.,w)) for i,w in weights.items() if i in allowed and w>1e-5),
                 key=lambda item:(-item[1],item[0]))[:4]
    total=sum(w for _,w in pairs)
    if total<=0:
        raise ValueError("Empty regional weight assignment")
    return [(i,w/total) for i,w in pairs]


def transfer_to(obj,donor,points,h,spec):
    verts,tris,tree=donor
    donor_weights=[field(v,points,h) for v in verts]
    groups={i:obj.vertex_groups.new(name=spec[i]["name"]) for i in spec}
    counts=Counter()
    assigned=[]
    allowed=[]
    for v in obj.data.vertices:
        region_id=regions(v.co,points,h)
        region,side=region_id
        if region=="body":
            legal={1,2,3,4,5}
            if h*.55<v.co.z<h*.80 and abs(v.co.x)>h*.066:
                legal.update((side,side+1))
        elif region=="arm":
            legal={3,side,side+1,side+2,side+3}
        else:
            legal={1,side,side+1,side+2,side+3}
        hit,_,face,distance=tree.find_nearest(v.co)
        seed=field(v.co,points,h)
        weight=seed.copy()
        if hit is not None and distance<h*.028:
            corners=tris[face]
            if any(regions(verts[i],points,h)==region_id for i in corners):
                bary=geometry.barycentric_transform(hit,*(verts[i] for i in corners),
                    Vector((1,0,0)),Vector((0,1,0)),Vector((0,0,1)))
                weight={i:w*.4 for i,w in seed.items()}
                for j,k in enumerate(corners):
                    for bone,w in donor_weights[k].items():
                        if bone in legal:
                            weight[bone]=weight.get(bone,0)+.60*max(0.,bary[j])*w
                counts["transferred"]+=1
            else:
                counts["fallback_region"]+=1
        else:
            counts["fallback_distance"]+=1
        assigned.append(dict(normalize_weights(weight,legal)))
        allowed.append(legal)

    neighbors=[set() for _ in assigned]
    for edge in obj.data.edges:
        i,j=edge.vertices
        neighbors[i].add(j)
        neighbors[j].add(i)
    # Region masks are reapplied every pass, so smoothing cannot jump limbs.
    for _ in range(6):
        updated=[]
        for i,current in enumerate(assigned):
            merged={bone:w*.63 for bone,w in current.items()}
            for j in neighbors[i]:
                for bone,w in assigned[j].items():
                    if bone in allowed[i]:
                        merged[bone]=merged.get(bone,0)+.37*w/len(neighbors[i])
            updated.append(dict(normalize_weights(merged,allowed[i])))
        assigned=updated
    for vertex,weights in enumerate(assigned):
        for bone,w in weights.items():
            groups[bone].add([vertex],w,"REPLACE")
        counts["vertices"]+=1
        counts[f"influences_{len(weights)}"]+=1
    counts["smoothing_passes"]=6
    return dict(counts)


def pose(rig,spec,points,name):
    def apply(i,axis,degrees):
        pb=rig.pose.bones[spec[i]["name"]]
        ax=pb.bone.matrix_local.to_3x3().inverted()@Vector(axis)
        pb.rotation_mode="QUATERNION"
        pb.rotation_quaternion=Quaternion(ax.normalized(),math.radians(degrees))
    for b in rig.pose.bones:
        b.rotation_mode="QUATERNION"
        b.rotation_quaternion=Quaternion()
    if name in ("caminhada","corrida"):
        sprint=name=="corrida"
        for i,d in [(41,-37 if sprint else -23),(51,24 if sprint else 17),
                    (42,47 if sprint else 18),(52,67 if sprint else 28),
                    (43,-12 if sprint else -8),(53,-39 if sprint else -8),
                    (32,21 if sprint else 13),(22,-25 if sprint else -14)]:
            apply(i,(1,0,0),d)
        for arm in (22,32):
            a=points[arm+2]-points[arm+1]
            apply(arm+1,a.cross(Vector((0,-1,0))),65 if sprint else 21)
        apply(1,(0,0,1),-8 if sprint else -5)
    elif name=="joelhos":
        for leg in (41,51):
            for i,d in [(leg,-43),(leg+1,86),(leg+2,-35)]:
                apply(i,(1,0,0),d)
        apply(2,(1,0,0),-11)
    elif name=="cotovelos":
        for arm in (22,32):
            direction=points[arm+2]-points[arm+1]
            apply(arm+1,direction.cross(Vector((0,-1,0))),90)
    elif name=="tronco":
        apply(2,(0,0,1),18)
        apply(3,(0,0,1),19)
    elif name=="bracos":
        apply(32,(0,1,0),-78)
        apply(22,(0,1,0),78)
    bpy.context.view_layer.update()


def evaluated(obj):
    ev=obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh=ev.to_mesh()
    v=[p.co.copy() for p in mesh.vertices]
    ev.to_mesh_clear()
    return v


def volume(points,tris):
    xyz=np.asarray(points,dtype=float)
    indices=np.asarray(tris)
    a,b,c=[xyz[indices[:,i]] for i in range(3)]
    return float(np.einsum("ij,ij->i",a,np.cross(b,c)).sum()/6)


def assess(obj,rig,spec,points,folder):
    base,tris,_=active_surface(obj.data)
    edges=np.asarray([tuple(e.vertices) for e in obj.data.edges])
    rest=np.asarray(base,dtype=float)
    lengths=np.linalg.norm(rest[edges[:,0]]-rest[edges[:,1]],axis=1)
    good=lengths>1e-6
    base_volume=volume(base,tris)
    report={}
    scene,cam,center=render_setup()
    cam.data.ortho_scale=2.12
    for name in POSES:
        pose(rig,spec,points,name)
        current=evaluated(obj)
        xyz=np.asarray(current,dtype=float)
        ratio=np.linalg.norm(xyz[edges[:,0]]-xyz[edges[:,1]],axis=1)[good]/lengths[good]
        marks={}
        for i in (1,22,23,32,33,41,42,43,44,51,52,53,54):
            pb=rig.pose.bones[spec[i]["name"]]
            marks[str(i)]=list(pb.head)
        foot_yaw={}
        for ankle,toe in ((43,44),(53,54)):
            a=Vector(marks[str(toe)])-Vector(marks[str(ankle)])
            foot_yaw[str(ankle)]=math.degrees(math.atan2(a.x,-a.y))
        report[name]=dict(edge_p05=float(np.percentile(ratio,5)),
            edge_p95=float(np.percentile(ratio,95)),edge_max=float(ratio.max()),
            edges_over_1p5=int((ratio>1.5).sum()),
            volume_ratio=volume(current,tris)/base_volume,
            intersection_pairs=len(intersections(current,tris)),
            joint_positions=marks,foot_yaw=foot_yaw)
        render(scene,cam,center,(2,-5,1.1),folder/f"{name}.png")
        render(scene,cam,center,(5,0,.3),folder/f"{name}-perfil.png")
    pose(rig,spec,points,"repouso")
    return report


def baked_png(path):
    blob=path.read_bytes()
    if blob[:8]!=b"\x89PNG\r\n\x1a\n":
        raise ValueError("Expected pipeline atlas PNG")
    pos=8
    data=[]
    while pos+12<=len(blob):
        size,kind=struct.unpack_from(">I4s",blob,pos)
        chunk=blob[pos+8:pos+8+size]
        if kind==b"IHDR":
            if struct.unpack(">IIBBBBB",chunk)!=(256,256,8,6,0,0,0):
                raise ValueError("Expected 256x256 RGBA atlas")
        if kind==b"IDAT":
            data.append(chunk)
        pos+=size+12
    raw=zlib.decompress(b"".join(data))
    stride=1025
    if len(raw)!=256*stride or any(raw[i] for i in range(0,len(raw),stride)):
        raise ValueError("Expected unfiltered pipeline atlas")
    return b"".join(raw[i+1:i+stride] for i in range(0,len(raw),stride))


def export_candidate(obj,rig,atlas,folder,reference,spec,pelvis):
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(folder/"rig.blend"),copy=True)
    change=TO_GAME.to_4x4() @ Matrix.Translation(-pelvis)
    obj.data.transform(change)
    rig.data.transform(change)
    bpy.context.view_layer.update()
    activate(obj)
    rig.select_set(True)
    dff_path=folder/"fam1.dff"
    result=bpy.ops.export_dff.scene(filepath=str(dff_path),export_version="0x36003",
                                   export_coll=False,only_selected=True)
    if "FINISHED" not in result:
        raise RuntimeError(f"DFF export failed: {result}")
    txd_path=folder/"fam1.txd"
    txd_path.write_bytes(write_txd("human01",256,256,baked_png(atlas),"BC1"))
    dff=inspect_dff(dff_path)
    txd=inspect_txd(txd_path)
    control=validate_reports(dff,txd,make_baseline([reference]))
    actual=dict(control.metrics["bone_parents"])
    expected={i:b["parent"] for i,b in spec.items()}
    assert actual==expected,(actual,expected)
    listing,=dff.frame_lists
    table,=(f.hanim.nodes for f in listing.frames if f.hanim and f.hanim.nodes)
    assert [(n.bone_id,n.flags) for n in table]==[(i,b["flags"]) for i,b in spec.items()]
    assert control.complete and control.structurally_valid
    matches=compare_dff_textures(dff,txd)
    assert matches and all(m.status=="matched" for m in matches)
    skin=dff.geometry_rigs[0].skin
    matrix=frame_world_matrices(listing)
    products=[multiply(affine(skin.inverse_matrices[b.skin_index]),matrix[b.frame_index])
              for b in dff.geometry_rigs[0].bone_bindings]
    identity_error=max(abs(p[i][j]-(1 if i==j else 0)) for p in products for i in range(4) for j in range(4))
    assert identity_error<1e-4,identity_error
    return dict(metrics=control.metrics,findings=[vars(f) for f in control.findings],
        complete=control.complete,structurally_valid=control.structurally_valid,
        bind_identity_max_error=identity_error,weights_sum_max_error=max(abs(sum(w)-1) for w in skin.weights),
        outputs={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (dff_path,txd_path)})


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mesh",type=Path)
    p.add_argument("atlas",type=Path)
    p.add_argument("reference",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--donor",type=Path,required=True)
    args=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    args.output.mkdir(parents=True,exist_ok=False)
    bpy.ops.wm.open_mainfile(filepath=str(args.donor))
    data=bpy.context.view_layer.objects.active
    points,height=fitted_points(data)
    donor=active_surface(data.data)
    bpy.ops.wm.open_mainfile(filepath=str(args.mesh))
    obj=bpy.context.view_layer.objects.active
    for o in list(bpy.context.scene.objects):
        if o!=obj:
            bpy.data.objects.remove(o,do_unlink=True)
    base,tris,_=active_surface(obj.data)
    if intersections(base,tris):
        raise ValueError("Unresolved rest-pose intersections")
    bpy.ops.preferences.addon_enable(module="bl_ext.user_default.dragonff")
    reference,spec=profile(args.reference)
    rig=make_armature(spec,points,height)
    weights=transfer_to(obj,donor,points,height,spec)
    material=bpy.data.materials.new("Human01 atlas")
    material.use_nodes=True
    image=bpy.data.images.load(str(args.atlas),check_existing=False)
    image.name="human01"
    image.pack()
    node=material.node_tree.nodes.new("ShaderNodeTexImage")
    node.image=image
    node.label="human01"
    material.node_tree.links.new(node.outputs["Color"],material.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
    obj.data.materials.clear()
    obj.data.materials.append(material)
    for face in obj.data.polygons:
        face.material_index=0
    obj.parent=rig
    mod=obj.modifiers.new("GTA linear skin","ARMATURE")
    mod.object=rig
    mod.use_deform_preserve_volume=False
    results=assess(obj,rig,spec,points,args.output)
    report=dict(landmarks={i:list(p) for i,p in points.items()},weights=weights,
                reference_sha256=hashlib.sha256(args.reference.read_bytes()).hexdigest(),
                poses=results,mesh_source=str(args.mesh),height=height)
    (args.output/"poses.json").write_text(json.dumps(report,indent=2))
    validation=export_candidate(obj,rig,args.atlas,args.output,reference,spec,points[1])
    (args.output/"validation.json").write_text(json.dumps(validation,indent=2))


if __name__=="__main__":
    main()
