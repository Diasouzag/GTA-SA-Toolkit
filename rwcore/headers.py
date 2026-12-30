"""RenderWare stream header decoding for little-endian PC assets."""

from dataclasses import dataclass
import struct
from typing import BinaryIO

HEADER_SIZE = 12
_HEADER = struct.Struct("<III")


@dataclass(frozen=True)
class ChunkHeader:
    type_id: int
    size: int
    library_id: int

    @property
    def version(self) -> int:
        """Return the packed RenderWare version, without its build number."""
        return decode_version(self.library_id)


def decode_version(library_id: int) -> int:
    """Decode the library stamp using the legacy or newer representation."""
    if not 0 <= library_id <= 0xFFFFFFFF:
        raise ValueError("library_id must fit in an unsigned 32-bit integer")
    if library_id & 0xFFFF0000:
        major_part = ((library_id >> 14) & 0x3FF00) + 0x30000
        return major_part | ((library_id >> 16) & 0x3F)
    return library_id << 8


def read_header(stream: BinaryIO) -> ChunkHeader:
    """Read one header at the current position. Raise EOFError if incomplete."""
    data = stream.read(HEADER_SIZE)
    if len(data) != HEADER_SIZE:
        raise EOFError("incomplete RenderWare chunk header")
    return ChunkHeader(*_HEADER.unpack(data))
