"""Retopology experiments for a Z-up, front -Y human in a separated A-pose."""
import argparse
import json
import math
import os
from pathlib import Path
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector
import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from postprocess_object import activate, bake, bounds, clean, png, source_mesh, surface


def uv_unwrap(obj):
    activate(obj)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(65), island_margin=.025)
    bpy.ops.object.mode_set(mode="OBJECT")


def anatomical_landmarks(source, tree):
    """Read frontal silhouette intervals to locate each limb at known height bands."""
    lo, hi = bounds(source)
    height = hi[2]-lo[2]
    xs = np.linspace(lo[0]-.01,hi[0]+.01,241)

    def intervals(level):
        hits = [tree.ray_cast(Vector((x,lo[1]-1,height*level)),Vector((0,1,0)))[0]
                is not None for x in xs]
        starts = [i for i,b in enumerate(hits) if b and (i==0 or not hits[i-1])]
        ends = [i for i,b in enumerate(hits) if b and (i==len(hits)-1 or not hits[i+1])]
        return [(float(xs[a]),float(xs[b])) for a,b in zip(starts,ends) if b-a>=2]

    heights = (.10,.23,.32,.39,.45,.48,.51,.55,.60,.64,.68,.72,.76,.80,.84,.87,.90,.94,.975,.995)
    sections = {h:intervals(h) for h in heights}

    def measured(level, sign, subregion):
        if level not in sections:
            sections[level] = intervals(level)
        spans = sections[level]
        sided = [(a,b) for a,b in spans if sign*(a+b)>0]
        usable = len(spans)>=subregion and sided
        if not usable:
            return None
        a,b = max(sided,key=lambda x: abs(sum(x)))
        return (a+b)/2,(b-a)/2

    return height,sections,measured


def direct(source, target, height, measured):
    obj = source.copy()
    obj.data = source.data.copy()
    bpy.context.collection.objects.link(obj)
    obj.hide_render=False
    group=obj.vertex_groups.new(name="Preserve joint neighborhoods")
    anchors=[(0,.72),(0,.47)]
    for sign in (-1,1):
        for level, minimum in ((.60,3),(.51,3),(.32,2),(.10,2)):
            sample=measured(level,sign,minimum)
            if sample:
                anchors.append((sample[0],level))
    for vertex in obj.data.vertices:
        distance=min(math.hypot((vertex.co.x-x)/height,vertex.co.z/height-z) for x,z in anchors)
        group.add([vertex.index],min(1.,.17+distance/.065),"REPLACE")
    activate(obj)
    decimate=obj.modifiers.new("Anatomical collapse","DECIMATE")
    decimate.ratio=target/len(obj.data.polygons)
    decimate.use_collapse_triangulate=True
    decimate.vertex_group=group.name
    decimate.vertex_group_factor=1
    bpy.ops.object.modifier_apply(modifier=decimate.name)
    clean(obj)
    obj.vertex_groups.clear()
    return obj


def sample_profile(profile, count):
    """Subdivide intervals while retaining every input landmark ring."""
    levels = set(range(len(profile)))
    # Add samples to the longest remaining parameter interval.
    while len(levels)<count:
        ordered=sorted(levels)
        a,b=max(zip(ordered,ordered[1:]),key=lambda p:p[1]-p[0])
        levels.add((a+b)/2)
    for t in sorted(levels):
        index=min(int(t),len(profile)-2)
        weight=t-index
        yield tuple(a*(1-weight)+b*weight for a,b in zip(profile[index],profile[index+1]))


