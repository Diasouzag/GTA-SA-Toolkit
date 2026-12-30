"""Read material lists, shared material slots and texture references."""

from dataclasses import dataclass

from .payload import Cursor, DffError, children_of, one_child, payload


@dataclass(frozen=True)
class TextureReference:
    name: str
    mask: str
    filter_mode: int
    addressing: int


@dataclass(frozen=True)
class Material:
    offset: int
    flags: int
    color: tuple[int, int, int, int]
    textured: bool
    surface_properties: tuple[float, float, float] | None
    texture: TextureReference | None


def read_texture(stream, node, max_bytes):
    header = one_child(node, 1)
    cur = Cursor(payload(stream, header, max_bytes), header.payload_offset)
    filtering, addressing, _ = cur.unpack("BBH")
    cur.finish()
    strings = children_of(node, 2)
    if len(strings) != 2:
        raise DffError(node.offset, "texture requires name and mask strings")

    def text(child):
        return payload(stream, child, max_bytes).split(b"\0", 1)[0].decode("utf-8", "surrogateescape")

    return TextureReference(text(strings[0]), text(strings[1]), filtering, addressing)


def read_material(stream, node, max_bytes):
    header = one_child(node, 1)
    cur = Cursor(payload(stream, header, max_bytes), header.payload_offset)
    flags, r, g, b, a, _, textured = cur.unpack("I4BII")
    surface = cur.unpack("3f") if header.header.version >= 0x30400 else None
    cur.finish()
    textures = children_of(node, 6)
    if len(textures) != int(bool(textured)):
        raise DffError(node.offset, "material texture flag and chunks disagree")
    texture = read_texture(stream, textures[0], max_bytes) if textures else None
    return Material(node.offset, flags, (r, g, b, a), bool(textured), surface, texture)


def read_material_list(stream, node, max_bytes, max_records):
    header = one_child(node, 1)
    cur = Cursor(payload(stream, header, max_bytes), header.payload_offset)
    count, = cur.unpack("I")
    if count > max_records:
        raise DffError(header.offset, "material count exceeds configured limit")
    indices = cur.array("i", count)
    cur.finish()
    definitions = iter(children_of(node, 7))
    materials = []
    for i, (index,) in enumerate(indices):
        if index == -1:
            child = next(definitions, None)
            if child is None:
                raise DffError(node.offset, "missing material definition")
            materials.append(read_material(stream, child, max_bytes))
        elif 0 <= index < i:
            materials.append(materials[index])
        else:
            raise DffError(header.offset, "invalid material reference")
    if next(definitions, None) is not None:
        raise DffError(node.offset, "extra material definition")
    return tuple(materials)
