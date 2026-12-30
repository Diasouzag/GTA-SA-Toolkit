"""Synthetic IMG archives with in-memory RenderWare entries."""

from io import BytesIO
import struct
import unittest

from img_inspector import (ImgError, identify_img, read_directory, read_entry,
                           read_renderware_entry, inspect_entry_dff, inspect_entry_txd)
from tests.test_dff_geometry import geometry
from tests.test_txd_inspector import dictionary, native


def archive(files, *, sectors=None):
    directory = bytearray(struct.pack("<4sI", b"VER2", len(files)))
    data = bytearray()
    for i, (name, payload) in enumerate(files):
        start = 2048 + len(data)
        length = max(1, (len(payload) + 2047) // 2048)
        sector = sectors[i] if sectors else start // 2048
        directory += struct.pack("<IHH24s", sector, length, 0, name.encode())
        data += payload.ljust(length * 2048, b"\0")
    return bytes(directory).ljust(2048, b"\0") + data


class ImgTests(unittest.TestCase):
    def test_identify_and_position(self):
        f = BytesIO(archive([("body.dff", geometry())]))
        f.seek(5)
        self.assertEqual(identify_img(f), 2)
        self.assertEqual(f.tell(), 5)
        self.assertIsNone(identify_img(BytesIO(b"old format")))

    def test_directory_offsets_and_search(self):
        f = BytesIO(archive([("Body.DFF", geometry()), ("body.txd", dictionary(native()))]))
        f.seek(7)
        d = read_directory(f)
        self.assertEqual(f.tell(), 7)
        self.assertEqual(d.find("body.dff")[0].offset, 2048)
        self.assertEqual(len(d.by_extension(".TXD")), 1)
        self.assertEqual(d.version, 2)
        self.assertFalse(d.warnings)

    def test_integration_and_padding(self):
        f = BytesIO(archive([("body.dff", geometry()), ("body.txd", dictionary(native()))]))
        d = read_directory(f)
        self.assertEqual(inspect_entry_dff(f, d.entries[0]).geometries[0].vertex_count, 3)
        self.assertEqual(inspect_entry_txd(f, d.entries[1]).textures[0].name, "body")
        self.assertEqual(read_renderware_entry(f, d.entries[0], 16), geometry())

    def test_read_entry_is_bounded_and_restores_position(self):
        f = BytesIO(archive([("body.dff", geometry())]))
        entry = read_directory(f).entries[0]
        f.seek(4)
        with self.assertRaises(ImgError):
            read_entry(f, entry, max_bytes=1)
        self.assertEqual(f.tell(), 4)
        self.assertEqual(len(read_entry(f, entry)), 2048)
        self.assertEqual(f.tell(), 4)

    def test_invalid_header_and_count(self):
        for data in (b"", b"VER1" + bytes(8), struct.pack("<4sI", b"VER2", 999)):
            with self.subTest(data=data), self.assertRaises(ImgError):
                read_directory(BytesIO(data))
        with self.assertRaises(ImgError):
            read_directory(BytesIO(archive([("a", b"x")])), max_entries=0)

    def test_entry_outside_archive_or_directory(self):
        for sector in (0, 100):
            with self.subTest(sector=sector), self.assertRaises(ImgError):
                read_directory(BytesIO(archive([("a", b"x")], sectors=[sector])))

    def test_duplicate_and_overlapping_entries(self):
        d = read_directory(BytesIO(archive([("a.dff", b"x"), ("A.DFF", b"y")], sectors=[1, 1])))
        self.assertEqual(len(d.find("a.dff")), 2)
        self.assertTrue(any("overlapping" in w for w in d.warnings))

    def test_invalid_root_and_truncated_entry(self):
        f = BytesIO(archive([("a.dff", b"not a chunk")]))
        entry = read_directory(f).entries[0]
        with self.assertRaises(ImgError):
            read_renderware_entry(f, entry, 16)
        f.truncate(2050)
        with self.assertRaises(ImgError):
            read_entry(f, entry)

    def test_nonzero_archive_size_is_reported(self):
        data = bytearray(archive([("a", b"x")]))
        struct.pack_into("<H", data, 8 + 6, 1)
        d = read_directory(BytesIO(data))
        self.assertTrue(d.warnings)
        self.assertEqual(d.entries[0].size, 2048)


if __name__ == "__main__":
    unittest.main()
