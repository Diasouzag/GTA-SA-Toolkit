import struct
import unittest
from unittest.mock import patch
from tools.build_player_rig import convert_geometry, skin_parts
from pedestrian_validator.player_profile import compare_player_profile

class PlayerProfileTests(unittest.TestCase):
    def test_geometry_axis_conversion(self):
        # One vertex, one normal, no faces or UVs.
        source=struct.pack("<4I4f2I6f",0x12,0,1,1,1,2,3,4,1,1,1,2,3,0,1,0)
        result=convert_geometry(source)
        values=struct.unpack("<4I4f2I6f",result)
        self.assertAlmostEqual(values[4],3-.87,places=5)
        self.assertAlmostEqual(values[5],-2-.05,places=5)
        self.assertEqual(values[6:8],(1,4))
        self.assertAlmostEqual(values[10],3-.87,places=5)
        self.assertEqual(values[13:16],(0,-1,0))

    def test_native_geometry_rejected(self):
        with self.assertRaises(ValueError):
            convert_geometry(struct.pack("<4I",0x1000000,0,0,0))

    def test_profile_detects_atomic_and_hanim_changes(self):
        with patch("pedestrian_validator.player_profile.player_signature",
                   side_effect=[{"atomic":(1,0,4,0),"nodes":[(0,0,0)]},
                                {"atomic":(0,0,5,0),"nodes":[(0,0,1)]}]):
            self.assertEqual(compare_player_profile("a","b"),["atomic","nodes"])

    def test_profile_equal(self):
        with patch("pedestrian_validator.player_profile.player_signature",
                   return_value={"atomic":(0,0,5,0)}):
            self.assertEqual(compare_player_profile("a","b"),[])

if __name__=="__main__":
    unittest.main()
