import unittest
from pathlib import Path

import numpy as np

from nextnanopy.shapes import GdsPolygonsRaw, units_factor, validate_unit

np_equal = np.testing.assert_almost_equal

folder = Path("tests") / "gds"


class TestShapes(unittest.TestCase):
    def test_unit(self):
        self.assertEqual(units_factor["nm"], 1e-9)
        self.assertEqual(units_factor["um"], 1e-6)
        self.assertEqual(units_factor["mm"], 1e-3)
        self.assertEqual(units_factor["m"], 1)
        self.assertEqual(units_factor["si"], 1)
        self.assertRaises(KeyError, validate_unit, "none")
        self.assertTrue(validate_unit("NM"))

    def test_example0(self):
        fullpath = folder / "example0.gds"
        gpols = GdsPolygonsRaw(fullpath, unit="nm")
        self.assertEqual(gpols.fullpath, fullpath)
        np_equal(gpols.labels, [0])
        self.assertEqual(gpols.unit, "nm")
        self.assertEqual(gpols.nb_polygons, 1)
        np_equal(gpols.xy[0][0], np.array([-500, -500, 500, 500]))
        np_equal(gpols.xy[0][1], np.array([-500, 500, 500, -500]))

        gpols.unit = "m"
        self.assertEqual(gpols.unit, "m")
        self.assertEqual(gpols.nb_polygons, 1)
        np_equal(gpols.xy[0][0], np.array([-500, -500, 500, 500]) * 1e-9)
        np_equal(gpols.xy[0][1], np.array([-500, 500, 500, -500]) * 1e-9)

        gpols.labels = [2]
        np_equal(gpols.labels, [2])

        gpols.labels = ["2"]
        self.assertEqual(gpols.labels, ["2"])

    def test_example1(self):
        fullpath = folder / "example1.gds"
        gpols = GdsPolygonsRaw(fullpath, unit="nm")
        np_equal(gpols.labels, [0, 1, 2, 3])
        self.assertEqual(gpols.nb_polygons, 4)
        np_equal(
            gpols.xy[0][0],
            np.array([1500.0, 1500.0, 1975.0, 1975.0, 2025.0, 2025.0, 2500.0, 2500.0]),
        )

    def test_example2(self):
        fullpath = folder / "example2.gds"
        gpols = GdsPolygonsRaw(fullpath, unit="nm")
        np_equal(gpols.labels, [0, 1])
        self.assertEqual(gpols.nb_polygons, 2)

    def test_by_spec_filter(self):
        # example1's top-level cell holds two polygons on (1, 0) and two on (4, 0).
        fullpath = folder / "example1.gds"

        layer1 = GdsPolygonsRaw(fullpath, unit="nm", by_spec_filter=[(1, 0)])
        self.assertEqual(layer1.nb_polygons, 2)
        np_equal(layer1.labels, [0, 1])
        np_equal(
            layer1.xy[0][0],
            np.array([1500.0, 1500.0, 1975.0, 1975.0, 2025.0, 2025.0, 2500.0, 2500.0]),
        )

        self.assertEqual(GdsPolygonsRaw(fullpath, by_spec_filter=[(4, 0)]).nb_polygons, 2)
        self.assertEqual(GdsPolygonsRaw(fullpath, by_spec_filter=[(1, 0), (4, 0)]).nb_polygons, 4)
        self.assertEqual(GdsPolygonsRaw(fullpath, by_spec_filter=[(9, 9)]).nb_polygons, 0)

    def test_cells(self):
        # example1 has a referenced 'cell1' (two polygons) and a top-level 'all' (four).
        fullpath = folder / "example1.gds"

        gpols = GdsPolygonsRaw(fullpath, unit="nm", cells=["cell1"])
        self.assertEqual(gpols.nb_polygons, 2)
        np_equal(gpols.labels, [0, 1])

        self.assertEqual(GdsPolygonsRaw(fullpath, cells=["all"]).nb_polygons, 4)
        self.assertEqual(GdsPolygonsRaw(fullpath, cells=["cell1", "all"]).nb_polygons, 6)

        self.assertRaises(KeyError, GdsPolygonsRaw, fullpath, cells=["does_not_exist"])


if __name__ == "__main__":
    unittest.main()
