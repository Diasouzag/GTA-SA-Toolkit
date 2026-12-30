import io
import unittest
from txd_inspector.writer import encode_bc1,decode_bc1,write_txd,rgb565,unpack565
from txd_inspector import inspect_txd_stream

class WriterTests(unittest.TestCase):
    def test_solid_bc1(self):
        rgba=bytes((255,0,0,255))*16
        data=encode_bc1(rgba,4,4)
        self.assertEqual(len(data),8)
        self.assertEqual(decode_bc1(data,4,4),rgba)

    def test_partial_blocks(self):
        rgba=bytes((0,255,0,255))*15
        data=encode_bc1(rgba,3,5)
        self.assertEqual(len(data),16)
        self.assertEqual(decode_bc1(data,3,5),rgba)

    def test_reject_alpha_bc1(self):
        with self.assertRaises(ValueError):
            encode_bc1(bytes((0,0,0,0))*16,4,4)

    def test_native_metadata(self):
        pixels=bytes((32,64,96,255))*64
        for fmt,expected,size in [("BC1","DXT1",32),("BGRA32","A8R8G8B8",256)]:
            t=inspect_txd_stream(io.BytesIO(write_txd("test",8,8,pixels,fmt))).textures[0]
            self.assertEqual((t.name,t.platform,t.d3d_format),("test","D3D9",expected))
            self.assertEqual(t.mipmaps[0].size,size)
            self.assertFalse(t.alpha_flag)
            self.assertFalse(t.warnings)

    def test_single_flag_change(self):
        pixels=bytes((10,20,30,255))*16
        a=write_txd("test",4,4,pixels,"BGRA32",0,False)
        b=write_txd("test",4,4,pixels,"BGRA32",0,True)
        self.assertEqual(sum(x!=y for x,y in zip(a,b)),1)

    def test_invalid_size(self):
        with self.assertRaises(ValueError): write_txd("test",4,4,b"")
        with self.assertRaises(ValueError): decode_bc1(b"",4,4)

if __name__=="__main__": unittest.main()
