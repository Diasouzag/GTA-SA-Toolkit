"""Unit tests using in-memory, synthetic RenderWare streams only."""

from io import BytesIO
import struct
import unittest

from rwcore import ParseError, decode_version, inspect_bytes, inspect_stream, read_header


def chunk(type_id, payload=b"", stamp=0x1803FFFF):
    return struct.pack("<III", type_id, len(payload), stamp) + payload


class HeaderTests(unittest.TestCase):
    def test_header_and_version(self):
        header = read_header(BytesIO(chunk(16, b"abc")))
        self.assertEqual((header.type_id, header.size), (16, 3))
        self.assertEqual(header.version, 0x36003)

    def test_legacy_version(self):
        self.assertEqual(decode_version(0x310), 0x31000)

    def test_invalid_stamp(self):
        with self.assertRaises(ValueError):
            decode_version(-1)

    def test_incomplete_header(self):
        with self.assertRaises(EOFError):
            read_header(BytesIO(b"short"))


class TreeTests(unittest.TestCase):
    def test_nested_tree_and_offsets(self):
        data = chunk(16, chunk(1, b"abcd") + chunk(3, chunk(278, b"xyz")))
        root, = inspect_bytes(data)
        self.assertEqual((root.name, root.offset, root.end_offset), ("Clump", 0, len(data)))
        self.assertEqual([n.name for n in root.children], ["Struct", "Extension"])
        skin = root.children[1].children[0]
        self.assertEqual((skin.name, skin.offset, skin.payload_offset), ("Skin PLG", 40, 52))

    def test_unknown_and_struct_are_opaque(self):
        payload = chunk(16)
        nodes = inspect_bytes(chunk(999999, payload) + chunk(1, payload))
        self.assertFalse(nodes[0].known)
        self.assertEqual(nodes[0].children, ())
        self.assertEqual(nodes[1].children, ())

    def test_truncated_payload(self):
        with self.assertRaisesRegex(ParseError, "parent boundary"):
            inspect_bytes(chunk(1, b"abcd")[:-1])

    def test_truncated_nested_header(self):
        with self.assertRaisesRegex(ParseError, "truncated chunk header"):
            inspect_bytes(chunk(16, b"abc"))

    def test_child_cannot_cross_parent(self):
        malformed = struct.pack("<III", 1, 50, 0) + b"x"
        with self.assertRaisesRegex(ParseError, "parent boundary"):
            inspect_bytes(chunk(16, malformed) + chunk(1, b"x" * 60))

    def test_limits(self):
        data = chunk(16, chunk(3, chunk(278)))
        with self.assertRaisesRegex(ParseError, "depth"):
            inspect_bytes(data, max_depth=2)
        with self.assertRaisesRegex(ParseError, "count"):
            inspect_bytes(data, max_chunks=2)

    def test_stream_position_restored(self):
        stream = BytesIO(b"prefix" + chunk(16, b"bad"))
        stream.seek(6)
        with self.assertRaises(ParseError):
            inspect_stream(stream)
        self.assertEqual(stream.tell(), 6)

    def test_empty_input(self):
        with self.assertRaisesRegex(ParseError, "empty input"):
            inspect_bytes(b"")


if __name__ == "__main__":
    unittest.main()
