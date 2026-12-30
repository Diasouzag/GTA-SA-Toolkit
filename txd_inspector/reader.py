"""Parse D3D8/D3D9 native texture metadata without decoding or retaining pixels."""

from dataclasses import dataclass
from pathlib import Path
import struct

from rwcore import inspect_stream


class TxdError(ValueError):
    """Invalid or unsupported texture dictionary data."""

    def __init__(self, offset, reason):
        self.offset = offset
        super().__init__(f"offset 0x{offset:X}: {reason}")


class UnsupportedTxdError(TxdError):
    """A recognized layout outside the supported PC texture formats."""


D3D_FORMATS = {
    20: "R8G8B8", 21: "A8R8G8B8", 22: "X8R8G8B8", 23: "R5G6B5",
    24: "X1R5G5B5", 25: "A1R5G5B5", 26: "A4R4G4B4", 28: "A8",
    41: "P8", 50: "L8", 51: "A8L8",
}
DXT = {int.from_bytes(f"DXT{i}".encode("ascii"), "little"): f"DXT{i}" for i in range(1, 6)}
RASTER_FORMATS = {0: "default", 1: "1555", 2: "565", 3: "4444", 4: "L8",
                  5: "8888", 6: "888", 7: "D16", 8: "D24", 9: "D32", 10: "555"}


@dataclass(frozen=True)
class MipLevel:
    level: int
    width: int
    height: int
    offset: int
    size: int
    expected_size: int | None


@dataclass(frozen=True)
class NativeTexture:
    offset: int
    platform_id: int
    platform: str
    name: str
    mask: str
    filter_mode: int
    addressing: int
    raster_flags: int
    raster_format: str
    d3d_code: int
    d3d_format: str
    width: int
    height: int
    depth: int
    raster_type: int
    properties: int
    alpha_flag: bool
    compressed: bool
    compression: str | None
    auto_mipmaps: bool
    raster_mipmaps: bool
    palette_size: int
    mipmaps: tuple[MipLevel, ...]
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class TextureDictionary:
    offset: int
    version: int
    device_id: int
    declared_count: int
    textures: tuple[NativeTexture, ...]
    warnings: tuple[str, ...]


class Reader:
    def __init__(self, stream, start, end):
        self.stream, self.pos, self.end = stream, start, end

    def take(self, size):
        if size < 0 or size > self.end - self.pos:
            raise TxdError(self.pos, "native texture payload truncated")
        self.stream.seek(self.pos)
        data = self.stream.read(size)
        if len(data) != size:
            raise TxdError(self.pos, "file truncated")
        self.pos += size
        return data

    def skip(self, size):
        if size < 0 or size > self.end - self.pos:
            raise TxdError(self.pos, "native texture data exceeds chunk boundary")
        self.pos += size

    def unpack(self, fmt):
        layout = struct.Struct("<" + fmt)
        return layout.unpack(self.take(layout.size))


def expected_size(width, height, depth, compression, palette_size):
    if compression in ("DXT1", "DXT2", "DXT3", "DXT4", "DXT5"):
        block = 8 if compression == "DXT1" else 16
        return max(1, (width + 3) // 4) * max(1, (height + 3) // 4) * block
    if compression or depth not in (4, 8, 16, 24, 32):
        return None
    return ((width * depth + 7) // 8) * height


def only_struct(node):
    structs = [c for c in node.children if c.header.type_id == 1]
    if len(structs) != 1:
        raise TxdError(node.offset, "expected exactly one Struct")
    return structs[0]


def read_native(stream, node, max_levels):
    header = only_struct(node)
    r = Reader(stream, header.payload_offset, header.end_offset)
    platform, filtering, addressing, _, name, mask = r.unpack("I2BH32s32s")
    if platform not in (8, 9):
        raise UnsupportedTxdError(header.offset, f"unsupported native platform {platform}")
    raster, code, width, height, depth, levels, kind, prop = r.unpack("IIHHBBBB")
    if not width or not height or not 1 <= levels <= max_levels:
        raise TxdError(header.offset, "invalid dimensions or mipmap count")
    if platform == 9 and prop & 2:
        raise UnsupportedTxdError(header.offset, "cube textures are unsupported")
    if platform == 8:
        compression = f"DXT{prop}" if 1 <= prop <= 5 else (f"unknown:{prop}" if prop else None)
        compressed = prop != 0
        alpha = bool(code)
        d3d = "not stored (D3D8)"
    else:
        compression = DXT.get(code)
        compressed = bool(prop & 8) or compression is not None
        alpha = bool(prop & 1)
        d3d = DXT.get(code, D3D_FORMATS.get(code, f"0x{code:08X}"))
        if compressed and compression is None:
            compression = f"unknown:0x{code:08X}"
    palette = 1024 if raster & 0x2000 else 128 if raster & 0x4000 else 0
    warnings = []
    if raster & 0x6000 == 0x6000:
        raise TxdError(header.offset, "conflicting palette flags")
    r.skip(palette)
    if levels > max(width, height).bit_length():
        warnings.append("more mip levels than a full dimension chain")
    if platform == 9 and bool(prop & 8) != bool(DXT.get(code)):
        warnings.append("D3D9 compression flag and format disagree")
    mips = []
    for level in range(levels):
        size, = r.unpack("I")
        w, h = max(1, width >> level), max(1, height >> level)
        expected = expected_size(w, h, depth, compression, palette)
        if expected is not None and size != expected:
            warnings.append(f"mip {level}: stored size {size}, tightly packed estimate {expected}")
        mips.append(MipLevel(level, w, h, r.pos, size, expected))
        r.skip(size)
    if r.pos != r.end:
        raise TxdError(r.pos, "unexpected trailing native texture data")
    decode = lambda b: b.split(b"\0", 1)[0].decode("utf-8", "surrogateescape")
    return NativeTexture(node.offset, platform, f"D3D{platform}", decode(name), decode(mask),
                         filtering, addressing, raster, RASTER_FORMATS.get((raster >> 8) & 15, "unknown"),
                         code, d3d, width, height, depth, kind, prop, alpha, compressed,
                         compression, bool(raster & 0x1000) or (platform == 9 and bool(prop & 4)),
                         bool(raster & 0x8000), palette, tuple(mips), tuple(warnings))


def inspect_txd_stream(stream, *, max_levels=32):
    """Inspect one dictionary from the current position and restore the position."""
    if max_levels < 1:
        raise ValueError("max_levels must be positive")
    start = stream.tell()
    try:
        roots = inspect_stream(stream)
        if len(roots) != 1 or roots[0].header.type_id != 22:
            raise TxdError(start, "expected one Texture Dictionary")
        root = roots[0]
        s = only_struct(root)
        r = Reader(stream, s.payload_offset, s.end_offset)
        count, device = r.unpack("HH")
        if r.pos != r.end:
            raise TxdError(r.pos, "unexpected dictionary Struct data")
        textures = tuple(read_native(stream, n, max_levels) for n in root.children
                         if n.header.type_id == 21)
        warnings = () if count == len(textures) else ("declared texture count differs from chunks",)
        return TextureDictionary(root.offset, root.header.version, device, count, textures, warnings)
    finally:
        stream.seek(start)


def inspect_txd(path, **limits):
    with Path(path).open("rb") as stream:
        return inspect_txd_stream(stream, **limits)
