"""Experimental anatomical weight transfer and foot alignment in RW player space."""
from collections import defaultdict
from math import cos,sin,dist,isfinite

def normalize(weights,limit=4):
    pairs=sorted(((i,w) for i,w in weights.items() if isfinite(w) and w>0),
                 key=lambda p:(-p[1],p[0]))[:limit]
    total=sum(w for _,w in pairs)
    return {i:w/total for i,w in pairs} if total else {}

def region(bone_id):
    if 41<=bone_id<=44: return "leg41"
    if 51<=bone_id<=54: return "leg51"
    if 21<=bone_id<=26: return "arm21"
    if 31<=bone_id<=36: return "arm31"
    if bone_id in (4,5,6,7,8,201,301,302): return "head"
    return "body"

def rotate_foot(point,normal,pivot,angle):
    """Rotate about the RW X axis (height in this particular rig)."""
    x,y,z=point; py,pz=pivot
    c,s=cos(angle),sin(angle)
    q=(x,py+c*(y-py)-s*(z-pz),pz+s*(y-py)+c*(z-pz))
    if normal is None: return q,None
    nx,ny,nz=normal
    return q,(nx,c*ny-s*nz,s*ny+c*nz)

def transfer(points,weights,ref_points,ref_weights,ids,ref_ids,strength=.55,radius=.18):
    """Blend nearby reference weights in the same anatomical region."""
    if not 0<=strength<=1 or radius<=0: raise ValueError("invalid transfer parameters")
    groups=defaultdict(list)
    for p,w in zip(ref_points,ref_weights):
        if w:
            dominant=max(w,key=w.get)
            groups[region(ref_ids[dominant])].append((p,w))
    result=[]
    for p,w in zip(points,weights):
        if not w: raise ValueError("unweighted source vertex")
        r=region(ids[max(w,key=w.get)])
        # Head detail retains its original weighting.
        if r=="head" or any(ids[i] in (43,44,53,54) and v>0 for i,v in w.items()):
            result.append(normalize(w)); continue
        near=sorted(((dist(p,q),i,v) for i,(q,v) in enumerate(groups[r])),
                    key=lambda x:(x[0],x[1]))[:4]
        near=[(d,v) for d,_,v in near if d<=radius]
        if not near:
            result.append(normalize(w)); continue
        if near[0][0]<1e-7:
            near=[(d,v) for d,v in near if d<1e-7]
        factors=[1/max(d,1e-5)**2 for d,_ in near]; total=sum(factors)
        merged=defaultdict(float)
        for i,v in w.items(): merged[i]+=(1-strength)*v
        for f,(_,v) in zip(factors,near):
            for i,weight in v.items(): merged[i]+=strength*f/total*weight
        result.append(normalize(merged))
    return result
