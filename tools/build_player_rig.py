"""Build a player replacement from an original DFF and a read-only rig reference.

Only the reference frame hierarchy, bind matrices and Atomic metadata are used.
No reference geometry, materials or textures are copied.
"""
import argparse
from pathlib import Path
import struct
import sys
import shutil
import json
import hashlib
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from rwcore import inspect_bytes
from dff_inspector import inspect_dff
from txd_inspector import inspect_txd
from pedestrian_validator import validate_reports
from pedestrian_validator.player_profile import compare_player_profile

def pack_chunk(node, payload):
    return struct.pack("<III",node.header.type_id,len(payload),node.header.library_id)+payload

def find(nodes, kind):
    result=[]
    for n in nodes:
        if n.header.type_id==kind: result.append(n)
        result.extend(find(n.children,kind))
    return result

def unique(nodes,kind):
    found=find(nodes,kind)
    if len(found)!=1: raise ValueError(f"expected one chunk {kind}, got {len(found)}")
    return found[0]

def raw(data,n):
    return data[n.payload_offset:n.end_offset]

def skin_parts(data,n,vertices):
    b=raw(data,n)
    count,used,maxw,pad=struct.unpack_from("<4B",b)
    if not used: raise ValueError("legacy Skin unsupported")
    start=4+used
    indices=b[start:start+4*vertices]
    weights=b[start+4*vertices:start+20*vertices]
    matrix_start=start+20*vertices
    matrices=b[matrix_start:matrix_start+64*count]
    if len(matrices)!=64*count or len(weights)!=16*vertices:
        raise ValueError("truncated skin")
    return count,indices,weights,matrices

def convert_geometry(payload):
    """Rotate Z-up Courier coordinates into the reference player space."""
    data=bytearray(payload)
    flags,triangles,vertices,morphs=struct.unpack_from("<4I",data)
    if flags & 0x01000000: raise ValueError("native geometry unsupported")
    # This producer emits modern RW geometry with no legacy surface coefficients.
    uv_count=(flags>>16)&255
    if not uv_count: uv_count=2 if flags&0x80 else 1 if flags&4 else 0
    pos=16+(4*vertices if flags&8 else 0)+8*vertices*uv_count+8*triangles
    def vector(offset, point):
        x,y,z=struct.unpack_from("<3f",data,offset)
        struct.pack_into("<3f",data,offset,z-(.87 if point else 0),
                         -y-(.05 if point else 0),x)
    for _ in range(morphs):
        vector(pos,True)
        has_vertices,has_normals=struct.unpack_from("<2I",data,pos+16)
        pos+=24
        if has_vertices:
            for i in range(vertices): vector(pos+12*i,True)
            pos+=12*vertices
        if has_normals:
            for i in range(vertices): vector(pos+12*i,False)
            pos+=12*vertices
    if pos!=len(data): raise ValueError("unexpected geometry layout")
    return bytes(data)

