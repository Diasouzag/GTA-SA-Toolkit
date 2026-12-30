"""Bounded structural traversal without interpreting asset payloads."""

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import BinaryIO

from .chunks import CHUNK_NAMES, CONTAINERS
from .headers import HEADER_SIZE, ChunkHeader, read_header


class ParseError(ValueError):
    """A malformed stream, with the absolute byte offset of the problem."""

    def __init__(self, offset: int, reason: str):
        self.offset = offset
        self.reason = reason
        super().__init__(f"offset 0x{offset:X}: {reason}")


@dataclass(frozen=True)
class ChunkNode:
    header: ChunkHeader
    offset: int
    children: tuple["ChunkNode", ...] = ()

    @property
    def name(self) -> str:
        return CHUNK_NAMES.get(self.header.type_id, "Unknown")

    @property
    def known(self) -> bool:
        return self.header.type_id in CHUNK_NAMES

    @property
    def payload_offset(self) -> int:
        return self.offset + HEADER_SIZE

    @property
    def end_offset(self) -> int:
        return self.payload_offset + self.header.size

    @property
    def is_container(self) -> bool:
        return self.header.type_id in CONTAINERS


def inspect_stream(stream: BinaryIO, *, max_depth: int = 64,
                   max_chunks: int = 100_000) -> tuple[ChunkNode, ...]:
    """Inspect a seekable binary stream from its current position to EOF.

    Offsets are absolute within the stream. Restore the initial position even on error.
    Payloads are skipped by seeking, so large raster data is never allocated.
    """
    if max_depth < 1 or max_chunks < 1:
        raise ValueError("max_depth and max_chunks must be positive")
    start = stream.tell()
    count = 0
    try:
        stream.seek(0, 2)
        end = stream.tell()
        if start >= end:
            raise ParseError(start, "empty input")

        def read_range(begin: int, limit: int, depth: int) -> tuple[ChunkNode, ...]:
            nonlocal count
            if depth > max_depth:
                raise ParseError(begin, "maximum chunk depth exceeded")
            nodes = []
            pos = begin
            while pos < limit:
                if limit - pos < HEADER_SIZE:
                    raise ParseError(pos, "truncated chunk header")
                count += 1
                if count > max_chunks:
                    raise ParseError(pos, "maximum chunk count exceeded")
                stream.seek(pos)
                try:
                    header = read_header(stream)
                except EOFError as exc:
                    raise ParseError(pos, "truncated chunk header") from exc
                payload = pos + HEADER_SIZE
                next_pos = payload + header.size
                if next_pos > limit:
                    raise ParseError(pos, "chunk payload exceeds parent boundary")
                children = ()
                if header.type_id in CONTAINERS and header.size:
                    children = read_range(payload, next_pos, depth + 1)
                nodes.append(ChunkNode(header, pos, children))
                pos = next_pos
            return tuple(nodes)

        return read_range(start, end, 1)
    finally:
        stream.seek(start)


def inspect_bytes(data: bytes, **limits: int) -> tuple[ChunkNode, ...]:
    """Inspect synthetic or in-memory data."""
    return inspect_stream(BytesIO(data), **limits)


def inspect_file(path: str | Path, **limits: int) -> tuple[ChunkNode, ...]:
    """Open an asset in binary read-only mode and return its structural tree."""
    with Path(path).open("rb") as stream:
        return inspect_stream(stream, **limits)
