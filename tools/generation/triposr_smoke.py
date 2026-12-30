"""CPU-only smoke tests for the installed TripoSR environment."""
import importlib
import json
import os
from pathlib import Path
import sys
from types import ModuleType

import numpy as np
import torch
import trimesh
from omegaconf import OmegaConf

tool = (Path(os.environ.get("GTA_SA_TOOLKIT_LAB", Path.cwd())) / "Tools/TripoSR").resolve()
os.environ["HF_HOME"] = str(tool / "cache")
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

from offline_entry import marching_cubes

for name in ("cv2", "einops", "huggingface_hub", "imageio", "mcubes",
             "moderngl", "onnxruntime", "PIL", "rembg", "scipy", "tokenizers",
             "transformers", "xatlas"):
    importlib.import_module(name)

assert torch.version.cuda is None
assert (torch.tensor([[1, 2]]) @ torch.tensor([[3], [4]])).item() == 11
config = OmegaConf.load(tool / "weights/config.yaml")
OmegaConf.resolve(config)
assert config.backbone.in_channels == config.tokenizer.num_channels

backend = ModuleType("torchmcubes")
backend.marching_cubes = marching_cubes
sys.modules["torchmcubes"] = backend
sys.path.insert(0, str(tool / "source"))
from tsr.models.isosurface import MarchingCubeHelper

resolution = 33
coords = torch.linspace(0, 1, resolution)
grid = torch.stack(torch.meshgrid(coords, coords, coords, indexing="ij"), dim=-1)
center = torch.tensor([.30, .56, .70])
radii = torch.tensor([.14, .23, .10])
field = (((grid - center) / radii) ** 2).sum(dim=-1) - 1
verts, faces = MarchingCubeHelper(resolution)(field)
mesh = trimesh.Trimesh(vertices=verts.numpy(), faces=faces.numpy(), process=False)
expected_bounds = torch.stack((center - radii, center + radii)).numpy()
assert np.allclose(mesh.bounds, expected_bounds, atol=1 / resolution)
assert mesh.is_watertight and mesh.is_winding_consistent and mesh.euler_number == 2
assert len(mesh.split()) == 1 and (mesh.area_faces > 0).all()
assert mesh.volume > 0, f"Inward-facing mesh: signed volume {mesh.volume}"
print(json.dumps(dict(torch=torch.__version__, bounds=mesh.bounds.tolist(),
                      vertices=len(mesh.vertices), triangles=len(mesh.faces),
                      watertight=mesh.is_watertight, euler=mesh.euler_number,
                      signed_volume=float(mesh.volume)), indent=2))
