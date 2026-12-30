"""Refine an existing skinned PC DFF using a local anatomical reference."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import struct
import sys
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from rwcore import inspect_bytes
from dff_inspector import inspect_dff
from dff_inspector.refinement import transfer,rotate_foot
from tools.build_player_rig import unique,raw,pack_chunk,skin_parts
from txd_inspector.production import production_txd
from txd_inspector import inspect_txd,compare_dff_textures
from pedestrian_validator import validate_reports

def weights_of(s):
    return [{i:w for i,w in zip(ii,ww) if w>0} for ii,ww in zip(s.indices,s.weights)]

def refine(source,reference,txd,out,strength=.25,foot_degrees=8,pelvis_offset=.02,crown_offset=.025):
    if not 0<=foot_degrees<=20 or abs(pelvis_offset)>.05 or abs(crown_offset)>.05:
        raise ValueError("refinement parameters outside conservative range")
    source=Path(source); reference=Path(reference); out=Path(out)
    if out.exists() and any(out.iterdir()): raise ValueError("output must be empty")
    d=inspect_dff(source); r=inspect_dff(reference)
    if len(d.geometries)!=1 or len(r.geometries)!=1: raise ValueError("single geometry required")
    g=d.geometries[0]; rg=r.geometries[0]
    skin=d.geometry_rigs[0].skin; rs=r.geometry_rigs[0].skin
    ids={b.skin_index:b.bone_id for b in d.geometry_rigs[0].bone_bindings}
    ri={b.skin_index:b.bone_id for b in r.geometry_rigs[0].bone_bindings}
    rev={v:k for k,v in ids.items()}
    if set(ids.values())!=set(ri.values()): raise ValueError("matching skeleton IDs required")
    pts=g.morph_targets[0].vertices; rp=rg.morph_targets[0].vertices
    old=weights_of(skin)
    rw=[{rev[ri[i]]:v for i,v in w.items()} for w in weights_of(rs)]
    new=transfer(pts,old,rp,rw,ids,ids,strength)
    # Foot pivots estimated from the source foot surface, per anatomical side.
    pivots={}
    for side,bones in [(1,(43,44)),(-1,(53,54))]:
        selected=[p for p,w in zip(pts,old) if sum(v for i,v in w.items() if ids[i] in bones)>.65]
        if selected:
            high=max(p[0] for p in selected)
            ankle=[p for p in selected if p[0]>high-.035]
            pivots[side]=(sum(p[1] for p in ankle)/len(ankle),sum(p[2] for p in ankle)/len(ankle))
    normals=g.morph_targets[0].normals
    positions=[]; ns=[]
    for j,(p,w) in enumerate(zip(pts,old)):
        q=p; n=normals[j] if normals else None
        for side,bones in [(1,(43,44)),(-1,(53,54))]:
            influence=sum(v for i,v in w.items() if ids[i] in bones)
            if influence and side in pivots:
                # Actual lateral sign determines outward yaw.
                pivot=pivots[side]
                lateral=1 if pivot[1]>0 else -1
                q,n=rotate_foot(q,n,pivot,lateral*math.radians(foot_degrees)*influence)
        pelvis=sum(v for i,v in w.items() if ids[i] in (1,2))
        crown=max(0,min(1,(p[0]-.83)/.11))
        q=(q[0],q[1]+pelvis_offset*pelvis+crown_offset*crown,q[2])
        positions.append(q)
        if n: ns.append(n)
    data=source.read_bytes(); tree=inspect_bytes(data)
    gn=unique(tree,15); gs=next(n for n in gn.children if n.header.type_id==1)
    payload=bytearray(raw(data,gs))
    flags,nt,nv,nm=struct.unpack_from("<4I",payload)
    if nm!=1 or flags&0x01000000 or gs.header.version<0x34000: raise ValueError("unsupported geometry")
    uv=(flags>>16)&255 or (2 if flags&128 else 1 if flags&4 else 0)
    off=16+(nv*4 if flags&8 else 0)+uv*nv*8+nt*8
    hv,hn=struct.unpack_from("<II",payload,off+16)
    if not hv: raise ValueError("vertices required")
    center=tuple((min(p[k] for p in positions)+max(p[k] for p in positions))/2 for k in range(3))
    radius=max(math.dist(center,p) for p in positions)
    struct.pack_into("<4f",payload,off,*center,radius)
    off+=24
    for p in positions: struct.pack_into("<3f",payload,off,*p); off+=12
    if hn:
        for n in ns: struct.pack_into("<3f",payload,off,*n); off+=12
    if off!=len(payload): raise ValueError("unexpected geometry size")
    sn=unique(tree,278)
    _,_,_,matrices=skin_parts(data,sn,nv)
    used=sorted({i for w in new for i in w})
    iw=bytearray(); ww=bytearray()
    for w in new:
        pairs=list(w.items()); pairs+= [(0,0)]*(4-len(pairs))
        iw.extend(i for i,v in pairs)
        ww.extend(struct.pack("<4f",*(v for i,v in pairs)))
    maxw=max(map(len,new))
    sk=bytes((skin.bone_count,len(used),maxw,0))+bytes(used)+iw+ww+matrices+struct.pack("<iii",0,0,0)
    replacements={gs.offset:bytes(payload),sn.offset:sk}
    def rebuild(n):
        if n.offset in replacements: return pack_chunk(n,replacements[n.offset])
        if n.children: return pack_chunk(n,b"".join(rebuild(c) for c in n.children))
        return data[n.offset:n.end_offset]
    result=b"".join(rebuild(n) for n in tree)
    out.mkdir(parents=True,exist_ok=True)
    (out/"fam1.dff").write_bytes(result)
    production_txd(txd,out/"fam1.txd")
    nd=inspect_dff(out/"fam1.dff"); nt=inspect_txd(out/"fam1.txd")
    v=validate_reports(nd,nt)
    matches=compare_dff_textures(nd,nt)
    if not v.structurally_valid or not v.complete or any(m.status!="matched" for m in matches):
        raise ValueError("validation failed")
    report={"source_sha256":hashlib.sha256(data).hexdigest(),
            "reference_sha256":hashlib.sha256(reference.read_bytes()).hexdigest(),
            "strength":strength,"foot_degrees":foot_degrees,"pelvis_forward":pelvis_offset,"crown_forward":crown_offset,
            "vertices":nv,"bones":skin.bone_count,"structurally_valid":True,
            "findings":[vars(f) for f in v.findings],
            "output_hashes":{p.name:hashlib.sha256(p.read_bytes()).hexdigest()
                             for p in (out/"fam1.dff",out/"fam1.txd")}}
    (out/"validation.json").write_text(json.dumps(report,indent=2),encoding="utf8")
    return report

if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("source","reference","txd","output"): p.add_argument("--"+k,required=True)
    p.add_argument("--strength",type=float,default=.25)
    p.add_argument("--foot-degrees",type=float,default=8)
    p.add_argument("--pelvis-offset",type=float,default=.02)
    p.add_argument("--crown-offset",type=float,default=.025)
    a=p.parse_args()
    print(json.dumps(refine(a.source,a.reference,a.txd,a.output,a.strength,a.foot_degrees,
                            a.pelvis_offset,a.crown_offset),indent=2))