def structured(tree, height, sections, measured, target, *, use_projection=True):
    """Fit a connected quad template with explicit shoulder and crotch junctions."""
    verts, faces = [], []
    projection={"rays":0,"fallback":0}
    torso_n=16
    torso_levels=(.455,.48,.51,.55,.60,.64,.68,.70,.725,.75,.77,.80,.84,.87,.90,.94,.975,.995)

    def add(pt):
        verts.append(Vector(pt))
        return len(verts)-1

    def projected(center, radial):
        if not use_projection:
            return add(center+radial)
        radius=radial.length
        if radius < 1e-7:
            return add(center)
        direction=radial/radius
        hit,normal,_,dist=tree.ray_cast(center,direction,radius*2+.025)
        if hit is not None and dist>radius*.32 and normal.dot(direction)>.05:
            projection["rays"]+=1
            # Mild inward offset leaves room for transfer, without forcing symmetry.
            return add(hit-direction*.001)
        seed=center+radial
        point,_,_,distance=tree.find_nearest(seed,radius*.55+.008)
        projection["fallback"]+=1
        return add(seed.lerp(point,.55) if point is not None else seed)

    def bridge(a,b,skip=()):
        for j in range(len(a)):
            if j not in skip:
                k=(j+1)%len(a)
                faces.append((a[j],a[k],b[k],b[j]))

    def torso_profile(level):
        nearest=min(sections,key=lambda x:abs(x-level))
        spans=sections[nearest]
        central=[(a,b) for a,b in spans if a<=0<=b]
        if central:
            a,b=central[0]
            rx=(b-a)/2
        else:
            rx=height*(.10 if level<.50 else .05)
        rx=max(.009,min(rx,height*.15))
        z=level*height
        loc_front=tree.ray_cast(Vector((0,-height,z)),Vector((0,1,0)))[0]
        loc_back=tree.ray_cast(Vector((0,height,z)),Vector((0,-1,0)))[0]
        cy=(loc_front.y+loc_back.y)/2 if loc_front is not None and loc_back is not None else 0
        ry=(loc_back.y-loc_front.y)/2 if loc_front is not None and loc_back is not None else rx*.65
        return Vector((0,cy,z)),rx,max(ry,.008)

    rings=[]
    if target==1000:
        torso_levels=tuple(z for z in torso_levels if z not in (.55,.60))
    shoulder_bottom,shoulder_top=torso_levels.index(.70),torso_levels.index(.77)
    shoulder_sets={1:[14,15,0,1],-1:[6,7,8,9]}
    for level in torso_levels:
        center,rx,ry=torso_profile(level)
        rings.append([projected(center,Vector((rx*math.cos(2*math.pi*j/torso_n),
                                      ry*math.sin(2*math.pi*j/torso_n),0))) for j in range(torso_n)])
    for i in range(len(rings)-1):
        omitted=shoulder_sets[1]+shoulder_sets[-1] if shoulder_bottom<=i<shoulder_top else []
        bridge(rings[i],rings[i+1],omitted)
    faces.append(tuple(rings[-1]))

    def attach(boundary, profile, count, sign):
        samples=list(sample_profile(profile,count))
        joint=Vector(samples[0][:3])
        axis=(Vector(samples[1][:3])-joint).normalized()
        binormal=Vector((0,1,0))
        tangent=binormal.cross(axis).normalized()
        # Preserve the cyclic order of the opening. The first ring determines phase.
        angles=[math.atan2((verts[n]-joint).dot(binormal),(verts[n]-joint).dot(tangent)) for n in boundary]
        steps=[(angles[(i+1)%len(angles)]-angles[i]+math.pi)%(2*math.pi)-math.pi
               for i in range(len(angles))]
        turn=1 if sum(steps)>=0 else -1
        theta=angles[0]
        last=boundary
        for i,(x,y,z,rx,ry) in enumerate(samples):
            center=Vector((x,y,z))
            ahead=Vector(samples[min(i+1,len(samples)-1)][:3])
            behind=Vector(samples[max(i-1,0)][:3])
            side=binormal.cross((ahead-behind).normalized()).normalized()
            rd=[theta+turn*2*math.pi*j/len(last) for j in range(len(last))]
            ring=[projected(center,side*(rx*math.cos(a))+binormal*(ry*math.sin(a))) for a in rd]
            bridge(last,ring)
            last=ring
        faces.append(tuple(last))

    n_arms={1000:6,2000:16,4000:36}[target]
    n_legs={1000:6,2000:14,4000:31}[target]
    for sign in (1,-1):
        start=14 if sign==1 else 6
        ix=[(start+j)%torso_n for j in range(5)]
        boundary=[rings[shoulder_bottom][j] for j in ix]
        boundary += [rings[i][ix[-1]] for i in range(shoulder_bottom+1,shoulder_top)]
        boundary += [rings[shoulder_top][j] for j in reversed(ix)]
        boundary += [rings[i][ix[0]] for i in reversed(range(shoulder_bottom+1,shoulder_top))]
        profile=[]
        def limb_point(z, minimum, default, radius, ry):
            sample=measured(z,sign,minimum)
            return (sample[0] if sample else sign*height*default,0,height*z,
                    max(.008,(sample[1]*.78 if sample else height*radius)),height*ry)
        profile.append((sign*height*.158,0,height*.695,height*.042,height*.049))
        profile.extend(limb_point(z,3,x,r,d) for z,x,r,d in [
            (.68,.18,.054,.048),(.64,.23,.047,.043),(.60,.264,.037,.033),
            (.55,.30,.027,.029),(.51,.34,.021,.023),(.48,.36,.017,.018)])
        if target==1000:
            del profile[2]
        attach(boundary,profile,n_arms,sign)

    bottom=rings[0]
    front,rear=bottom[12],bottom[4]
    center1=add(verts[front].lerp(verts[rear],.33)-Vector((0,0,height*.014)))
    center2=add(verts[front].lerp(verts[rear],.66)-Vector((0,0,height*.014)))
    right=[bottom[j%16] for j in range(12,21)]+[center2,center1]
    left=[bottom[j] for j in range(4,13)]+[center1,center2]
    for sign,boundary in [(1,right),(-1,left)]:
        profile=[(sign*height*.072,0,height*.425,height*.051,height*.056)]
        profile.extend(limb_point(z,2,x,r,d) for z,x,r,d in [
            (.39,.08,.047,.050),(.32,.09,.040,.044),(.23,.112,.040,.036),
            (.10,.125,.033,.030),(.042,.13,.040,.058)])
        # Fit each foot's longitudinal section separately instead of tapering
        # the ankle straight to the tip of the shoe.
        center_x = profile[-1][0]
        for level in (.042,.020,.008):
            z = height*level
            front = tree.ray_cast(Vector((center_x,-height,z)),Vector((0,1,0)))[0]
            back = tree.ray_cast(Vector((center_x,height,z)),Vector((0,-1,0)))[0]
            cy = (front.y+back.y)/2 if front is not None and back is not None else -height*.018
            ry = (back.y-front.y)/2 if front is not None and back is not None else height*.052
            section = measured(level,sign,2)
            radius = max(.012,section[1]) if section else height*.033
            candidate = (center_x,cy,z,radius,ry)
            if level == .042:
                profile[-1] = candidate
            else:
                profile.append(candidate)
        if target==1000:
            del profile[3]
            del profile[1]
        attach(boundary,profile,n_legs,sign)
    mesh=bpy.data.meshes.new(f"Structured {target}")
    mesh.from_pydata(verts,[],faces)
    mesh.update()
    obj=bpy.data.objects.new(f"Structured {target}",mesh)
    bpy.context.collection.objects.link(obj)
    bm=bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.delete(bm,geom=[v for v in bm.verts if not v.link_faces],context="VERTS")
    bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
    bm.to_mesh(mesh)
    bm.free()
    return obj,projection


