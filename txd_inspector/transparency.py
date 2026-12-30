"""Inspect DXT1 transparent selectors without exporting or decoding an image."""

from dataclasses import dataclass
import struct

from .reader import TxdError


@dataclass(frozen=True)
class Dxt1Transparency:
    blocks: int
    three_color_blocks: int
    transparent_texels: int


def inspect_dxt1_transparency(stream, mip):
    """Count transparent selectors within the image bounds of one DXT1 mip."""
    blocks_x, blocks_y = (mip.width + 3) // 4, (mip.height + 3) // 4
    if mip.size != blocks_x * blocks_y * 8:
        raise TxdError(mip.offset, "DXT1 size does not match dimensions")
    start = stream.tell()
    three = transparent = 0
    try:
        stream.seek(mip.offset)
        for by in range(blocks_y):
            for bx in range(blocks_x):
                data = stream.read(8)
                if len(data) != 8:
                    raise TxdError(stream.tell(), "truncated DXT1 block")
                c0, c1, selectors = struct.unpack("<HHI", data)
                if c0 > c1:
                    continue
                three += 1
                for y in range(min(4, mip.height - by * 4)):
                    for x in range(min(4, mip.width - bx * 4)):
                        transparent += ((selectors >> (2 * (y * 4 + x))) & 3) == 3
        return Dxt1Transparency(blocks_x * blocks_y, three, transparent)
    finally:
        stream.seek(start)
