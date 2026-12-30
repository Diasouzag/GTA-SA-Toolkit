"""Frame List and HAnim payloads for conventional RenderWare DFFs."""

from dataclasses import dataclass

from .payload import Cursor, DffError, children_of, one_child, payload


@dataclass(frozen=True)
class HAnimNode:
    bone_id: int
    index: int
    flags: int


@dataclass(frozen=True)
class HAnim:
    version: int
    bone_id: int
    flags: int | None
    keyframe_size: int | None
    nodes: tuple[HAnimNode, ...]


@dataclass(frozen=True)
class Frame:
    index: int
    rotation: tuple[tuple[float, ...], ...]
    position: tuple[float, ...]
    parent: int
    flags: int
    name: str | None
    hanim: HAnim | None


@dataclass(frozen=True)
class FrameList:
    offset: int
    frames: tuple[Frame, ...]
    warnings: tuple[str, ...]


def read_hanim(stream, node, max_bytes, max_records):
    cur = Cursor(payload(stream, node, max_bytes), node.payload_offset)
    version, bone_id, count = cur.unpack("iiI")
    if version != 0x100:
        raise DffError(node.offset, f"unsupported HAnim version {version:#x}")
    if count > max_records:
        raise DffError(node.offset, "HAnim node count exceeds configured limit")
    flags = keyframe_size = None
    nodes = ()
    if count:
        flags, keyframe_size = cur.unpack("II")
        nodes = tuple(HAnimNode(*row) for row in cur.array("iiI", count))
    cur.finish()
    return HAnim(version, bone_id, flags, keyframe_size, nodes)


def read_frame_list(stream, node, max_bytes, max_records):
    header = one_child(node, 1)
    cur = Cursor(payload(stream, header, max_bytes), header.payload_offset)
    count, = cur.unpack("I")
    if count > max_records:
        raise DffError(header.offset, "frame count exceeds configured limit")
    records = cur.array("12fiI", count)
    cur.finish()
    extensions = children_of(node, 3)
    if len(extensions) != count:
        raise DffError(node.offset, "frame and extension counts disagree")
    frames = []
    warnings = []
    for i, (row, ext) in enumerate(zip(records, extensions)):
        rotation = tuple(tuple(row[j:j + 3]) for j in (0, 3, 6))
        parent, flags = row[12:]
        names = children_of(ext, 39056126)
        hanims = children_of(ext, 286)
        if len(names) > 1 or len(hanims) > 1:
            raise DffError(ext.offset, "duplicate frame name or HAnim plugin")
        name = (payload(stream, names[0], max_bytes).split(b"\0", 1)[0]
                .decode("utf-8", "surrogateescape")) if names else None
        hanim = read_hanim(stream, hanims[0], max_bytes, max_records) if hanims else None
        frames.append(Frame(i, rotation, tuple(row[9:12]), parent, flags, name, hanim))
        if parent < -1 or parent >= count or parent == i:
            warnings.append(f"frame {i}: invalid parent {parent}")
    # Linear traversal also catches cycles involving more than one frame.
    done = set()
    for start in range(count):
        chain = set()
        current = start
        while 0 <= current < count and current not in done:
            if current in chain:
                warnings.append(f"frame hierarchy cycle at {current}")
                break
            chain.add(current)
            current = frames[current].parent
        done.update(chain)
    return FrameList(node.offset, tuple(frames), tuple(warnings))
