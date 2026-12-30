"""Synthetic DFF geometry and material tests, with no external assets."""

from io import BytesIO
import struct
import unittest

from dff_inspector import DffError, UnsupportedGeometryError, inspect_dff_stream


def chunk(kind, data=b"", stamp=0x1803FFFF):
    return struct.pack("<III", kind, len(data), stamp) + data


def material(name="body"):
    props = struct.pack("<I4BII3f", 0, 10, 20, 30, 255, 0, 1, 1.0, 0.5, 0.75)
    texture = chunk(6, chunk(1, struct.pack("<BBH", 1, 2, 0))
                    + chunk(2, name.encode() + b"\0") + chunk(2, b"\0") + chunk(3))
    return chunk(7, chunk(1, props) + texture + chunk(3))


def geometry(*, flags=0x14, triangle=(1, 0, 0, 2), targets=1, shared=False):
    data = struct.pack("<4I", flags, 1, 3, targets)
    if flags & 8:
        data += bytes(12)
    uv_count = (flags >> 16) & 255 or (2 if flags & 0x80 else 1 if flags & 4 else 0)
    for _ in range(uv_count):
        data += struct.pack("<6f", 0, 0, 1, 0, 0, 1)
    data += struct.pack("<4H", *triangle)
    for i in range(targets):
        data += struct.pack("<4f2I", 0, 0, 0, 3, 1, 1)
        data += struct.pack("<9f", -1, 0, i, 2, 0, i, 0, 3, i)
        data += struct.pack("<9f", 0, 0, 1, 0, 0, 1, 0, 0, 1)
    slots = struct.pack("<I", 2 if shared else 1) + struct.pack("<i", -1)
    if shared:
        slots += struct.pack("<i", 0)
    mats = chunk(8, chunk(1, slots) + material())
    geo = chunk(15, chunk(1, data) + mats + chunk(3))
    return chunk(16, chunk(26, chunk(1, struct.pack("<I", 1)) + geo))


class GeometryTests(unittest.TestCase):
    def read(self, data):
        return inspect_dff_stream(BytesIO(data)).geometries[0]

    def test_geometry_and_bounds(self):
        g = self.read(geometry())
        self.assertEqual((g.flags, g.vertex_count, g.triangle_count, g.morph_target_count),
                         (0x14, 3, 1, 1))
        self.assertEqual(g.triangles[0].vertices, (0, 1, 2))
        self.assertEqual(g.triangles[0].material_index, 0)
        self.assertEqual(g.uv_layers[0][2], (0.0, 1.0))
        self.assertEqual(g.morph_targets[0].normals[0], (0.0, 0.0, 1.0))
        self.assertEqual(g.bounding_box.minimum, (-1.0, 0.0, 0.0))
        self.assertEqual(g.bounding_box.dimensions, (3.0, 3.0, 0.0))

    def test_material_and_texture(self):
        m = self.read(geometry()).materials[0]
        self.assertEqual(m.color, (10, 20, 30, 255))
        self.assertEqual(m.surface_properties, (1.0, 0.5, 0.75))
        self.assertEqual((m.texture.name, m.texture.mask), ("body", ""))

    def test_shared_material_and_multiple_targets(self):
        g = self.read(geometry(targets=2, shared=True, triangle=(1, 0, 1, 2)))
        self.assertIs(g.materials[0], g.materials[1])
        self.assertEqual(g.triangles[0].material_index, 1)
        self.assertEqual(g.bounding_box.maximum, (2.0, 3.0, 1.0))

    def test_multiple_uv_layers(self):
        g = self.read(geometry(flags=0x20080))
        self.assertEqual(len(g.uv_layers), 2)

    def test_invalid_vertex_and_material_indices(self):
        for tri in ((1, 0, 0, 3), (1, 0, 1, 2)):
            with self.subTest(tri=tri), self.assertRaises(DffError):
                self.read(geometry(triangle=tri))

    def test_native_geometry_rejected(self):
        with self.assertRaises(UnsupportedGeometryError):
            self.read(geometry(flags=0x01000000))

    def test_truncated_geometry_payload(self):
        geo = chunk(15, chunk(1, struct.pack("<4I", 4, 1, 3, 1))
                    + chunk(8, chunk(1, struct.pack("<I", 0))))
        with self.assertRaisesRegex(DffError, "truncated"):
            self.read(chunk(16, chunk(26, geo)))

    def test_stream_position_restored(self):
        stream = BytesIO(b"prefix" + geometry())
        stream.seek(6)
        inspect_dff_stream(stream)
        self.assertEqual(stream.tell(), 6)


if __name__ == "__main__":
    unittest.main()
