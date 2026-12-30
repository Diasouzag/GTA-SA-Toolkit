"""Read the PC ANP3 subset of GTA SA IFP. No external dependencies."""
from dataclasses import dataclass
import struct


class IfpError(ValueError):
    pass


@dataclass(frozen=True)
class Key:
    ticks: int
    xyzw: tuple[float, ...]
    translation: tuple[float, ...] | None


@dataclass(frozen=True)
class Track:
    bone_id: int
    name: str
    keys: tuple[Key, ...]


@dataclass(frozen=True)
class Clip:
    name: str
    tracks: tuple[Track, ...]

    @property
    def duration_ticks(self):
        return max((track.keys[-1].ticks for track in self.tracks if track.keys), default=0)


def read_anp3(data):
    offset = 0

    def take(fmt):
        nonlocal offset
        size = struct.calcsize(fmt)
        if offset + size > len(data):
            raise IfpError(f"Truncated record at {offset}")
        values = struct.unpack_from(fmt, data, offset)
        offset += size
        return values

    def name(raw):
        return raw.split(b"\0", 1)[0].decode("ascii", errors="replace")

    tag, size, pack, count = take("<4sI24sI")
    if tag != b"ANP3" or size != len(data) - 8 or count > (len(data)-offset)//36:
        raise IfpError("Invalid ANP3 header")
    clips = []
    for _ in range(count):
        label, track_count, payload_bytes, _flags = take("<24sIII")
        if track_count > (len(data)-offset)//36:
            raise IfpError("Invalid track count")
        tracks = []
        measured = 0
        for _ in range(track_count):
            bone, kind, key_count, bone_id = take("<24sIIi")
            if kind not in (3, 4):
                raise IfpError(f"Unsupported ANP3 key type {kind}")
            stride = 16 if kind == 4 else 10
            if key_count > (len(data)-offset)//stride:
                raise IfpError("Invalid key count")
            keys = []
            for _ in range(key_count):
                x,y,z,w,t,*p = take("<8h" if kind == 4 else "<5h")
                if (keys and t < keys[-1].ticks) or not any((x,y,z,w)):
                    raise IfpError("Invalid ANP3 key")
                keys.append(Key(t, tuple(v/4096 for v in (x,y,z,w)),
                                tuple(v/1024 for v in p) if p else None))
            measured += key_count*stride
            tracks.append(Track(bone_id, name(bone), tuple(keys)))
        if measured != payload_bytes:
            raise IfpError(f"Key payload size mismatch in {name(label)}")
        clips.append(Clip(name(label), tuple(tracks)))
    if offset != len(data):
        raise IfpError("Unexpected trailing ANP3 data")
    return name(pack), tuple(clips)
