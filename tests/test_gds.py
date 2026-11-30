import unittest
from pathlib import Path

import numpy as np

from nextnanopy.gds import get_polygons, load_library
from nextnanopy.shapes import GdsPolygonsRaw

np_equal = np.testing.assert_almost_equal

folder = Path("tests") / "gds"

# example3_hierarchy.gds, as tests/gds/make_example3_hierarchy.py defines it:
# cell 'top' holds one rectangle of its own plus three references to cell
# 'tile' (a translation, a 90 degree rotation and an x reflection), and 'tile'
# holds a triangle on (1, 0) and a square on (2, 5).
TILE_TRIANGLE = [[0, 0], [40, 0], [0, 20]]
TILE_SQUARE = [[60, 0], [70, 0], [70, 10], [60, 10]]
TOP_RECTANGLE = [[0, 100], [200, 100], [200, 140], [0, 140]]
TOP_RESOLVED = [
    ((1, 0), TOP_RECTANGLE),
    ((1, 0), [[100, 0], [140, 0], [100, 20]]),  # translated by (100, 0)
    ((2, 5), [[160, 0], [170, 0], [170, 10], [160, 10]]),
    ((1, 0), [[0, 200], [0, 240], [-20, 200]]),  # rotated 90 deg, then (0, 200)
    ((2, 5), [[0, 260], [0, 270], [-10, 270], [-10, 260]]),
    ((1, 0), [[0, -100], [40, -100], [0, -120]]),  # y flipped, then (0, -100)
    ((2, 5), [[60, -100], [70, -100], [70, -110], [60, -110]]),
]


class TestLoadLibrary(unittest.TestCase):
    def test_unit(self):
        fullpath = folder / "example1.gds"  # stored in um

        self.assertEqual(load_library(fullpath).unit, 1e-9)
        self.assertEqual(load_library(fullpath, unit=1e-6).unit, 1e-6)
        self.assertEqual(load_library(fullpath, unit=1).unit, 1)

        # Zero or less keeps the unit the file was written with.
        self.assertEqual(load_library(fullpath, unit=0).unit, 1e-6)

        # The legacy string units of nextnanopy.shapes are not accepted here.
        self.assertRaises(TypeError, load_library, fullpath, "nm")

    def test_fullpath_types(self):
        fullpath = folder / "example0.gds"
        as_path = get_polygons(load_library(fullpath))
        as_str = get_polygons(load_library(str(fullpath)))
        self.assertEqual(len(as_path), len(as_str))
        np_equal(as_path[0].points, as_str[0].points)

    def test_conversion_scales_coordinates(self):
        fullpath = folder / "example3_hierarchy.gds"  # stored in nm

        in_nm = get_polygons(load_library(fullpath))
        in_um = get_polygons(load_library(fullpath, unit=1e-6))
        in_m = get_polygons(load_library(fullpath, unit=1))

        for nm, um, m in zip(in_nm, in_um, in_m, strict=True):
            np_equal(um.points, nm.points * 1e-3)
            np_equal(m.points, nm.points * 1e-9)

    def test_missing_file(self):
        self.assertRaises(OSError, load_library, folder / "does_not_exist.gds")


