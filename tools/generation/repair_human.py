"""Preserve connectivity and UVs while repairing local triangle intersections."""
import math
import random
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def intersections(points, triangles):
    """Return intersecting nonadjacent triangle pairs after identifying UV seams."""
    lookup, unique, indices = {}, [], []
    for p in points:
        key=tuple(round(float(c),6) for c in p)
        if key not in lookup:
            lookup[key]=len(unique)
            unique.append(p)
        indices.append(lookup[key])
    shared=[{indices[i] for i in triangle} for triangle in triangles]
    tree=BVHTree.FromPolygons(points,triangles,all_triangles=True,epsilon=0)
    return [(a,b) for a,b in tree.overlap(tree) if a<b and not (shared[a] & shared[b])]


def repair(mesh, max_distance=.055, iterations=145):
    mesh.calc_loop_triangles()
    triangles=[tuple(t.vertices) for t in mesh.loop_triangles]
    points=[v.co.copy() for v in mesh.vertices]
    original=[p.copy() for p in points]
    neighbors=[set() for _ in points]
    for edge in mesh.edges:
        i,j=edge.vertices
        neighbors[i].add(j)
        neighbors[j].add(i)
    rng=random.Random(1029)
    pairs=intersections(points,triangles)
    before=len(pairs)
    best=(len(pairs),0.)
    for step in range(iterations):
        if not pairs:
            break
        hot={i for a,b in pairs for j in (a,b) for i in triangles[j]}
        affected=set(hot)
        if step%3!=0:
            affected.update(k for i in hot for k in neighbors[i])
        choices=[]
        for strength in (.20,.40,.65,.90):
            proposal=points.copy()
            for i in affected:
                if not neighbors[i]:
                    continue
                nearby=sum((points[k] for k in neighbors[i]),Vector())/len(neighbors[i])
                shift=(nearby-points[i])*strength*(1 if i in hot else .35)
                q=points[i]+shift
                delta=q-original[i]
                if delta.length>max_distance:
                    q=original[i]+delta.normalized()*max_distance
                proposal[i]=q
            choices.append(proposal)
        if step % 2:
            for _ in range(6):
                proposal=points.copy()
                for i in hot:
                    delta=points[i]+Vector(tuple(rng.uniform(-.006,.006) for _ in range(3)))-original[i]
                    if delta.length>max_distance:
                        delta=delta.normalized()*max_distance
                    proposal[i]=original[i]+delta
                choices.append(proposal)
        improved=False
        for proposal in choices:
            found=intersections(proposal,triangles)
            cost=(len(found),sum((proposal[i]-original[i]).length_squared for i in affected))
            if len(found)<len(pairs) and (not improved or cost<best):
                saved=(proposal,found)
                best=cost
                improved=True
        if improved:
            points,pairs=saved
        elif step>12:
            # Try moving one offending triangle, preserving its edge/UV indices.
            a,b=pairs[step%len(pairs)]
            moved=False
            for face in (triangles[a],triangles[b]):
                p0,p1,p2=(points[i] for i in face)
                normal=(p1-p0).cross(p2-p0).normalized()
                for amplitude in (.002,-.002,.006,-.006,.012,-.012,.022,-.022,.034,-.034):
                    proposal=points.copy()
                    for i in face:
                        delta=points[i]+normal*amplitude-original[i]
                        if delta.length>max_distance:
                            delta=delta.normalized()*max_distance
                        proposal[i]=original[i]+delta
                    found=intersections(proposal,triangles)
                    if len(found)<len(pairs):
                        points,pairs=proposal,found
                        moved=True
                        break
                if moved:
                    break
            if not moved and step%5==0:
                # A bounded plateau step can move the contact off a bad local minimum.
                for proposal in choices:
                    found=intersections(proposal,triangles)
                    if len(found)==len(pairs):
                        points,pairs=proposal,found
                        break
    for vertex,p in zip(mesh.vertices,points):
        vertex.co=p
    mesh.update()
    displacement=[(a-b).length for a,b in zip(original,points)]
    return dict(before=before,after=len(pairs),moved=sum(d>1e-6 for d in displacement),
                max_displacement=max(displacement,default=0.),topology_preserved=True)


if __name__=="__main__":
    from pathlib import Path
    import json
    import sys
    import bpy
    src,dst=map(Path,sys.argv[sys.argv.index("--")+1:])
    bpy.ops.wm.open_mainfile(filepath=str(src))
    obj=bpy.context.view_layer.objects.active
    if obj.type!="MESH":
        raise RuntimeError("Expected the saved retopology object to be active")
    result=repair(obj.data)
    dst.mkdir(parents=True,exist_ok=False)
    (dst/"reparo.json").write_text(json.dumps(result,indent=2))
    if result["after"]:
        raise RuntimeError(f"Intersections remain: {result}")
    bpy.ops.wm.save_as_mainfile(filepath=str(dst/"reparada.blend"))
