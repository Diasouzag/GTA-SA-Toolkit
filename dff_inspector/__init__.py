"""Read-only DFF geometry and material inspection."""

from .inspector import DffReport, inspect_dff, inspect_dff_stream
from .geometry import BoundingBox, Geometry, MorphTarget, Triangle
from .materials import Material, TextureReference
from .payload import DffError, UnsupportedGeometryError
from .frames import Frame, FrameList, HAnim, HAnimNode
from .skin import Skin, SkinSplit
from .binmesh import BinMesh, FaceComparison, MeshBatch
from .rigging import BoneBinding, GeometryRig, VertexUsage
from .transforms import affine, frame_world_matrices, identity_residual, multiply

__all__ = ["DffReport", "inspect_dff", "inspect_dff_stream", "BoundingBox",
           "Geometry", "MorphTarget", "Triangle", "Material", "TextureReference",
           "DffError", "UnsupportedGeometryError", "Frame", "FrameList", "HAnim",
           "HAnimNode", "Skin", "SkinSplit", "BinMesh", "MeshBatch", "GeometryRig", "VertexUsage",
           "BoneBinding", "FaceComparison", "affine", "frame_world_matrices", "identity_residual", "multiply"]