class TestGetPolygons(unittest.TestCase):
    def setUp(self):
        self.lib = load_library(folder / "example3_hierarchy.gds")

    def test_top_level_resolved(self):
        polygons = get_polygons(self.lib)
        self.assertEqual(len(polygons), len(TOP_RESOLVED))
        for polygon, (spec, points) in zip(polygons, TOP_RESOLVED, strict=True):
            self.assertEqual((polygon.layer, polygon.datatype), spec)
            np_equal(polygon.points, np.array(points, dtype=float))

    def test_cell_local_coordinates(self):
        polygons = get_polygons(self.lib, cells="tile")
        self.assertEqual(len(polygons), 2)
        np_equal(polygons[0].points, np.array(TILE_TRIANGLE, dtype=float))
        np_equal(polygons[1].points, np.array(TILE_SQUARE, dtype=float))

    def test_several_cells_keep_given_order(self):
        tile_first = get_polygons(self.lib, cells=["tile", "top"], depth=0)
        self.assertEqual([(p.layer, p.datatype) for p in tile_first], [(1, 0), (2, 5), (1, 0)])
        np_equal(tile_first[0].points, np.array(TILE_TRIANGLE, dtype=float))

        top_first = get_polygons(self.lib, cells=["top", "tile"], depth=0)
        self.assertEqual([(p.layer, p.datatype) for p in top_first], [(1, 0), (1, 0), (2, 5)])
        np_equal(top_first[0].points, np.array(TOP_RECTANGLE, dtype=float))

    def test_unknown_cell(self):
        self.assertRaises(KeyError, get_polygons, self.lib, "does_not_exist")
        self.assertRaises(KeyError, get_polygons, self.lib, ["tile", "does_not_exist"])

    def test_depth(self):
        own = get_polygons(self.lib, cells="top", depth=0)
        self.assertEqual(len(own), 1)
        np_equal(own[0].points, np.array(TOP_RECTANGLE, dtype=float))

        self.assertEqual(len(get_polygons(self.lib, cells="top", depth=1)), len(TOP_RESOLVED))
        self.assertEqual(len(get_polygons(self.lib, cells="top")), len(TOP_RESOLVED))

    def test_layers(self):
        self.assertEqual(len(get_polygons(self.lib, layers=[(1, 0)])), 4)
        self.assertEqual(len(get_polygons(self.lib, layers=[(2, 5)])), 3)
        self.assertEqual(len(get_polygons(self.lib, layers=[(9, 9)])), 0)

        # Filtering keeps document order rather than grouping by layer.
        both = get_polygons(self.lib, layers=[(2, 5), (1, 0)])
        self.assertEqual(
            [(p.layer, p.datatype) for p in both],
            [spec for spec, _ in TOP_RESOLVED],
        )

    def test_layers_with_cells(self):
        polygons = get_polygons(self.lib, cells="tile", layers=[(2, 5)])
        self.assertEqual(len(polygons), 1)
        np_equal(polygons[0].points, np.array(TILE_SQUARE, dtype=float))

    def test_polygons_are_copies(self):
        polygons = get_polygons(self.lib, cells="tile")
        polygons[0].points[:] = 0

        again = get_polygons(self.lib, cells="tile")
        self.assertIsNot(again[0], polygons[0])
        np_equal(again[0].points, np.array(TILE_TRIANGLE, dtype=float))


class TestLegacyEquivalence(unittest.TestCase):
    """The shared helpers reproduce what GdsPolygonsRaw extracts on its own."""

    def test_same_polygons_in_meters(self):
        for name in ["example0.gds", "example1.gds", "example2.gds"]:
            fullpath = folder / name
            with self.subTest(name=name):
                shared = get_polygons(load_library(fullpath, unit=1))
                legacy = GdsPolygonsRaw(fullpath, unit="m").polygons_xy
                self.assertEqual(len(shared), len(legacy))
                for polygon, xy in zip(shared, legacy, strict=True):
                    np_equal(polygon.points, xy)

    def test_same_polygons_with_filters(self):
        fullpath = folder / "example1.gds"

        shared = get_polygons(load_library(fullpath, unit=1), cells=["cell1", "all"])
        legacy = GdsPolygonsRaw(fullpath, unit="m", cells=["cell1", "all"]).polygons_xy
        self.assertEqual(len(shared), len(legacy))
        for polygon, xy in zip(shared, legacy, strict=True):
            np_equal(polygon.points, xy)

        shared = get_polygons(load_library(fullpath, unit=1), layers=[(4, 0)])
        legacy = GdsPolygonsRaw(fullpath, unit="m", by_spec_filter=[(4, 0)]).polygons_xy
        self.assertEqual(len(shared), len(legacy))
        for polygon, xy in zip(shared, legacy, strict=True):
            np_equal(polygon.points, xy)


if __name__ == "__main__":
    unittest.main()
