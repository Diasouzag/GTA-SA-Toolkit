"""Prepare a reversible CJ_POSTBOX experiment from read-only GTA IMG entries."""
import argparse
import hashlib
from io import BytesIO
import json
from pathlib import Path
import shutil
import struct

from dff_inspector import inspect_dff_stream, inspect_dff
from img_inspector import read_directory, read_entry, read_renderware_entry
from rwcore import inspect_stream
from txd_inspector import compare_dff_textures, inspect_txd_stream


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def merge_txd(stock, custom):
    old = inspect_stream(BytesIO(stock))[0]
    new = inspect_stream(BytesIO(custom))[0]
    before = inspect_txd_stream(BytesIO(stock))
    added = inspect_txd_stream(BytesIO(custom))
    names = {t.name.casefold() for t in before.textures}
    if len(added.textures) != 1 or added.textures[0].name.casefold() in names:
        raise ValueError("Expected a distinct custom texture")
    native, = (n for n in new.children if n.header.type_id == 21)
    count_chunk, = (n for n in old.children if n.header.type_id == 1)
    insert = max(n.end_offset for n in old.children if n.header.type_id == 21)
    extra = custom[native.offset:native.end_offset]
    data = bytearray(stock[:insert] + extra + stock[insert:])
    struct.pack_into("<I",data,4,len(data)-12)
    struct.pack_into("<H",data,count_chunk.payload_offset,before.declared_count+1)
    result = bytes(data)
    after = inspect_txd_stream(BytesIO(result))
    assert not after.warnings and [x.name for x in after.textures[:-1]] == [x.name for x in before.textures]
    result_tree = inspect_stream(BytesIO(result))[0]
    prior = [stock[n.offset:n.end_offset] for n in old.children if n.header.type_id == 21]
    current = [result[n.offset:n.end_offset] for n in result_tree.children if n.header.type_id == 21]
    assert current == prior + [extra]
    return result


def col_records(data):
    records = []
    offset = 0
    while offset + 8 <= len(data) and data[offset:offset+4] in (b"COLL",b"COL2",b"COL3",b"COL4"):
        size, = struct.unpack_from("<I",data,offset+4)
        end = offset+size+8
        if size < 24 or end > len(data):
            raise ValueError("Invalid COL record size")
        name = data[offset+8:offset+30].split(b"\0",1)[0].decode("ascii")
        records.append((name,data[offset:end]))
        offset = end
    if any(data[offset:]) or not records:
        raise ValueError("Unexpected trailing COL data")
    return records


def prepare(gta, source, output):
    output.mkdir(parents=True, exist_ok=False)
    control = output / "01-Controle"
    control.mkdir()
    archive = gta / "models/gta3.img"
    slots = {}
    placements = []
    with archive.open("rb") as stream:
        entries = {entry.name.casefold():entry for entry in read_directory(stream).entries}
        for name, kind in (("cj_postbox.dff",16),("roadside.txd",22),("dynamic2.col",None)):
            entry = entries[name]
            data = read_entry(stream,entry) if kind is None else read_renderware_entry(stream,entry,kind)
            if kind is None:
                data = b"".join(blob for _, blob in col_records(data))
            (control/name).write_bytes(data)
            slots[name] = dict(offset=entry.offset,sectors_bytes=entry.size,asset_bytes=len(data),sha256=digest(data))
        for name, entry in entries.items():
            if not name.endswith(".ipl"):
                continue
            payload = read_entry(stream,entry)
            if payload[:4] != b"bnry" or len(payload) < 32:
                continue
            count, = struct.unpack_from("<I",payload,4)
            start, = struct.unpack_from("<I",payload,28)
            if start+40*count > len(payload):
                raise ValueError(f"Truncated placement entry {name}")
            for i in range(count):
                x,y,z,qx,qy,qz,qw,model,interior,lod = struct.unpack_from("<7f3i",payload,start+i*40)
                if model == 1367:
                    placements.append(dict(ipl=name,index=i,xyz=[x,y,z],quaternion=[qx,qy,qz,qw],
                                           interior=interior,lod=lod))
    original = inspect_dff(control/"cj_postbox.dff")
    assert len(original.geometries) == 1
    stock_txd = (control/"roadside.txd").read_bytes()
    matches = compare_dff_textures(original,inspect_txd_stream(BytesIO(stock_txd)))
    assert matches and all(m.status == "matched" for m in matches)
    ide = gta/"data/maps/generic/dynamic2.ide"
    row, = (line.strip() for line in ide.read_text(encoding="latin-1").splitlines()
            if line.split(",")[0].strip()=="1367")
    assert row.split(",")[1].strip().casefold()=="cj_postbox"
    bbox = original.geometries[0].bounding_box
    records = col_records((control/"dynamic2.col").read_bytes())
    [original_col] = [blob for name,blob in records if name.casefold()=="cj_postbox"]
    (output/"combined-roadside.txd").write_bytes(merge_txd(stock_txd,(source/"mailbox.txd").read_bytes()))
    report = dict(archive=str(archive),ide=str(ide),ide_row=row,entries=slots,placements=placements,
                  bounds=[bbox.minimum,bbox.maximum],original_triangles=original.geometries[0].triangle_count,
                  original_texture=[m.reference for m in matches],col_records=len(records),
                  original_target_col_bytes=len(original_col))
    (output/"report.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))


def finalize(output):
    control = output/"01-Controle"
    stock = col_records((control/"dynamic2.col").read_bytes())
    kit = output/"Ajuste"
    fitted = (kit/"cj_postbox.dff").read_bytes()
    txd = (output/"combined-roadside.txd").read_bytes()
    [col] = col_records((kit/"cj_postbox.col").read_bytes())
    assert col[0].casefold()=="cj_postbox"
    patched = [(name, col[1][:8] + blob[8:32] + col[1][32:] if name.casefold()=="cj_postbox" else blob) for name,blob in stock]
    combined = b"".join(blob for _,blob in patched)
    actual = col_records(combined)
    assert actual == patched
    report = inspect_dff_stream(BytesIO(fitted))
    assert sum(g.triangle_count for g in report.geometries)==998
    assert report.frame_lists[0].frames[0].parent == -1
    matches = compare_dff_textures(report,inspect_txd_stream(BytesIO(txd)))
    assert len(matches)==1 and matches[0].status=="matched"
    for case in ("02-IA-ColisaoNativa","03-IA-ColisaoCaixa"):
        folder=output/case
        folder.mkdir()
        (folder/"cj_postbox.dff").write_bytes(fitted)
        (folder/"roadside.txd").write_bytes(txd)
        if case.startswith("03"):
            (folder/"dynamic2.col").write_bytes(combined)
    (output/"hashes.json").write_text(json.dumps({
        f"{folder.name}/{p.name}":digest(p.read_bytes()) for folder in output.glob("0*")
        for p in folder.iterdir() if p.is_file()
    },indent=2))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--gta",type=Path)
    parser.add_argument("--source",type=Path)
    args=parser.parse_args()
    if args.gta is None:
        finalize(args.output)
    else:
        prepare(args.gta,args.source,args.output)
