"""Local read-only diagnostic for pedestrian DFF/TXD pairs."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct
import sys
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from rwcore import inspect_file
from dff_inspector import inspect_dff
from txd_inspector import inspect_txd
from pedestrian_validator import validate_reports

def summarize(dff_path, txd_path):
    tree = inspect_file(dff_path)
    txd_tree = inspect_file(txd_path)
    counts = Counter()
    lines = []
    raw = []
    with dff_path.open("rb") as stream:
        def visit(nodes, depth=0):
            for n in nodes:
                counts[n.name] += 1
                lines.append(f'{"  "*depth}{n.name} 0x{n.header.type_id:X} @{n.offset} size={n.header.size} version=0x{n.header.version:X}')
                if n.header.type_id in (20, 31):
                    for item in (n.children if n.header.type_id == 20 else (n,)):
                        if item.header.type_id in (1, 31):
                            stream.seek(item.payload_offset)
                            raw.append({"parent": n.name, "offset": item.offset, "size": item.header.size,
                                        "hex": stream.read(min(item.header.size, 64)).hex()})
                visit(n.children, depth+1)
        visit(tree)
    d = inspect_dff(dff_path)
    t = inspect_txd(txd_path)
    v = validate_reports(d,t)
    frames = [{"index": f.index, "name": f.name, "parent": f.parent, "flags": f.flags,
               "bone_id": f.hanim.bone_id if f.hanim else None,
               "nodes": [vars(n) for n in f.hanim.nodes] if f.hanim else [],
               "rotation": f.rotation, "position": f.position}
              for l in d.frame_lists for f in l.frames]
    rigs=[]
    for rig in d.geometry_rigs:
        s=rig.skin
        rigs.append({"skin": None if not s else {
            "bones":s.bone_count,"used":s.used_bones,"max_declared":s.declared_max_weights,
            "legacy":s.legacy,"warnings":s.warnings,
            "influence_histogram":dict(Counter(sum(w != 0 for w in ws) for ws in s.weights)),
            "weight_sum_min":min(map(sum,s.weights),default=0),
            "weight_sum_max":max(map(sum,s.weights),default=0),
            "matrices":s.inverse_matrices},
            "bin_mesh": None if not rig.bin_mesh else {
                "flags":rig.bin_mesh.flags,
                "batches":[{"material":b.material_index,"indices":len(b.indices)} for b in rig.bin_mesh.batches]},
            "warnings":rig.warnings})
    def tree_lines(nodes, depth=0):
        result=[]
        for n in nodes:
            result.append(f'{"  "*depth}{n.name} 0x{n.header.type_id:X} @{n.offset} size={n.header.size} version=0x{n.header.version:X}')
            result.extend(tree_lines(n.children,depth+1))
        return result
    return {"sha256":{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in (dff_path,txd_path)},
            "tree":lines,"counts":counts,"atomic_raw":raw,"frames":frames,"rigs":rigs,
            "txd_tree":tree_lines(txd_tree),
            "geometry":[{"vertices":g.vertex_count,"triangles":g.triangle_count,
                         "materials":[str(m) for m in g.materials]} for g in d.geometries],
            "txd":{"version":t.version,"device_id":t.device_id,
                   "textures":[{"name":x.name,"mask":x.mask,"platform":x.platform,
                                "format":x.d3d_format,"raster":x.raster_format,
                                "width":x.width,"height":x.height,"depth":x.depth,
                                "alpha":x.alpha_flag,"compression":x.compression,
                                "mips":[m.size for m in x.mipmaps]} for x in t.textures]},
            "validator":{"valid":v.structurally_valid,"complete":v.complete,
                         "findings":[vars(f) for f in v.findings]}}
if __name__ == "__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--pair", nargs=3, action="append", required=True, metavar=("NAME","DFF","TXD"))
    p.add_argument("--output", required=True)
    a=p.parse_args()
    result={name:summarize(Path(d),Path(t)) for name,d,t in a.pair}
    Path(a.output).write_text(json.dumps(result,indent=2,ensure_ascii=True),encoding="utf8")
