"""Read-only SCM bytecode audit for the limited operand types used by our tests."""
import argparse
import json
from pathlib import Path
import struct

def audit(data, definitions):
    end=data.find(b"FLAG\x00")
    if end<0: end=len(data)
    pos=0
    rows=[]
    def operand():
        nonlocal pos
        if pos>=end: raise ValueError("truncated operand")
        t=data[pos]; pos+=1
        sizes={1:4,2:2,3:2,4:1,5:2,6:4,9:8}
        if t==14:
            if pos>=end: raise ValueError("truncated string")
            size=data[pos]; pos+=1
        elif t in sizes: size=sizes[t]
        else: raise ValueError(f"unknown operand {t:#x} at {pos-1:#x}")
        if pos+size>end: raise ValueError("truncated operand data")
        raw=data[pos:pos+size]; pos+=size
        if t==9 or t==14: return raw.rstrip(b"\0").decode("ascii","replace")
        return f"{t:02x}:{raw.hex()}"
    while pos<end:
        start=pos
        if pos+2>end: raise ValueError("truncated opcode")
        op=struct.unpack_from("<H",data,pos)[0]; pos+=2
        key=f"{op & 0x7fff:04X}"
        cmd=definitions.get(key)
        if not cmd: raise ValueError(f"unknown opcode {op:#x} at {start:#x}")
        count=sum(i.get("type")!="arguments" for i in cmd.get("input",[]))+len(cmd.get("output",[]))
        args=[operand() for _ in range(count)]
        if any(i.get("type")=="arguments" for i in cmd.get("input",[])):
            while pos<end and data[pos]!=0: args.append(operand())
            if pos>=end: raise ValueError("missing varargs terminator")
            pos+=1
        rows.append({"offset":start,"opcode":key,"name":cmd.get("name"),"args":args})
    return rows

def main():
    p=argparse.ArgumentParser()
    p.add_argument("files",nargs="+",type=Path)
    p.add_argument("--definitions",required=True,type=Path,help="Path to your licensed Sanny Builder SA opcode definitions")
    a=p.parse_args()
    j=json.loads(a.definitions.read_text(encoding="utf8"))
    defs={c["id"].upper():c for e in j["extensions"] for c in e.get("commands",[])}
    for path in a.files:
        print(json.dumps({"file":str(path),"instructions":audit(path.read_bytes(),defs)},ensure_ascii=True))
if __name__=="__main__": main()
