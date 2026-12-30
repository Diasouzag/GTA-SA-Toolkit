"""Read bounded IMG VER2 entries without extracting or changing the archive."""

from dataclasses import dataclass
from io import BytesIO
import struct

SECTOR_SIZE = 2048
ENTRY = struct.Struct("<IHH24s")


class ImgError(ValueError):
    """Malformed or unsupported archive data."""


@dataclass(frozen=True)
class ImgEntry:
    index: int
    name: str
    sector_offset: int
    size_sectors: int
    archive_sectors: int

    @property
    def offset(self):
        return self.sector_offset * SECTOR_SIZE

    @property
    def size(self):
        return (self.archive_sectors or self.size_sectors) * SECTOR_SIZE


@dataclass(frozen=True)
class ImgDirectory:
    version: int
    file_size: int
    entries: tuple[ImgEntry, ...]
    warnings: tuple[str, ...]

    def find(self, name):
        """Return all exact case-insensitive matches, including duplicates."""
        key = name.casefold()
        return tuple(e for e in self.entries if e.name.casefold() == key)

    def by_extension(self, extension):
        suffix = "." + extension.lstrip(".").casefold()
        return tuple(e for e in self.entries if e.name.casefold().endswith(suffix))


def identify_img(stream):
    """Identify the embedded VER2 directory signature, restoring the position."""
    pos = stream.tell()
    try:
        stream.seek(0)
        magic = stream.read(4)
        return 2 if magic == b"VER2" else None
    finally:
        stream.seek(pos)


def read_directory(stream, *, max_entries=1_000_000):
    """Read and validate a VER2 directory. Legacy external DIR files are unsupported."""
    pos = stream.tell()
    try:
        stream.seek(0, 2)
        length = stream.tell()
        stream.seek(0)
        header = stream.read(8)
        if len(header) != 8 or header[:4] != b"VER2":
            raise ImgError("expected VER2 IMG; legacy DIR/IMG and other formats are unsupported")
        count, = struct.unpack_from("<I", header, 4)
        if count > max_entries or count > (length - 8) // ENTRY.size:
            raise ImgError("directory count exceeds configured limit or file bounds")
        directory_end = 8 + count * ENTRY.size
        entries, warnings = [], []
        for index in range(count):
            data = stream.read(ENTRY.size)
            if len(data) != ENTRY.size:
                raise ImgError(f"truncated directory entry {index}")
            sector, size, archive_size, raw = ENTRY.unpack(data)
            name = raw.split(b"\0", 1)[0].decode("ascii", "surrogateescape")
            entry = ImgEntry(index, name, sector, size, archive_size)
            if not name or entry.size == 0:
                raise ImgError(f"entry {index}: empty name or size")
            if entry.offset < directory_end or entry.offset + entry.size > length:
                raise ImgError(f"entry {index} ({name}): range outside data area")
            if archive_size:
                warnings.append(f"entry {index}: nonzero archive size; using it as physical size")
            entries.append(entry)
        previous_end = directory_end
        for entry in sorted(entries, key=lambda e: e.offset):
            if entry.offset < previous_end:
                warnings.append(f"entry {entry.index}: overlapping data range")
            previous_end = max(previous_end, entry.offset + entry.size)
        return ImgDirectory(2, length, tuple(entries), tuple(warnings))
    finally:
        stream.seek(pos)


def read_entry(stream, entry, *, max_bytes=128 * 1024 * 1024):
    """Read one sector-padded entry into memory and restore the stream position."""
    if entry.size <= 0 or entry.size > max_bytes or entry.offset < 0:
        raise ImgError("entry size or offset exceeds configured limits")
    pos = stream.tell()
    try:
        stream.seek(entry.offset)
        data = stream.read(entry.size)
        if len(data) != entry.size:
            raise ImgError(f"truncated entry {entry.name}")
        return data
    finally:
        stream.seek(pos)


def read_renderware_entry(stream, entry, expected_type, **limits):
    """Return the first complete RW root chunk, excluding IMG sector padding."""
    data = read_entry(stream, entry, **limits)
    if len(data) < 12:
        raise ImgError(f"{entry.name}: truncated RenderWare header")
    kind, size, _ = struct.unpack_from("<III", data)
    if kind != expected_type or size > len(data) - 12:
        raise ImgError(f"{entry.name}: invalid RenderWare root or size")
    return data[:12 + size]


def inspect_entry_dff(stream, entry):
    from dff_inspector import inspect_dff_stream
    return inspect_dff_stream(BytesIO(read_renderware_entry(stream, entry, 16)))


def inspect_entry_txd(stream, entry):
    from txd_inspector import inspect_txd_stream
    return inspect_txd_stream(BytesIO(read_renderware_entry(stream, entry, 22)))
