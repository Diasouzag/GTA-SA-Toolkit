"""Assemble front and profile sheets and compare posed candidate measurements."""
import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("experiment",type=Path)
    root=p.parse_args().experiment
    rows=[json.loads((root/name/"poses.json").read_text()) for name in ("A2000","B2000")]
    labels={"repouso":"Repouso","caminhada":"Caminhada","corrida":"Corrida",
            "joelhos":"Joelhos","cotovelos":"Cotovelos","tronco":"Tronco","bracos":"Braços"}
    size=236
    for suffix,label in (("","frente"),("-perfil","perfil")):
        sheet=Image.new("RGB",(size*7,(size+24)*2),"#282828")
        draw=ImageDraw.Draw(sheet)
        for y,kind in enumerate(("A2000","B2000")):
            for x,(pose,text) in enumerate(labels.items()):
                dx,dy=x*size,y*(size+24)
                draw.text((dx+8,dy+5),f"{kind} · {text}",fill="white")
                with Image.open(root/kind/f"{pose}{suffix}.png") as img:
                    sheet.paste(img.convert("RGB").resize((size,size),Image.Resampling.LANCZOS),(dx,dy+24))
        sheet.save(root/f"comparacao-{label}.png")
    table=[]
    for name in labels:
        entry={"pose":name}
        for kind,data in zip(("A2000","B2000"),rows):
            result=data["poses"][name]
            entry[kind]={key:result[key] for key in ("edge_p05","edge_p95","edge_max",
                          "edges_over_1p5","volume_ratio","intersection_pairs","foot_yaw")}
            pelvis=data["poses"]["repouso"]["joint_positions"]["1"]
            entry[kind]["pelvis_displacement"] = sum((a-b)**2 for a,b in zip(
                pelvis,result["joint_positions"]["1"]))**.5
        table.append(entry)
    (root/"comparacao.json").write_text(json.dumps(table,indent=2))


if __name__=="__main__":
    main()
