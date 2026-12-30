"""Bounded access to the payload of a structurally checked rwcore node."""

import struct


class DffError(ValueError):
    """Invalid or unsupported DFF data at an absolute file offset."""

    def __init__(self, offset: int, message: str):
        self.offset = offset
        super().__init__(f"offset 0x{offset:X}: {message}")


class UnsupportedGeometryError(DffError):
    """Geometry requires a platform specific decoder."""


class Cursor:
    def __init__(self, data: bytes, offset: int):
        self.data = data
        self.offset = offset
        self.pos = 0

    def take(self, size: int) -> bytes:
        if size < 0 or size > len(self.data) - self.pos:
            raise DffError(self.offset + self.pos, "payload truncated")
        result = self.data[self.pos:self.pos + size]
        self.pos += size
        return result

    def unpack(self, fmt: str):
        layout = struct.Struct("<" + fmt)
        if layout.size > len(self.data) - self.pos:
            raise DffError(self.offset + self.pos, "payload truncated")
        result = layout.unpack_from(self.data, self.pos)
        self.pos += layout.size
        return result

    def array(self, fmt: str, count: int) -> tuple:
        layout = struct.Struct("<" + fmt)
        data = self.take(layout.size * count)
        return tuple(layout.iter_unpack(data))

    def finish(self):
        if self.pos != len(self.data):
            raise DffError(self.offset + self.pos, "unexpected trailing payload")


def payload(stream, node, max_bytes):
    if node.header.size > max_bytes:
        raise DffError(node.offset, "payload exceeds configured byte limit")
    stream.seek(node.payload_offset)
    data = stream.read(node.header.size)
    if len(data) != node.header.size:
        raise DffError(node.payload_offset, "payload truncated")
    return data


def children_of(node, type_id):
    return tuple(child for child in node.children if child.header.type_id == type_id)


def one_child(node, type_id):
    matches = children_of(node, type_id)
    if len(matches) != 1:
        raise DffError(node.offset, f"expected one chunk {type_id}, found {len(matches)}")
    return matches[0]
