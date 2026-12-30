"""Private local round-trip of the reference using DragonFF."""
import argparse
from pathlib import Path
import sys
sys.dont_write_bytecode=True
import bpy
p=argparse.ArgumentParser()
p.add_argument("--dff",required=True); p.add_argument("--txd",required=True); p.add_argument("--output",required=True)
a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
out=Path(a.output); out.mkdir(parents=True,exist_ok=True)
if not bpy.app.background or bpy.app.online_access: raise RuntimeError("offline background required")
bpy.ops.preferences.addon_enable(module="bl_ext.user_default.dragonff")
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)
for path in (a.dff,a.txd):
    r=bpy.ops.import_scene.dff(filepath=path,load_images=False)
    if "FINISHED" not in r: raise RuntimeError(f"Import failed {path}: {r}")
r=bpy.ops.export_dff.scene(filepath=str(out/"player.dff"),export_version="0x36003",export_coll=False,only_selected=False)
if "FINISHED" not in r: raise RuntimeError(str(r))
r=bpy.ops.scene.dragonff_txd_export(filepath=str(out/"reexport.txd"),only_used_textures=False)
if "FINISHED" not in r: raise RuntimeError(str(r))
