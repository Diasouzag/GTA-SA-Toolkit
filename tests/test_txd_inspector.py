"""Synthetic texture dictionaries. No game data or image files are used."""

from io import BytesIO
import struct
import unittest

from dff_inspector import inspect_dff_stream
from tests.test_dff_geometry import chunk, geometry
from txd_inspector import (TxdError, compare_dff_textures, inspect_dxt1_transparency,
                           inspect_txd_stream)


def native(name="body", mask="", platform=9, code=0x31545844, width=4, height=4,
           depth=16, raster=0x100, prop=8, levels=(bytes(8),), palette=b""):
    data = struct.pack("<I2BH32s32sIIHHBBBB", platform, 1, 17, 0, name.encode(),
                       mask.encode(), raster, code, width, height, depth, len(levels), 4, prop)
    data += palette
    for level in levels:
        data += struct.pack("<I", len(level)) + level
    return chunk(21, chunk(1, data) + chunk(3))


def dictionary(*textures, count=None):
    return chunk(22, chunk(1, struct.pack("<HH", len(textures) if count is None else count, 2))
                 + b"".join(textures) + chunk(3))


class TxdTests(unittest.TestCase):
    def read(self, data):
        return inspect_txd_stream(BytesIO(data))

    def test_dictionary_and_native_metadata(self):
        d = self.read(dictionary(native(mask="opacity")))
        t = d.textures[0]
        self.assertEqual((d.declared_count, d.device_id), (1, 2))
        self.assertEqual((t.name, t.mask, t.platform), ("body", "opacity", "D3D9"))
        self.assertEqual((t.d3d_format, t.raster_format, t.compression), ("DXT1", "1555", "DXT1"))
        self.assertEqual((t.width, t.height, t.depth), (4, 4, 16))
        self.assertFalse(t.alpha_flag or t.warnings or d.warnings)
        self.assertEqual(t.mipmaps[0].expected_size, 8)

    def test_mipmap_sizes_and_offsets(self):
        t = self.read(dictionary(native(width=8, height=4, levels=(bytes(16), bytes(8), bytes(8))))).textures[0]
        self.assertEqual([(m.width, m.height, m.size) for m in t.mipmaps],
                         [(8, 4, 16), (4, 2, 8), (2, 1, 8)])
        self.assertEqual(t.mipmaps[1].offset - t.mipmaps[0].offset, 20)

    def test_dxt5_and_alpha(self):
        t = self.read(dictionary(native(code=0x35545844, prop=9, levels=(bytes(16),)))).textures[0]
        self.assertEqual(t.compression, "DXT5")
        self.assertTrue(t.alpha_flag and t.compressed)

    def test_d3d8(self):
        t = self.read(dictionary(native(platform=8, code=1, prop=1))).textures[0]
        self.assertEqual((t.platform, t.compression, t.alpha_flag), ("D3D8", "DXT1", True))

    def test_uncompressed_and_palette(self):
        t = self.read(dictionary(native(code=21, depth=32, prop=1, levels=(bytes(64),)))).textures[0]
        self.assertEqual(t.d3d_format, "A8R8G8B8")
        self.assertIsNone(t.compression)
        p = self.read(dictionary(native(code=41, depth=8, raster=0x2100, prop=0,
                                        palette=bytes(1024), levels=(bytes(16),)))).textures[0]
        self.assertEqual(p.palette_size, 1024)
        p4 = self.read(dictionary(native(code=41, depth=4, raster=0x4100, prop=0,
                                         palette=bytes(128), levels=(bytes(8),)))).textures[0]
        self.assertEqual(p4.palette_size, 128)

    def test_invalid_dimensions_and_platform(self):
        for data in (native(width=0), native(platform=7), native(prop=10)):
            with self.subTest(data=data[:16]), self.assertRaises(TxdError):
                self.read(dictionary(data))

    def test_truncated_mip_and_trailing_data(self):
        data = bytearray(dictionary(native()))
        # Change the mip length while keeping all enclosing chunks intact.
        struct.pack_into("<I", data, 28 + 12 + 12 + 88, 999)
        with self.assertRaisesRegex(TxdError, "boundary"):
            self.read(bytes(data))

    def test_count_and_size_warnings(self):
        d = self.read(dictionary(native(levels=(bytes(7),)), count=2))
        self.assertTrue(d.warnings and d.textures[0].warnings)

    def test_match_and_ambiguity(self):
        dff = inspect_dff_stream(BytesIO(geometry()))
        d = self.read(dictionary(native("BODY"), native("body"), native("other")))
        match = compare_dff_textures(dff, d)[0]
        self.assertEqual((match.status, match.texture_indices), ("ambiguous", (0, 1)))
        self.assertEqual(compare_dff_textures(dff, self.read(dictionary(native("other"))))[0].status,
                         "missing")

    def test_dxt1_transparency_and_edge_clipping(self):
        # All selectors are transparent in a three-color block, but only 3x2 texels exist.
        block = struct.pack("<HHI", 0, 1, 0xFFFFFFFF)
        stream = BytesIO(dictionary(native(width=3, height=2, levels=(block,))))
        mip = inspect_txd_stream(stream).textures[0].mipmaps[0]
        result = inspect_dxt1_transparency(stream, mip)
        self.assertEqual((result.blocks, result.three_color_blocks, result.transparent_texels), (1, 1, 6))
        self.assertEqual(stream.tell(), 0)

    def test_stream_position_restored_on_error(self):
        stream = BytesIO(b"prefix" + dictionary(native(platform=7)))
        stream.seek(6)
        with self.assertRaises(TxdError):
            inspect_txd_stream(stream)
        self.assertEqual(stream.tell(), 6)


if __name__ == "__main__":
    unittest.main()
