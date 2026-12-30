"""Check that importing an already normalized GLB does not rotate it twice."""
import json
import math
from pathlib import Path
import sys

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from postprocess_object import bounds, source_mesh

glb = Path(sys.argv[sys.argv.index("--")+1])
bpy.ops.wm.read_factory_settings(use_empty=True)
obj, corrected, _ = source_mesh(glb, "triposr-raw", 1.2)
lo, hi = bounds(obj)
assert not corrected
assert math.isclose(float(hi[2]-lo[2]),1.2,abs_tol=1e-6)
assert np.allclose((lo+hi)[:2],0,atol=1e-6) and abs(lo[2]) < 1e-6
print(json.dumps(dict(double_conversion_prevented=not corrected, bounds=[lo.tolist(),hi.tolist()])))
