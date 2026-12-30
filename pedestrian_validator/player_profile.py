"""Conservative player replacement checks against a known working reference."""
import struct
from rwcore import inspect_file
from dff_inspector import inspect_dff

def walk(nodes):
    for node in nodes:
        yield node
        yield from walk(node.children)

def player_signature(path):
    nodes=list(walk(inspect_file(path)))
    atomics=[n for n in nodes if n.header.type_id==20]
    if len(atomics)!=1: raise ValueError("player profile requires one Atomic")
    structs=[n for n in atomics[0].children if n.header.type_id==1]
    if len(structs)!=1 or structs[0].header.size!=16:
        raise ValueError("unexpected Atomic Struct")
    with open(path,"rb") as stream:
        stream.seek(structs[0].payload_offset)
        atomic=struct.unpack("<4I",stream.read(16))
        rtr=[]
        for n in walk(atomics[0].children):
            if n.header.type_id==31:
                stream.seek(n.payload_offset)
                rtr.append(stream.read(n.header.size).hex())
    report=inspect_dff(path)
    tables=[f.hanim.nodes for l in report.frame_lists for f in l.frames if f.hanim and f.hanim.nodes]
    if len(tables)!=1: raise ValueError("player profile requires one HAnim table")
    frames={f.hanim.bone_id:(report.frame_lists[0].frames[f.parent].hanim.bone_id
            if f.parent>=0 and report.frame_lists[0].frames[f.parent].hanim else None)
            for f in report.frame_lists[0].frames if f.hanim}
    return {"atomic":atomic,"right_to_render":rtr,"version":nodes[0].header.version,
            "nodes":[(n.bone_id,n.index,n.flags) for n in tables[0]],
            "parents":frames,
            "frame_transforms":[(f.rotation,f.position) for f in report.frame_lists[0].frames],
            "skin_bones":[r.skin.bone_count if r.skin else None for r in report.geometry_rigs],
            "bind_matrices":[r.skin.inverse_matrices if r.skin else None for r in report.geometry_rigs]}

def compare_player_profile(path, reference):
    a=player_signature(path); b=player_signature(reference)
    return [key for key in b if a[key]!=b[key]]
