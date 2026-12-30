"""Combine rwcore structural inspection with DFF geometry readers."""

from dataclasses import dataclass
from pathlib import Path

from rwcore import inspect_stream
from .geometry import Geometry, read_geometry
from .frames import FrameList, read_frame_list
from .rigging import GeometryRig, read_rig
from .payload import DffError, children_of


@dataclass(frozen=True)
class DffReport:
    geometries: tuple[Geometry, ...]
    frame_lists: tuple[FrameList, ...] = ()
    geometry_rigs: tuple[GeometryRig, ...] = ()


def inspect_dff_stream(stream, *, max_bytes=128 * 1024 * 1024, max_records=2_000_000):
    """Inspect a seekable DFF stream and restore its original position."""
    if max_bytes < 1 or max_records < 1:
        raise ValueError("limits must be positive")
    position = stream.tell()
    try:
        roots = inspect_stream(stream)
        clumps = [root for root in roots if root.header.type_id == 16]
        if not clumps:
            raise DffError(position, "no Clump found")
        geometries = []
        frame_lists = []
        rigs = []
        for clump in clumps:
            local_frames = tuple(read_frame_list(stream, node, max_bytes, max_records)
                                 for node in children_of(clump, 14))
            frame_lists.extend(local_frames)
            for listing in children_of(clump, 26):
                for node in children_of(listing, 15):
                    geometry = read_geometry(stream, node, max_bytes=max_bytes,
                                             max_records=max_records)
                    geometries.append(geometry)
                    rigs.append(read_rig(stream, node, geometry, local_frames, max_bytes, max_records))
        if not geometries:
            raise DffError(position, "no Geometry in Clump Geometry List")
        return DffReport(tuple(geometries), tuple(frame_lists), tuple(rigs))
    finally:
        stream.seek(position)


def inspect_dff(path: str | Path, **limits) -> DffReport:
    """Open a DFF in binary read-only mode."""
    with Path(path).open("rb") as stream:
        return inspect_dff_stream(stream, **limits)