def build(source, reference, output):
    source=Path(source); reference=Path(reference); output=Path(output)
    a=source.read_bytes(); b=reference.read_bytes()
    at=inspect_bytes(a); bt=inspect_bytes(b)
    sd=inspect_dff(source); rd=inspect_dff(reference)
    if len(sd.geometries)!=1 or len(rd.geometries)!=1: raise ValueError("single geometry required")
    ss=sd.geometry_rigs[0].skin; rs=rd.geometry_rigs[0].skin
    def index_ids(report):
        tables=[f.hanim.nodes for l in report.frame_lists for f in l.frames if f.hanim and f.hanim.nodes]
        if len(tables)!=1: raise ValueError("one HAnim table required")
        return {n.index:n.bone_id for n in tables[0]}
    si=index_ids(sd); ri=index_ids(rd); reverse={v:k for k,v in ri.items()}
    if len(reverse)!=len(ri): raise ValueError("duplicate reference bone IDs")
    # Reference +Z is the opposite side to Courier +X after axis conversion.
    def side_correct(id_):
        if 21<=id_<=26 or 41<=id_<=44: return id_+10
        if 31<=id_<=36 or 51<=id_<=54: return id_-10
        return id_
    mapping={i:reverse[side_correct(id_)] for i,id_ in si.items() if side_correct(id_) in reverse}
    if not ss or not rs: raise ValueError("Skin required")
    av=sd.geometries[0].vertex_count; bv=rd.geometries[0].vertex_count
    _,indices,weights,_=skin_parts(a,unique(at,278),av)
    _,_,_,matrices=skin_parts(b,unique(bt,278),bv)
    remapped=bytearray(indices)
    used=set()
    for v in range(av):
        ws=struct.unpack_from("<4f",weights,v*16)
        for slot,w in enumerate(ws):
            pos=v*4+slot
            if w:
                if remapped[pos] not in mapping: raise ValueError(f"unmapped bone {remapped[pos]}")
                remapped[pos]=mapping[remapped[pos]]; used.add(remapped[pos])
            else: remapped[pos]=0
    maxw=max(sum(w!=0 for w in struct.unpack_from("<4f",weights,v*16)) for v in range(av))
    new_skin=bytes((rs.bone_count,len(used),maxw,0))+bytes(sorted(used))+remapped+weights+matrices
    new_skin+=struct.pack("<iii",0,0,0)
    frame=unique(bt,14)
    ref_atomic=unique(bt,20)
    atomic_struct=next(n for n in ref_atomic.children if n.header.type_id==1)
    replacements={unique(at,14).offset:raw(b,frame),unique(at,278).offset:new_skin}
    src_atomic=unique(at,20)
    src_struct=next(n for n in src_atomic.children if n.header.type_id==1)
    replacements[src_struct.offset]=raw(b,atomic_struct)
    # The source exporter emitted zero filtering/addressing for the DFF
    # texture reference. Adopt the working reference's sampler settings.
    src_texture=unique(at,6)
    ref_textures=find(bt,6)
    if not ref_textures: raise ValueError("reference texture required")
    src_sampler=next(n for n in src_texture.children if n.header.type_id==1)
    ref_sampler=next(n for n in ref_textures[0].children if n.header.type_id==1)
    if src_sampler.header.size!=4 or ref_sampler.header.size!=4:
        raise ValueError("unexpected texture sampler layout")
    replacements[src_sampler.offset]=raw(b,ref_sampler)
    geometry=unique(at,15)
    geometry_struct=next(n for n in geometry.children if n.header.type_id==1)
    if geometry_struct.header.version < 0x34000: raise ValueError("legacy geometry unsupported")
    replacements[geometry_struct.offset]=convert_geometry(raw(a,geometry_struct))
    def rebuild(n):
        if n.offset in replacements: return pack_chunk(n,replacements[n.offset])
        if n.children: return pack_chunk(n,b"".join(rebuild(c) for c in n.children))
        return a[n.offset:n.end_offset]
    result=b"".join(rebuild(n) for n in at)
    output.mkdir(parents=True,exist_ok=True)
    dest=output/"player.dff"
    dest.write_bytes(result)
    return {"mapping":mapping,"vertices":av,"bones":rs.bone_count,
            "source_sha256":hashlib.sha256(a).hexdigest(),
            "reference_sha256":hashlib.sha256(b).hexdigest(),
            "output_sha256":hashlib.sha256(result).hexdigest()}

def main():
    p=argparse.ArgumentParser()
    for name in ("source","reference","txd","output"): p.add_argument("--"+name,required=True)
    args=p.parse_args()
    out=Path(args.output)
    result=build(args.source,args.reference,out)
    shutil.copyfile(args.txd,out/"player.txd")
    v=validate_reports(inspect_dff(out/"player.dff"),inspect_txd(out/"player.txd"))
    result.update(valid=v.structurally_valid,complete=v.complete,findings=[vars(f) for f in v.findings])
    result["player_profile_differences"]=compare_player_profile(out/"player.dff",args.reference)
    (out/"validation.json").write_text(json.dumps(result,indent=2),encoding="utf8")
    if not v.structurally_valid or not v.complete or result["player_profile_differences"]:
        raise SystemExit("validation failed")
if __name__=="__main__": main()