def render_setup():
    scene=bpy.context.scene
    center=Vector((0,0,.9))
    scene.world=bpy.data.worlds.new("Retopology studio")
    scene.world.use_nodes=True
    scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value=.45
    for offset,energy in [((3,-4,5),450),((-4,-2,2),220),((1,4,4),280)]:
        bpy.ops.object.light_add(type="AREA",location=center+Vector(offset))
        l=bpy.context.object
        l.rotation_euler=(center-l.location).to_track_quat("-Z","Y").to_euler()
        l.data.energy=energy
        l.data.size=4
    bpy.ops.object.camera_add()
    cam=bpy.context.object
    cam.data.type="ORTHO"
    cam.data.ortho_scale=2.03
    scene.camera=cam
    scene.render.engine="CYCLES"
    scene.cycles.device="CPU"
    scene.cycles.samples=6
    scene.cycles.use_denoising=True
    scene.render.resolution_x=scene.render.resolution_y=384
    scene.render.resolution_percentage=100
    return scene,cam,center


def render(scene,cam,center,direction,path):
    cam.location=center+Vector(direction)
    cam.rotation_euler=(center-cam.location).to_track_quat("-Z","Y").to_euler()
    scene.render.filepath=str(path)
    bpy.ops.render.render(write_still=True)


def wire_preview(obj,scene,cam,center,folder):
    wire=obj.copy()
    wire.data=obj.data.copy()
    bpy.context.collection.objects.link(wire)
    material=bpy.data.materials.new("Wire amber")
    material.diffuse_color=(.85,.30,.045,1)
    material.use_nodes=True
    base=material.node_tree.nodes["Principled BSDF"]
    base.inputs["Base Color"].default_value=(.85,.3,.045,1)
    wire.data.materials.clear()
    wire.data.materials.append(material)
    wf=wire.modifiers.new("Display edges","WIREFRAME")
    wf.thickness=.0018
    wf.offset=1
    wf.use_even_offset=False
    render(scene,cam,center,(0,-5,0),folder/"wire-frente.png")
    render(scene,cam,center,(0,5,0),folder/"wire-costas.png")
    render(scene,cam,center,(5,0,0),folder/"wire-lateral.png")
    bpy.data.objects.remove(wire,do_unlink=True)


