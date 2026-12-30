"""Decode conventional, non-native RenderWare geometry structures."""

from dataclasses import dataclass
from math import isfinite

from .payload import Cursor, DffError, UnsupportedGeometryError, one_child, payload
from .materials import Material, read_material_list

Vec3 = tuple[float, float, float]
UV = tuple[float, float]


@dataclass(frozen=True)
class BoundingBox:
    minimum: Vec3
    maximum: Vec3

    @property
    def dimensions(self) -> Vec3:
        return tuple(b - a for a, b in zip(self.minimum, self.maximum))


@dataclass(frozen=True)
class Triangle:
    vertices: tuple[int, int, int]
    material_index: int


@dataclass(frozen=True)
class MorphTarget:
    sphere: tuple[float, float, float, float]
    vertices: tuple[Vec3, ...] | None
    normals: tuple[Vec3, ...] | None
    bounding_box: BoundingBox | None


@dataclass(frozen=True)
class Geometry:
    offset: int
    flags: int
    vertex_count: int
    triangle_count: int
    morph_target_count: int
    surface_properties: tuple[float, float, float] | None
    uv_layers: tuple[tuple[UV, ...], ...]
    triangles: tuple[Triangle, ...]
    morph_targets: tuple[MorphTarget, ...]
    materials: tuple[Material, ...]
    bounding_box: BoundingBox | None


def bounds(points, offset):
    if not points:
        return None
    if any(not isfinite(v) for point in points for v in point):
        raise DffError(offset, "non-finite vertex coordinate")
    return BoundingBox(tuple(min(p[i] for p in points) for i in range(3)),
                       tuple(max(p[i] for p in points) for i in range(3)))


def read_geometry(stream, node, *, max_bytes, max_records) -> Geometry:
    struct_node = one_child(node, 1)
    cur = Cursor(payload(stream, struct_node, max_bytes), struct_node.payload_offset)
    flags, triangles_n, vertices_n, morphs_n = cur.unpack("4I")
    if flags & 0x01000000:
        raise UnsupportedGeometryError(struct_node.offset, "native geometry is unsupported")
    if max(triangles_n, vertices_n, morphs_n) > max_records:
        raise DffError(struct_node.offset, "geometry count exceeds configured limit")
    surface = cur.unpack("3f") if struct_node.header.version < 0x34000 else None
    if flags & 0x8:
        cur.take(vertices_n * 4)  # Prelit vertex colors are outside this stage.
    uv_count = (flags >> 16) & 0xFF
    if not uv_count:
        uv_count = 2 if flags & 0x80 else 1 if flags & 0x4 else 0
    if uv_count * vertices_n > max_records:
        raise DffError(struct_node.offset, "UV count exceeds configured limit")
    uvs = tuple(cur.array("2f", vertices_n) for _ in range(uv_count))
    triangles = []
    for b, a, material, c in cur.array("4H", triangles_n):
        if max(a, b, c) >= vertices_n:
            raise DffError(struct_node.payload_offset + cur.pos, "triangle vertex index out of range")
        triangles.append(Triangle((a, b, c), material))
    targets = []
    all_bounds = []
    for _ in range(morphs_n):
        sphere = cur.unpack("4f")
        has_vertices, has_normals = cur.unpack("2I")
        if has_vertices not in (0, 1) or has_normals not in (0, 1):
            raise DffError(struct_node.payload_offset + cur.pos - 8, "invalid morph presence flags")
        vertices = cur.array("3f", vertices_n) if has_vertices else None
        normals = cur.array("3f", vertices_n) if has_normals else None
        box = bounds(vertices, struct_node.payload_offset + cur.pos) if vertices is not None else None
        if box:
            all_bounds.extend((box.minimum, box.maximum))
        targets.append(MorphTarget(sphere, vertices, normals, box))
    cur.finish()
    materials = read_material_list(stream, one_child(node, 8), max_bytes, max_records)
    for tri in triangles:
        if tri.material_index >= len(materials):
            raise DffError(struct_node.offset, "triangle material index out of range")
    return Geometry(node.offset, flags, vertices_n, triangles_n, morphs_n, surface,
                    uvs, tuple(triangles), tuple(targets), materials,
                    bounds(all_bounds, struct_node.offset))
