import struct
import unittest

from ifp_inspector import IfpError, read_anp3


def fixture():
    body = struct.pack("<24sI", b"ped", 1)
    body += struct.pack("<24sIII", b"walk", 2, 26, 1)
    body += struct.pack("<24sIIi8h", b"root", 4, 1, 0, 0,0,0,4096,60,1024,0,-1024)
    body += struct.pack("<24sIIi5h", b"knee",3,1,42,0,0,0,4096,30)
    return struct.pack("<4sI", b"ANP3",len(body))+body


class IfpTests(unittest.TestCase):
    def test_rot_and_translation(self):
        pack, (clip,) = read_anp3(fixture())
        self.assertEqual((pack,clip.name,clip.duration_ticks),("ped","walk",60))
        self.assertEqual(clip.tracks[0].keys[0].translation,(1.,0.,-1.))
        self.assertEqual(clip.tracks[1].bone_id,42)
        self.assertIsNone(clip.tracks[1].keys[0].translation)
        self.assertEqual(clip.tracks[1].keys[0].xyzw,(0.,0.,0.,1.))

    def test_truncation_and_wrong_kind(self):
        blob = fixture()
        with self.assertRaises(IfpError): read_anp3(blob[:-1])
        with self.assertRaises(IfpError): read_anp3(b"ANPK"+blob[4:])
