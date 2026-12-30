"""Summaries and cross-checks across geometry, frame and plugin data."""

from collections import Counter
from dataclasses import dataclass

from .binmesh import BinMesh, read_binmesh
from .skin import Skin, read_skin
from .payload import DffError, children_of


@dataclass(frozen=True)
class VertexUsage:
    unique_positions: int | None
    repeated_positions: int | None
    referenced_vertices: int
    unused_vertices: int
    reused_vertices: int
    max_corner_uses: int


def vertex_usage(geometry):
    counts = Counter(i for t in geometry.triangles for i in t.vertices)
    points = geometry.morph_targets[0].vertices if geometry.morph_targets else None
    unique = len(set(points)) if points is not None else None
    return VertexUsage(unique, len(points) - unique if points is not None else None,
                       len(counts), geometry.vertex_count - len(counts),
                       sum(n > 1 for n in counts.values()), max(counts.values(), default=0))


@dataclass(frozen=True)
class GeometryRig:
    geometry_offset: int
    skin: Skin | None
    bin_mesh: BinMesh | None
    vertex_usage: VertexUsage
    bone_bindings: tuple["BoneBinding", ...]
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class BoneBinding:
    """Candidate link by HAnim ID and index; frame index is independent."""
    skin_index: int
    bone_id: int
    frame_index: int | None
    parent_frame: int | None
    name: str | None
    hanim_flags: int


def read_rig(stream, node, geometry, frame_lists, max_bytes, max_records):
    extensions = children_of(node, 3)
    if len(extensions) > 1:
        raise DffError(node.offset, "multiple geometry extensions")
    plugins = extensions[0] if extensions else None
    skins = children_of(plugins, 278) if plugins else ()
    meshes = children_of(plugins, 1294) if plugins else ()
    if len(skins) > 1 or len(meshes) > 1:
        raise DffError(node.offset, "duplicate Skin or Bin Mesh plugin")
    skin = read_skin(stream, skins[0], geometry.vertex_count, max_bytes, max_records) if skins else None
    mesh = read_binmesh(stream, meshes[0], geometry, max_bytes, max_records) if meshes else None
    warnings = []
    bindings = []
    if skin:
        nodes = [n for listing in frame_lists for f in listing.frames if f.hanim
                 for n in f.hanim.nodes]
        if not nodes:
            warnings.append("Skin present but no HAnim node table found")
        elif len(nodes) != skin.bone_count:
            warnings.append(f"HAnim node table entries {len(nodes)} differ from Skin bones {skin.bone_count}")
        ids = [f.hanim.bone_id for listing in frame_lists for f in listing.frames if f.hanim]
        id_set = set(ids)
        if len(id_set) != len(ids):
            warnings.append("duplicate frame HAnim bone IDs")
        if nodes and any(n.bone_id not in id_set for n in nodes):
            warnings.append("HAnim table references IDs absent from frames")
        if nodes and (len({n.index for n in nodes}) != len(nodes)
                      or any(n.index < 0 or n.index >= skin.bone_count for n in nodes)):
            warnings.append("HAnim table contains duplicate or out-of-range indices")
        frame_by_id = {f.hanim.bone_id: f for listing in frame_lists
                       for f in listing.frames if f.hanim}
        for n in sorted(nodes, key=lambda item: item.index):
            f = frame_by_id.get(n.bone_id)
            bindings.append(BoneBinding(n.index, n.bone_id, f.index if f else None,
                                        f.parent if f else None, f.name if f else None, n.flags))
    return GeometryRig(node.offset, skin, mesh, vertex_usage(geometry), tuple(bindings),
                       tuple(warnings))
