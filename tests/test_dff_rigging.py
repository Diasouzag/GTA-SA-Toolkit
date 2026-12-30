"""Synthetic tests for frames, HAnim, Skin and Bin Mesh."""

from io import BytesIO
import struct
import unittest

from dff_inspector import DffError, frame_world_matrices, inspect_dff_stream
from tests.test_dff_geometry import chunk, material


def hanim(bone_id, nodes=()):
    data = struct.pack("<iiI", 0x100, bone_id, len(nodes))
    if nodes:
        data += struct.pack("<II", 0, 36)
        data += b"".join(struct.pack("<iiI", *n) for n in nodes)
    return chunk(286, data)


def frames(parents=(-1, 0)):
    records = b"".join(struct.pack("<12fiI", 1, 0, 0, 0, 1, 0, 0, 0, 1,
                                   i, 0, 0, parent, 0)
                       for i, parent in enumerate(parents))
    extensions = []
    for i in range(len(parents)):
        nodes = ((10, 0, 0), (20, 1, 0)) if i == 0 else ()
        extensions.append(chunk(3, hanim(10 + 10 * i, nodes)
                                + chunk(39056126, f"bone{i}".encode())))
    return chunk(14, chunk(1, struct.pack("<I", len(parents)) + records) + b"".join(extensions))


def skin(legacy=False, weights=None):
    weights = weights or ((1, 0, 0, 0), (0.5, 0.5, 0, 0), (0, 1, 0, 0))
    data = struct.pack("<4B", 2, 0 if legacy else 2, 0 if legacy else 2, 0)
    if not legacy:
        data += bytes((0, 1))
    data += bytes((0, 0, 0, 0, 0, 1, 0, 0, 1, 0, 0, 0))
    data += b"".join(struct.pack("<4f", *w) for w in weights)
    for _ in range(2):
        if legacy:
            data += struct.pack("<I", 0xDEADDEAD)
        data += struct.pack("<16f", *[int(i % 5 == 0) for i in range(16)])
    if not legacy:
        data += struct.pack("<3i", 0, 0, 0)
    return chunk(278, data)


def mesh(flags=0, indices=(0, 1, 2), material_index=0, total=None):
    data = struct.pack("<3I", flags, 1, len(indices) if total is None else total)
    data += struct.pack("<Ii", len(indices), material_index)
    data += b"".join(struct.pack("<I", i) for i in indices)
    return chunk(1294, data)


def fixture(plugins=b"", frame_list=None):
    data = struct.pack("<4I", 0x12, 1, 3, 1)
    data += struct.pack("<4H", 1, 0, 0, 2)
    data += struct.pack("<4f2I", 0, 0, 0, 2, 1, 1)
    data += struct.pack("<9f", 0, 0, 0, 1, 0, 0, 0, 1, 0)
    data += struct.pack("<9f", 0, 0, 1, 0, 0, 1, 0, 0, 1)
    geo = chunk(15, chunk(1, data) + chunk(8, chunk(1, struct.pack("<Ii", 1, -1))
                                          + material()) + chunk(3, plugins))
    return chunk(16, (frame_list or b"") + chunk(26, chunk(1, struct.pack("<I", 1)) + geo))


