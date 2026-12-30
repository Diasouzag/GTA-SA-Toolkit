"""Read non-native Bin Mesh PLG batches and compare them with geometry faces."""

from collections import Counter
from dataclasses import dataclass

from .payload import Cursor, DffError, payload


@dataclass(frozen=True)
class MeshBatch:
    material_index: int
    indices: tuple[int, ...]


@dataclass(frozen=True)
class FaceComparison:
    matching_topology: int
    matching_material: int
    different_material: int
    missing_topology: int
    extra_topology: int


@dataclass(frozen=True)
class BinMesh:
    flags: int
    total_indices: int
    batches: tuple[MeshBatch, ...]
    warnings: tuple[str, ...]
    comparison: FaceComparison | None = None

    @property
    def triangle_strip(self):
        return bool(self.flags & 1)

    def triangles(self, batch):
        ids = batch.indices
        if self.triangle_strip:
            for i in range(2, len(ids)):
                a, b, c = ids[i - 2:i + 1]
                if i & 1:
                    a, b = b, a
                if a != b and b != c and a != c:
                    yield a, b, c
        else:
            for i in range(0, len(ids) - 2, 3):
                yield ids[i:i + 3]


def read_binmesh(stream, node, geometry, max_bytes, max_records):
    cur = Cursor(payload(stream, node, max_bytes), node.payload_offset)
    flags, count, total = cur.unpack("3I")
    if max(count, total) > max_records:
        raise DffError(node.offset, "Bin Mesh count exceeds configured limit")
    if flags not in (0, 1):
        raise DffError(node.offset, f"unsupported Bin Mesh flags {flags:#x}")
    batches = []
    warnings = []
    consumed = 0
    for _ in range(count):
        n, material = cur.unpack("Ii")
        consumed += n
        if consumed > total:
            raise DffError(node.offset, "Bin Mesh indices exceed declared total")
        ids = tuple(x for (x,) in cur.array("I", n))
        if material < 0 or material >= len(geometry.materials):
            warnings.append(f"Bin Mesh material index {material} out of range")
        if any(i >= geometry.vertex_count for i in ids):
            warnings.append("Bin Mesh vertex index out of range")
        if not flags and n % 3:
            warnings.append("triangle-list batch has incomplete final triangle")
        batches.append(MeshBatch(material, ids))
    if consumed != total:
        raise DffError(node.offset, "Bin Mesh total index count disagrees")
    cur.finish()
    mesh = BinMesh(flags, total, tuple(batches), ())
    # Compare material and unordered vertex triples; winding is not assessed.
    comparison = None
    if geometry.triangles:
        expected = Counter((t.material_index, tuple(sorted(t.vertices))) for t in geometry.triangles)
        actual = Counter((b.material_index, tuple(sorted(t)))
                         for b in batches for t in mesh.triangles(b))
        expected_topology = Counter(tuple(sorted(t.vertices)) for t in geometry.triangles)
        actual_topology = Counter()
        for (_, triangle), count in actual.items():
            actual_topology[triangle] += count
        topology = sum((expected_topology & actual_topology).values())
        material = sum((expected & actual).values())
        comparison = FaceComparison(topology, material, topology - material,
                                    sum((expected_topology - actual_topology).values()),
                                    sum((actual_topology - expected_topology).values()))
        if expected != actual:
            warnings.append(f"Bin Mesh differs from geometry faces: "
                            f"{sum((expected - actual).values())} missing, "
                            f"{sum((actual - expected).values())} extra")
    return BinMesh(flags, total, tuple(batches), tuple(warnings), comparison)
