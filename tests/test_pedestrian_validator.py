"""Synthetic validation tests, independent of game files."""

from dataclasses import replace
from io import BytesIO
import unittest
from unittest.mock import patch

from dff_inspector import inspect_dff_stream, Triangle
from pedestrian_validator import make_baseline, validate_paths, validate_reports
from pedestrian_validator.validator import topology
from txd_inspector import inspect_txd_stream, UnsupportedTxdError
from tests.test_dff_rigging import fixture, frames, skin, mesh
from tests.test_txd_inspector import dictionary, native


class ValidatorTests(unittest.TestCase):
    def setUp(self):
        self.dff = inspect_dff_stream(BytesIO(fixture(skin() + mesh(), frames())))
        self.txd = inspect_txd_stream(BytesIO(dictionary(native("body"))))

    def test_valid_and_matching(self):
        report = validate_reports(self.dff, self.txd, make_baseline([self.dff]))
        self.assertTrue(report.structurally_valid and report.complete)
        self.assertFalse(any(f.category in ("structural_error", "sample_difference") for f in report.findings))

    def test_missing_texture_is_warning(self):
        txd = inspect_txd_stream(BytesIO(dictionary(native("other"))))
        report = validate_reports(self.dff, txd)
        self.assertTrue(report.structurally_valid)
        self.assertTrue(any(f.code == "texture_match" for f in report.findings))

    def test_no_txd_is_incomplete(self):
        self.assertFalse(validate_reports(self.dff).complete)

    def test_sample_difference_is_not_a_limit(self):
        geo = replace(self.dff.geometries[0], triangle_count=100000)
        changed = replace(self.dff, geometries=(geo,))
        report = validate_reports(changed, self.txd, make_baseline([self.dff]))
        self.assertTrue(report.structurally_valid)
        self.assertTrue(any(f.category == "sample_difference" and f.code == "triangles" for f in report.findings))

    def test_topology_detects_duplicate_and_degenerate(self):
        geo = replace(self.dff.geometries[0], triangles=(Triangle((0, 1, 2), 0),
                      Triangle((2, 1, 0), 0), Triangle((0, 0, 1), 0)))
        t = topology(geo)
        self.assertEqual((t["duplicate_faces"], t["degenerate_faces"]), (1, 1))

    def test_frame_errors(self):
        bad = inspect_dff_stream(BytesIO(fixture(skin(), frames((1, 0)))))
        report = validate_reports(bad, self.txd)
        self.assertFalse(report.structurally_valid or report.complete)

    def test_matrix_and_weight_warnings(self):
        bad = inspect_dff_stream(BytesIO(fixture(skin(weights=((0, 0, 0, 0),) * 3), frames())))
        report = validate_reports(bad, self.txd)
        self.assertTrue(any(f.code == "skin" and f.category == "warning" for f in report.findings))

    def test_read_error_and_unsupported_are_distinct(self):
        with patch("pedestrian_validator.validator.inspect_dff", side_effect=ValueError("truncated")):
            self.assertFalse(validate_paths("unused").structurally_valid)
        with patch("pedestrian_validator.validator.inspect_dff", side_effect=OSError("unavailable")):
            result = validate_paths("unused")
            self.assertTrue(result.structurally_valid)
            self.assertFalse(result.complete)
        with patch("pedestrian_validator.validator.inspect_dff", return_value=self.dff), \
             patch("pedestrian_validator.validator.inspect_txd", side_effect=UnsupportedTxdError(0, "unsupported")):
            self.assertFalse(validate_paths("unused", "unused").complete)

    def test_empty_baseline_rejected(self):
        with self.assertRaises(ValueError):
            make_baseline([])

    def test_texture_baseline_is_observational(self):
        baseline = make_baseline([self.dff], [self.txd])
        other = inspect_txd_stream(BytesIO(dictionary(native("body", width=8, levels=(bytes(16),)))))
        result = validate_reports(self.dff, other, baseline)
        self.assertTrue(result.structurally_valid)
        self.assertTrue(any(f.category == "sample_difference" and f.code == "texture_dimensions"
                            for f in result.findings))
        with self.assertRaises(ValueError):
            make_baseline([self.dff], [])


if __name__ == "__main__":
    unittest.main()