class RiggingTests(unittest.TestCase):
    def report(self, data):
        return inspect_dff_stream(BytesIO(data))

    def test_frame_hierarchy_and_names(self):
        listing = self.report(fixture(frame_list=frames())).frame_lists[0]
        self.assertEqual([f.parent for f in listing.frames], [-1, 0])
        self.assertEqual(listing.frames[1].name, "bone1")
        self.assertEqual(listing.frames[1].position, (1, 0, 0))
        self.assertEqual(listing.frames[0].rotation[1], (0, 1, 0))
        self.assertFalse(listing.warnings)

    def test_hanim_table(self):
        h = self.report(fixture(frame_list=frames())).frame_lists[0].frames[0].hanim
        self.assertEqual([(n.bone_id, n.index) for n in h.nodes], [(10, 0), (20, 1)])
        self.assertEqual(h.keyframe_size, 36)

    def test_invalid_parent_and_cycle(self):
        listing = self.report(fixture(frame_list=frames((1, 0, 99)))).frame_lists[0]
        self.assertTrue(any("cycle" in w for w in listing.warnings))
        self.assertTrue(any("invalid parent" in w for w in listing.warnings))
        with self.assertRaisesRegex(DffError, "cyclic"):
            frame_world_matrices(listing)

    def test_world_transform_composition(self):
        listing = self.report(fixture(frame_list=frames())).frame_lists[0]
        world = frame_world_matrices(listing)
        self.assertEqual(world[1][3][:3], (1, 0, 0))

    def test_modern_skin_and_binding(self):
        rig = self.report(fixture(skin() + mesh(), frames())).geometry_rigs[0]
        self.assertEqual(rig.skin.influences(1), ((0, 0.5), (1, 0.5)))
        self.assertEqual(rig.skin.inverse_matrices[0][3][3], 1)
        self.assertEqual(rig.skin.used_bones, (0, 1))
        self.assertFalse(rig.warnings or rig.skin.warnings)
        self.assertEqual(rig.skin.split.mesh_count, 0)
        self.assertEqual([(b.skin_index, b.bone_id, b.frame_index, b.parent_frame)
                          for b in rig.bone_bindings], [(0, 10, 0, -1), (1, 20, 1, 0)])

    def test_binding_uses_id_not_frame_index(self):
        # Insert a non-bone frame before the two bones.
        records = b"".join(struct.pack("<12fiI", 1, 0, 0, 0, 1, 0, 0, 0, 1,
                                       0, 0, 0, p, 0) for p in (-1, 0, 1))
        listing = chunk(14, chunk(1, struct.pack("<I", 3) + records) + chunk(3)
                        + chunk(3, hanim(10, ((20, 1, 0), (10, 0, 0))))
                        + chunk(3, hanim(20)))
        rig = self.report(fixture(skin(), listing)).geometry_rigs[0]
        self.assertEqual([(b.skin_index, b.frame_index) for b in rig.bone_bindings], [(0, 1), (1, 2)])

    def test_legacy_skin(self):
        s = self.report(fixture(skin(True))).geometry_rigs[0].skin
        self.assertTrue(s.legacy)
        self.assertEqual(len(s.inverse_matrices), 2)

    def test_skin_bad_weights(self):
        s = self.report(fixture(skin(weights=((0, 0, 0, 0),) * 3))).geometry_rigs[0].skin
        self.assertTrue(any("weight sum" in w for w in s.warnings))

    def test_binmesh_and_usage(self):
        rig = self.report(fixture(mesh())).geometry_rigs[0]
        self.assertEqual(list(rig.bin_mesh.triangles(rig.bin_mesh.batches[0])), [(0, 1, 2)])
        self.assertFalse(rig.bin_mesh.warnings)
        self.assertEqual(rig.vertex_usage.referenced_vertices, 3)
        self.assertEqual(rig.vertex_usage.max_corner_uses, 1)
        self.assertEqual(rig.bin_mesh.comparison.matching_material, 1)

    def test_binmesh_material_disagreement_is_separate_from_topology(self):
        m = self.report(fixture(mesh(material_index=1))).geometry_rigs[0].bin_mesh
        self.assertEqual(m.comparison.matching_topology, 1)
        self.assertEqual(m.comparison.different_material, 1)
        self.assertEqual(m.comparison.missing_topology, 0)

    def test_strip_degenerates_and_material_warning(self):
        m = self.report(fixture(mesh(1, (0, 1, 2, 2), 4))).geometry_rigs[0].bin_mesh
        self.assertEqual(list(m.triangles(m.batches[0])), [(0, 1, 2)])
        self.assertTrue(any("material" in w for w in m.warnings))

    def test_binmesh_wrong_total(self):
        with self.assertRaisesRegex(DffError, "exceed"):
            self.report(fixture(mesh(total=2)))

    def test_truncated_skin_and_hanim(self):
        with self.assertRaisesRegex(DffError, "truncated"):
            self.report(fixture(chunk(278, b"\x02\x02")))
        bad_frames = chunk(14, chunk(1, struct.pack("<I", 1))
                           + chunk(3, chunk(286, b"")))
        with self.assertRaisesRegex(DffError, "truncated"):
            self.report(fixture(frame_list=bad_frames))


if __name__ == "__main__":
    unittest.main()
