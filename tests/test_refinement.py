import unittest,math
from dff_inspector.refinement import normalize,region,rotate_foot,transfer
class RefinementTests(unittest.TestCase):
 def test_normalize_top_four(self):
  w=normalize({i:i+1 for i in range(6)})
  self.assertEqual(len(w),4); self.assertAlmostEqual(sum(w.values()),1)
 def test_rotation_normal(self):
  p,n=rotate_foot((1,1,0),(0,1,0),(0,0),math.pi/2)
  self.assertAlmostEqual(p[2],1); self.assertAlmostEqual(n[2],1)
 def test_region_guard(self):
  result=transfer([(0,0,0)],[{0:1}],[(0,0,0)],[{1:1}],{0:41,1:51},{0:41,1:51})
  self.assertEqual(result,[{0:1}])
 def test_transfer_normalized(self):
  result=transfer([(0,0,0)],[{0:1}],[(0,0,0)],[{1:1}],{0:1,1:2},{0:1,1:2})
  self.assertAlmostEqual(sum(result[0].values()),1)
  self.assertAlmostEqual(result[0][1],.55)
if __name__=="__main__": unittest.main()
