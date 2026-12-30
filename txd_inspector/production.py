"""Convert a single opaque PC texture to our production DXT1 TXD."""
from pathlib import Path
from .reader import inspect_txd
from .writer import write_txd

def production_txd(source, destination):
    source=Path(source); destination=Path(destination)
    if source.resolve()==destination.resolve(): raise ValueError("separate output required")
    report=inspect_txd(source)
    if len(report.textures)!=1: raise ValueError("one texture required")
    t=report.textures[0]
    if t.d3d_format=="DXT1":
        destination.write_bytes(source.read_bytes())
        return
    if t.d3d_format!="A8R8G8B8" or len(t.mipmaps)!=1 or t.palette_size:
        raise ValueError("single-mip BGRA32 required")
    m=t.mipmaps[0]
    raw=source.read_bytes()[m.offset:m.offset+m.size]
    rgba=bytearray(raw)
    rgba[0::4],rgba[2::4]=raw[2::4],raw[0::4]
    destination.write_bytes(write_txd(t.name,t.width,t.height,rgba,"BC1"))
