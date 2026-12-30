"""Read conventional non-native Skin PLG data without changing the stream."""

from dataclasses import dataclass
from math import isfinite

from .payload import Cursor, DffError, payload


@dataclass(frozen=True)
class SkinSplit:
    bone_limit: int
    mesh_count: int
    rle_size: int
    data: bytes


@dataclass(frozen=True)
class Skin:
    bone_count: int
    used_bones: tuple[int, ...]
    declared_max_weights: int
    legacy: bool
    indices: tuple[tuple[int, ...], ...]
    weights: tuple[tuple[float, ...], ...]
    inverse_matrices: tuple[tuple[tuple[float, ...], ...], ...]
    split: SkinSplit | None
    warnings: tuple[str, ...]

    def influences(self, vertex):
        """Return nonzero (bone index, weight) pairs for one vertex."""
        return tuple((i, w) for i, w in zip(self.indices[vertex], self.weights[vertex]) if w != 0)


def read_skin(stream, node, vertex_count, max_bytes, max_records):
    cur = Cursor(payload(stream, node, max_bytes), node.payload_offset)
    bones, used_count, max_weights, _ = cur.unpack("4B")
    if vertex_count > max_records or bones > max_records:
        raise DffError(node.offset, "skin count exceeds configured limit")
    # Both librw and DragonFF distinguish the old layout by this byte.
    legacy = used_count == 0
    used = tuple(cur.take(used_count))
    indices = cur.array("4B", vertex_count)
    weights = cur.array("4f", vertex_count)
    matrices = []
    warnings = []
    for _ in range(bones):
        if legacy:
            marker, = cur.unpack("I")
            if marker != 0xDEADDEAD:
                warnings.append(f"legacy matrix marker {marker:#x} differs from 0xdeaddead")
        values = cur.unpack("16f")
        matrices.append(tuple(tuple(values[i:i + 4]) for i in range(0, 16, 4)))
    split = None
    if not legacy:
        # Some exporters omit the optional split trailer. Preserve its data.
        remaining = len(cur.data) - cur.pos
        if remaining:
            limit, meshes, rle = cur.unpack("3i")
            if min(limit, meshes, rle) < 0:
                raise DffError(node.offset, "negative skin split count")
            size = bones + 2 * (meshes + rle) if meshes else 0
            split = SkinSplit(limit, meshes, rle, cur.take(size))
    cur.finish()
    if len(set(used)) != len(used) or any(i >= bones for i in used):
        warnings.append("invalid or duplicate used-bone indices")
    invalid = nonfinite = negative = unnormalized = 0
    observed_max = 0
    for ids, ws in zip(indices, weights):
        observed_max = max(observed_max, sum(w != 0 for w in ws))
        if any(not isfinite(w) for w in ws):
            nonfinite += 1
            continue
        negative += any(w < 0 for w in ws)
        unnormalized += abs(sum(ws) - 1.0) > 1e-4
        invalid += any(i >= bones for i, w in zip(ids, ws) if w != 0)
    if invalid:
        warnings.append(f"{invalid} vertices have active bone indices out of range")
    if nonfinite:
        warnings.append(f"{nonfinite} vertices have non-finite weights")
    if negative:
        warnings.append(f"{negative} vertices have negative weights")
    if unnormalized:
        warnings.append(f"{unnormalized} vertices have weight sum outside 1 +/- 1e-4")
    if not legacy and observed_max > max_weights:
        warnings.append(f"observed {observed_max} influences exceeds declared {max_weights}")
    return Skin(bones, used, max_weights, legacy, indices, weights, tuple(matrices),
                split, tuple(warnings))