def save_texture(atlas,size,folder):
    k=512//size
    rgba=np.full((size,size,4),255,dtype=np.uint8)
    rgb=atlas.reshape(size,k,size,k,3).mean(axis=(1,3))[::-1]
    rgba[:,:,:3]=np.uint8(np.clip(np.rint(rgb*255),0,255))
    path=folder/f"atlas-{size}.png"
    png(path,rgba)
    picture=bpy.data.images.load(str(path),check_existing=False)
    picture.pack()
    return picture


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--resume",action="store_true")
    parser.add_argument("--front-yaw",type=float,default=-90)
    args=parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    if not args.output.resolve().is_relative_to((Path(os.environ.get("GTA_SA_TOOLKIT_LAB", Path.cwd())) / "Output/ExperimentosAtivos").resolve()):
        parser.error("Use Output/ExperimentosAtivos")
    args.output.mkdir(parents=True,exist_ok=args.resume)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    source,_,removed=source_mesh(args.source,"triposr-raw",1.8)
    source.data.transform(Matrix.Rotation(math.radians(args.front_yaw),4,"Z"))
    high=surface(source.data)
    height,sections,measured=anatomical_landmarks(source,high[0])
    scene,cam,center=render_setup()
    report={"source":str(args.source),"height":height,"source_faces_removed":removed,
            "front_yaw_degrees":args.front_yaw,"source_sections":sections,"variants":[]}
    if args.resume:
        previous = json.loads((args.output/"report.json").read_text())
        if previous["source"] != str(args.source) or previous["front_yaw_degrees"] != args.front_yaw:
            raise ValueError("Existing experiment uses different source or orientation")
        report["variants"] = previous["variants"]
    complete = {(r["method"],r["target"]) for r in report["variants"]}
    for method in ("A","B"):
        for target in (1000,2000,4000):
            if (method,target) in complete:
                continue
            folder=args.output/f"{method}{target}"
            folder.mkdir()
            if method=="A":
                obj=direct(source,target,height,measured)
                projection=None
            else:
                obj,projection=structured(high[0],height,sections,measured,target)
            uv_unwrap(obj)
            atlas,coverage,distance=bake(obj,high)
            material=bpy.data.materials.new("Reprojected colors")
            material.use_nodes=True
            tex=material.node_tree.nodes.new("ShaderNodeTexImage")
            shader=material.node_tree.nodes["Principled BSDF"]
            shader.inputs["Roughness"].default_value=.85
            material.node_tree.links.new(tex.outputs["Color"],shader.inputs["Base Color"])
            obj.data.materials.clear()
            obj.data.materials.append(material)
            for polygon in obj.data.polygons:
                polygon.material_index=0
                polygon.use_smooth=True
            for size in (256,512):
                tex.image=save_texture(atlas,size,folder)
                render(scene,cam,center,(0,-5,0),folder/f"frente-{size}.png")
                if size==512:
                    render(scene,cam,center,(0,5,0),folder/"costas-512.png")
                    render(scene,cam,center,(5,0,0),folder/"lateral-512.png")
            wire_preview(obj,scene,cam,center,folder)
            activate(obj)
            bpy.ops.export_scene.gltf(filepath=str(folder/"malha.glb"),export_format="GLB",
                                       export_yup=True,export_extras=True,use_selection=True)
            source.hide_set(True)
            bpy.context.preferences.filepaths.save_version=0
            bpy.ops.wm.save_as_mainfile(filepath=str(folder/"malha.blend"),copy=True)
            obj.data.calc_loop_triangles()
            report["variants"].append(dict(method=method,target=target,vertices=len(obj.data.vertices),
                triangles=len(obj.data.loop_triangles),quads=sum(len(f.vertices)==4 for f in obj.data.polygons),
                polygons=len(obj.data.polygons),coverage=coverage,distance_p95=distance,projection=projection))
            (args.output/"report.json").write_text(json.dumps(report,indent=2))
            bpy.data.objects.remove(obj,do_unlink=True)


if __name__=="__main__":
    main()
