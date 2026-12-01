import unittest
from pathlib import Path

import gdstk
import numpy as np

from nextnanopy.nnp.assistants import InputAssistant
from nextnanopy.nnp.gds import ContactSpec, DeviceBuilder, ImpuritySpec

IA = InputAssistant()

# One library, built in memory, so no .gds file is added: three layers in the top cell
# and a fourth in a cell the top cell references. Integer vertices keep emitted text
# exact.
SQUARE_10 = [(0, 0), (10, 0), (10, 10), (0, 10)]  # layer (1, 0)
SQUARE_20A = [(20, 0), (30, 0), (30, 10), (20, 10)]  # layer (2, 0)
SQUARE_20B = [(40, 0), (50, 0), (50, 10), (40, 10)]  # layer (2, 0)
TRIANGLE_25 = [(0, 20), (10, 20), (0, 30)]  # layer (2, 5)
TILE_SQUARE = [(0, 0), (5, 0), (5, 5), (0, 5)]  # layer (3, 0), in cell 'tile'
TILE_ORIGIN = (100, 0)

GDS_FILE = Path("tests") / "gds" / "example0.gds"

EXTENT = (0, 20)


def prism(points, extent=EXTENT, axes=("x", "y", "z")):
    """Return the polygonal_prism block the builder is expected to emit for `points`."""
    return IA.region_polygonal_prism(
        axes=axes,
        vertexes=[(float(first), float(second)) for first, second in points],
        height=extent,
    )


def one_polygon_library(points, layer=1, datatype=0):
    top = gdstk.Cell("top")
    top.add(gdstk.Polygon(points, layer=layer, datatype=datatype))
    library = gdstk.Library(unit=1e-9)
    library.add(top)
    return library


def make_library():
    tile = gdstk.Cell("tile")
    tile.add(gdstk.Polygon(TILE_SQUARE, layer=3, datatype=0))

    top = gdstk.Cell("top")
    top.add(gdstk.Polygon(SQUARE_10, layer=1, datatype=0))
    top.add(gdstk.Polygon(SQUARE_20A, layer=2, datatype=0))
    top.add(gdstk.Polygon(SQUARE_20B, layer=2, datatype=0))
    top.add(gdstk.Polygon(TRIANGLE_25, layer=2, datatype=5))
    top.add(gdstk.Reference(tile, origin=TILE_ORIGIN))

    library = gdstk.Library(unit=1e-9)
    library.add(top, tile)
    return library


class TestConstruction(unittest.TestCase):
    def test_path_form_takes_the_unit_argument(self):
        self.assertEqual(DeviceBuilder(GDS_FILE).unit, 1e-9)
        self.assertEqual(DeviceBuilder(GDS_FILE, unit=1e-6).unit, 1e-6)

    def test_library_form_keeps_its_own_unit(self):
        library = make_library()
        self.assertEqual(DeviceBuilder(library, unit=1e-6).unit, library.unit)

    def test_library_is_the_object_that_was_passed(self):
        library = make_library()
        self.assertIs(DeviceBuilder(library).library, library)

    def test_nothing_is_declared_to_begin_with(self):
        device = DeviceBuilder(make_library())
        self.assertEqual(device.contacts, {})
        self.assertEqual(device.impurities, {})


class TestContactText(unittest.TestCase):
    def setUp(self):
        self.device = DeviceBuilder(make_library())

    def test_schottky(self):
        self.device.add_contact("gate", kind="schottky", bias=0.0, barrier=0.75)
        self.assertEqual(
            self.device.contacts_text(),
            IA.contacts_block(IA.contacts_schottky("gate", 0.0, 0.75)),
        )

    def test_fermi(self):
        self.device.add_contact("lead", kind="fermi", bias=0.1)
        self.assertEqual(
            self.device.contacts_text(),
            IA.contacts_block(IA.contacts_fermi("lead", 0.1)),
        )

    def test_ohmic(self):
        self.device.add_contact("source", kind="ohmic", bias=0.2, shift=0.05)
        self.assertEqual(
            self.device.contacts_text(),
            IA.contacts_block(IA.contacts_ohmic("source", 0.2, shift=0.05)),
        )

    def test_omitted_ohmic_shift_is_declared_as_zero(self):
        self.device.add_contact("source", kind="ohmic", bias=0.0)
        self.assertEqual(self.device.contacts["source"].shift, 0)
        self.assertEqual(
            self.device.contacts_text(),
            IA.contacts_block(IA.contacts_ohmic("source", 0.0, shift=0)),
        )

    def test_schottky_is_the_default_kind(self):
        self.device.add_contact("gate", barrier=0.75)
        self.assertIn("schottky{", self.device.contacts_text())

    def test_several_contacts_follow_declaration_order(self):
        self.device.add_contact("b", kind="fermi", bias=0.0)
        self.device.add_contact("a", kind="ohmic", bias=0.0)
        self.device.add_contact("c", kind="schottky", bias=0.0, barrier=0.5)
        self.assertEqual(list(self.device.contacts), ["b", "a", "c"])
        self.assertEqual(
            self.device.contacts_text(),
            IA.contacts_block(
                IA.contacts_fermi("b", 0.0),
                IA.contacts_ohmic("a", 0.0, shift=0),
                IA.contacts_schottky("c", 0.0, 0.5),
            ),
        )

    def test_a_list_of_biases_is_emitted_as_it_stands(self):
        sweep = [0.0, 0.25, 0.5, 0.75, 1.0]
        self.device.add_contact("lead", kind="fermi", bias=sweep)
        text = self.device.contacts_text()
        self.assertEqual(text, IA.contacts_block(IA.contacts_fermi("lead", sweep)))
        self.assertIn("bias = [0.0, 0.25, 0.5, 0.75, 1.0]", text)
        self.assertEqual(self.device.contacts["lead"].bias, sweep)

    def test_a_generated_sweep_reaches_the_text(self):
        sweep = [round(0.1 * step, 2) for step in range(6)]
        self.device.add_contact("gate", kind="schottky", bias=sweep, barrier=0.75)
        self.assertIn("bias = [0.0, 0.1, 0.2, 0.3, 0.4, 0.5]", self.device.contacts_text())

    def test_no_steps_keyword_is_ever_emitted(self):
        self.device.add_contact("gate", kind="schottky", bias=[0.0, 0.5], barrier=0.75)
        self.device.add_contact("lead", kind="fermi", bias=0.0)
        self.device.add_contact("source", kind="ohmic", bias=[0.0, 0.1])
        self.assertNotIn("steps", self.device.contacts_text())

    def test_no_contacts_render_as_nothing(self):
        self.assertEqual(self.device.contacts_text(), "")


class TestContactDeclaration(unittest.TestCase):
    def setUp(self):
        self.device = DeviceBuilder(make_library())

    def test_identical_redeclaration_is_a_no_op(self):
        self.device.add_contact("gate", kind="schottky", bias=0, barrier=0.75)
        self.device.add_contact("gate", kind="schottky", bias=0, barrier=0.75)
        self.assertEqual(
            self.device.contacts, {"gate": ContactSpec("gate", "schottky", 0, 0.75, None)}
        )

    def test_conflicting_redeclaration_raises(self):
        self.device.add_contact("gate", kind="schottky", bias=0, barrier=0.75)
        with self.assertRaises(ValueError):
            self.device.add_contact("gate", kind="schottky", bias=0, barrier=0.8)

    def test_unknown_kind_raises(self):
        with self.assertRaises(ValueError):
            self.device.add_contact("gate", kind="ideal", bias=0.0)

    def test_schottky_needs_a_barrier(self):
        with self.assertRaises(ValueError):
            self.device.add_contact("gate", kind="schottky", bias=0.0)

    def test_barrier_is_rejected_for_the_other_kinds(self):
        for kind in ("fermi", "ohmic"):
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                self.device.add_contact("gate", kind=kind, bias=0.0, barrier=0.75)

    def test_shift_is_accepted_for_ohmic_only(self):
        self.device.add_contact("source", kind="ohmic", bias=0.0, shift=0.05)
        for kind, extra in (("schottky", {"barrier": 0.75}), ("fermi", {})):
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                self.device.add_contact("gate", kind=kind, bias=0.0, shift=0.05, **extra)

    def test_declaring_a_default_matches_omitting_it(self):
        self.device.add_contact("source", kind="ohmic", bias=0.0)
        self.device.add_contact("source", kind="ohmic", bias=0.0, shift=0)
        self.assertEqual(list(self.device.contacts), ["source"])

    def test_an_inapplicable_parameter_stays_none(self):
        self.device.add_contact("gate", kind="schottky", bias=0.0, barrier=0.75)
        self.device.add_contact("lead", kind="fermi", bias=0.0)
        self.assertIsNone(self.device.contacts["gate"].shift)
        self.assertIsNone(self.device.contacts["lead"].shift)
        self.assertIsNone(self.device.contacts["lead"].barrier)

    def test_empty_bias_raises(self):
        with self.assertRaises(ValueError):
            self.device.add_contact("gate", kind="schottky", bias=[], barrier=0.75)

    def test_contacts_property_is_a_copy(self):
        self.device.add_contact("gate", kind="schottky", bias=0, barrier=0.75)
        contacts = self.device.contacts
        contacts["gate"] = None
        contacts["extra"] = None
        self.assertEqual(
            self.device.contacts, {"gate": ContactSpec("gate", "schottky", 0, 0.75, None)}
        )


class TestImpurityText(unittest.TestCase):
    def setUp(self):
        self.device = DeviceBuilder(make_library())

    def test_donor(self):
        self.device.add_impurity("Si", kind="donor", energy=0.05, degeneracy=2)
        self.assertEqual(
            self.device.impurities_text(),
            IA.impurities_block(IA.impurities_donor("Si", 0.05, 2)),
        )

    def test_acceptor(self):
        self.device.add_impurity("C", kind="acceptor", energy=0.03, degeneracy=4)
        self.assertEqual(
            self.device.impurities_text(),
            IA.impurities_block(IA.impurities_acceptor("C", 0.03, 4)),
        )

    def test_donor_is_the_default_kind(self):
        self.device.add_impurity("Si", energy=0.05, degeneracy=2)
        self.assertIn("donor{", self.device.impurities_text())

    def test_several_impurities_follow_declaration_order(self):
        self.device.add_impurity("C", kind="acceptor", energy=0.03, degeneracy=4)
        self.device.add_impurity("Si", kind="donor", energy=0.05, degeneracy=2)
        self.assertEqual(list(self.device.impurities), ["C", "Si"])
        self.assertEqual(
            self.device.impurities_text(),
            IA.impurities_block(
                IA.impurities_acceptor("C", 0.03, 4),
                IA.impurities_donor("Si", 0.05, 2),
            ),
        )

    def test_one_block_holds_them_all(self):
        self.device.add_impurity("Si", energy=0.05, degeneracy=2)
        self.device.add_impurity("C", kind="acceptor", energy=0.03, degeneracy=4)
        text = self.device.impurities_text()
        self.assertEqual(text.count("impurities{"), 1)
        self.assertTrue(text.startswith("impurities{"))

    def test_no_impurities_render_as_nothing(self):
        self.assertEqual(self.device.impurities_text(), "")


class TestImpurityDeclaration(unittest.TestCase):
    def setUp(self):
        self.device = DeviceBuilder(make_library())

    def test_identical_redeclaration_is_a_no_op(self):
        self.device.add_impurity("Si", energy=0.05, degeneracy=2)
        self.device.add_impurity("Si", energy=0.05, degeneracy=2)
        self.assertEqual(self.device.impurities, {"Si": ImpuritySpec("Si", "donor", 0.05, 2)})

    def test_conflicting_redeclaration_raises(self):
        self.device.add_impurity("Si", energy=0.05, degeneracy=2)
        with self.assertRaises(ValueError):
            self.device.add_impurity("Si", energy=0.06, degeneracy=2)

    def test_unknown_kind_raises(self):
        with self.assertRaises(ValueError):
            self.device.add_impurity("Si", kind="dopant", energy=0.05, degeneracy=2)

    def test_a_dopant_needs_energy_and_degeneracy(self):
        for kind in ("donor", "acceptor"):
            for kwargs in (dict(energy=0.05), dict(degeneracy=2), {}):
                with self.subTest(kind=kind, kwargs=kwargs), self.assertRaises(ValueError):
                    self.device.add_impurity("Si", kind=kind, **kwargs)

    def test_charge_is_not_a_kind_the_builder_takes(self):
        with self.assertRaises(ValueError):
            self.device.add_impurity("fixed", kind="charge", energy=0.05, degeneracy=2)

    def test_impurities_property_is_a_copy(self):
        self.device.add_impurity("Si", energy=0.05, degeneracy=2)
        impurities = self.device.impurities
        impurities["Si"] = None
        impurities["extra"] = None
        self.assertEqual(self.device.impurities, {"Si": ImpuritySpec("Si", "donor", 0.05, 2)})

    def test_a_contact_and_an_impurity_may_share_a_name(self):
        self.device.add_contact("Si", barrier=0.75)
        self.device.add_impurity("Si", energy=0.05, degeneracy=2)
        self.assertEqual(list(self.device.contacts), ["Si"])
        self.assertEqual(list(self.device.impurities), ["Si"])


if __name__ == "__main__":
    unittest.main()


class TestRegionText(unittest.TestCase):
    def setUp(self):
        self.device = DeviceBuilder(make_library())

    def test_one_region_holds_every_matched_polygon(self):
        self.device.add_region(EXTENT, "GaAs", layers=[(2, 0)])
        self.assertEqual(
            self.device.structure_text(),
            IA.structure_block(
                IA.region_block(
                    prism(SQUARE_20A),
                    prism(SQUARE_20B),
                    IA.region_binary("GaAs"),
                )
            ),
        )

    def test_a_ternary_material_is_a_pair(self):
        self.device.add_region(EXTENT, ("AlGaAs", 0.3), layers=[(1, 0)])
        self.assertEqual(
            self.device.structure_text(),
            IA.structure_block(
                IA.region_block(prism(SQUARE_10), IA.region_ternary_constant("AlGaAs", 0.3))
            ),
        )

    def test_a_contact_and_a_doping_follow_the_material(self):
        self.device.add_region(EXTENT, "GaAs", layers=[(1, 0)], contact="gate", doping=("Si", 1e18))
        self.assertEqual(
            self.device.structure_text(),
            IA.structure_block(
                IA.region_block(
                    prism(SQUARE_10),
                    IA.region_binary("GaAs"),
                    IA.region_contact("gate"),
                    IA.region_doping_constant("Si", 1e18),
                )
            ),
        )

    def test_doping_can_be_removed(self):
        self.device.add_region(EXTENT, "GaAs", layers=[(1, 0)], doping="remove")
        self.assertEqual(
            self.device.structure_text(),
            IA.structure_block(
                IA.region_block(
                    prism(SQUARE_10), IA.region_binary("GaAs"), IA.region_doping_remove()
                )
            ),
        )

    def test_a_name_is_emitted_as_a_comment_above_the_block(self):
        self.device.add_region(EXTENT, "GaAs", layers=[(1, 0)], name="channel")
        self.assertEqual(
            self.device.structure_text(),
            IA.structure_block(
                IA.lines(
                    "# channel",
                    IA.region_block(prism(SQUARE_10), IA.region_binary("GaAs")),
                )
            ),
        )

    def test_merge_false_gives_each_polygon_its_own_region(self):
        self.device.add_region(EXTENT, "GaAs", layers=[(2, 0)], merge=False, name="pad")
        self.assertEqual([region.name for region in self.device.regions], ["pad_0", "pad_1"])
        self.assertEqual(
            self.device.structure_text(),
            IA.structure_block(
                IA.lines(
                    "# pad_0",
                    IA.region_block(prism(SQUARE_20A), IA.region_binary("GaAs")),
                ),
                IA.lines(
                    "# pad_1",
                    IA.region_block(prism(SQUARE_20B), IA.region_binary("GaAs")),
                ),
            ),
        )

    def test_merge_false_without_a_name_leaves_the_regions_unnamed(self):
        self.device.add_region(EXTENT, "GaAs", layers=[(2, 0)], merge=False)
        self.assertEqual([region.name for region in self.device.regions], [None, None])
        self.assertNotIn("#", self.device.structure_text())

    def test_axes_permute_the_extent_and_the_vertices(self):
        self.device.add_region(EXTENT, "GaAs", layers=[(1, 0)], axes=("y", "z", "x"))
        self.assertEqual(
            self.device.structure_text(),
            IA.structure_block(
                IA.region_block(prism(SQUARE_10, axes=("y", "z", "x")), IA.region_binary("GaAs"))
            ),
        )

    def test_regions_follow_the_order_they_were_added_in(self):
        self.device.add_region(EXTENT, "GaAs", layers=[(1, 0)], name="first")
        self.device.add_region(EXTENT, "AlAs", layers=[(2, 5)], name="second")
        self.assertEqual([region.name for region in self.device.regions], ["first", "second"])
        text = self.device.structure_text()
        self.assertLess(text.index("# first"), text.index("# second"))

    def test_no_regions_render_as_nothing(self):
        self.assertEqual(self.device.structure_text(), "")

    def test_one_block_holds_them_all(self):
        self.device.add_region(EXTENT, "GaAs", layers=[(1, 0)])
        self.device.add_region(EXTENT, "AlAs", layers=[(2, 5)])
        text = self.device.structure_text()
        self.assertEqual(text.count("structure{"), 1)
        self.assertTrue(text.startswith("structure{"))


class TestRegionGeometry(unittest.TestCase):
    def test_a_clockwise_polygon_is_wound_counterclockwise(self):
        texts = []
        for points in (SQUARE_10, SQUARE_10[::-1]):
            device = DeviceBuilder(one_polygon_library(points))
            device.add_region(EXTENT, "GaAs", layers=[(1, 0)])
            texts.append(device.structure_text())
        self.assertEqual(texts[0], texts[1])
        self.assertEqual(
            texts[0],
            IA.structure_block(IA.region_block(prism(SQUARE_10), IA.region_binary("GaAs"))),
        )

    def test_a_repeated_closing_vertex_is_dropped(self):
        device = DeviceBuilder(one_polygon_library([*SQUARE_10, SQUARE_10[0]]))
        device.add_region(EXTENT, "GaAs", layers=[(1, 0)])
        self.assertEqual(len(device.regions[0].polygons[0]), len(SQUARE_10))
        self.assertEqual(
            device.structure_text(),
            IA.structure_block(IA.region_block(prism(SQUARE_10), IA.region_binary("GaAs"))),
        )

    def test_vertices_are_stored_as_float_arrays(self):
        device = DeviceBuilder(make_library())
        device.add_region(EXTENT, "GaAs", layers=[(1, 0)])
        polygon = device.regions[0].polygons[0]
        self.assertEqual(polygon.dtype, np.dtype(float))
        self.assertEqual(polygon.shape, (4, 2))

    def test_a_cell_can_be_read_in_its_own_coordinates(self):
        device = DeviceBuilder(make_library())
        device.add_region(EXTENT, "GaAs", cells="tile", depth=0)
        self.assertTrue(
            np.array_equal(device.regions[0].polygons[0], np.asarray(TILE_SQUARE, dtype=float))
        )

    def test_a_reference_is_resolved_into_the_top_cell(self):
        device = DeviceBuilder(make_library())
        device.add_region(EXTENT, "GaAs", layers=[(3, 0)])
        placed = np.asarray(TILE_SQUARE, dtype=float) + np.asarray(TILE_ORIGIN, dtype=float)
        self.assertTrue(np.array_equal(device.regions[0].polygons[0], placed))

    def test_depth_zero_stops_at_the_top_cell(self):
        device = DeviceBuilder(make_library())
        with self.assertRaises(ValueError):
            device.add_region(EXTENT, "GaAs", layers=[(3, 0)], depth=0)

    def test_an_unknown_cell_raises_at_the_call(self):
        device = DeviceBuilder(make_library())
        with self.assertRaises(KeyError):
            device.add_region(EXTENT, "GaAs", cells="nope")


class TestRegionValidation(unittest.TestCase):
    def setUp(self):
        self.device = DeviceBuilder(make_library())

    def test_a_filter_that_matches_nothing_lists_what_is_available(self):
        with self.assertRaises(ValueError) as caught:
            self.device.add_region(EXTENT, "GaAs", layers=[(9, 0)])
        message = str(caught.exception)
        self.assertIn("layers=[(9, 0)]", message)
        self.assertIn("[(1, 0), (2, 0), (2, 5), (3, 0)]", message)
        self.assertEqual(self.device.regions, [])

    def test_a_reversed_extent_is_sorted(self):
        self.device.add_region((20, 0), "GaAs", layers=[(1, 0)])
        self.assertEqual(self.device.regions[0].extent, (0, 20))

    def test_a_zero_length_extent_raises(self):
        with self.assertRaises(ValueError):
            self.device.add_region((20, 20), "GaAs", layers=[(1, 0)])

    def test_an_extent_that_is_not_two_numbers_raises(self):
        for extent in ((0, 10, 20), (0,), ("a", "b")):
            with self.subTest(extent=extent), self.assertRaises(ValueError):
                self.device.add_region(extent, "GaAs", layers=[(1, 0)])

    def test_axes_must_be_a_permutation(self):
        for axes in (("x", "y"), ("x", "y", "w"), ("x", "x", "y")):
            with self.subTest(axes=axes), self.assertRaises(ValueError):
                self.device.add_region(EXTENT, "GaAs", layers=[(1, 0)], axes=axes)

    def test_material_must_be_a_name_or_a_pair(self):
        for material in (0.3, ("AlGaAs", 0.3, 0.2), None):
            with self.subTest(material=material), self.assertRaises(TypeError):
                self.device.add_region(EXTENT, material, layers=[(1, 0)])

    def test_doping_must_be_a_pair_or_remove(self):
        for doping in ("Si", 1e18, ("Si", 1e18, 2)):
            with self.subTest(doping=doping), self.assertRaises(TypeError):
                self.device.add_region(EXTENT, "GaAs", layers=[(1, 0)], doping=doping)

    def test_regions_property_is_a_copy(self):
        self.device.add_region(EXTENT, "GaAs", layers=[(1, 0)])
        regions = self.device.regions
        regions.append(None)
        regions.pop(0)
        self.assertEqual(len(self.device.regions), 1)


class TestValidate(unittest.TestCase):
    def setUp(self):
        self.device = DeviceBuilder(make_library())
        self.cover_everything()

    def cover_everything(self):
        """Put the whole fixture layout, and EXTENT, inside the grid."""
        self.device.add_grid_lines("x", [0, 110], spacing=5)
        self.device.add_grid_lines("y", [0, 30], spacing=5)
        self.device.add_grid_lines("z", EXTENT, spacing=5)

    def test_a_declared_contact_and_impurity_leave_no_findings(self):
        self.device.add_contact("gate", barrier=0.75)
        self.device.add_impurity("Si", energy=0.05, degeneracy=2)
        self.device.add_region(EXTENT, "GaAs", layers=[(1, 0)], contact="gate", doping=("Si", 1e18))
        self.assertEqual(self.device.validate(), [])

    def test_an_undeclared_contact_is_a_finding(self):
        self.device.add_region(EXTENT, "GaAs", layers=[(1, 0)], contact="gate", name="pad")
        findings = self.device.validate()
        self.assertEqual(len(findings), 1)
        self.assertIn("'gate'", findings[0])
        self.assertIn("'pad'", findings[0])

    def test_an_undeclared_impurity_is_a_finding(self):
        self.device.add_region(EXTENT, "GaAs", layers=[(1, 0)], doping=("Si", 1e18))
        findings = self.device.validate()
        self.assertEqual(len(findings), 1)
        self.assertIn("'Si'", findings[0])
        self.assertIn("region 0", findings[0])

    def test_a_region_inside_the_grid_is_no_finding(self):
        self.device.add_region(EXTENT, "GaAs", layers=[(1, 0)])
        self.assertEqual(self.device.validate(), [])

    def test_a_region_reaching_past_the_grid_is_a_finding_per_axis(self):
        device = DeviceBuilder(make_library())
        device.add_grid_lines("x", [0, 5], spacing=1)
        device.add_grid_lines("y", [0, 30], spacing=5)
        device.add_grid_lines("z", [0, 5], spacing=1)
        device.add_region(EXTENT, "GaAs", layers=[(1, 0)], name="pad")
        findings = device.validate()
        self.assertEqual(len(findings), 2)
        self.assertIn("x = [0.0, 10.0]", findings[0])
        self.assertIn("x grid [0, 5]", findings[0])
        self.assertIn("z = [0.0, 20.0]", findings[1])
        self.assertTrue(all("'pad'" in finding for finding in findings))

    def test_a_region_starting_before_the_grid_is_a_finding(self):
        device = DeviceBuilder(make_library())
        device.add_grid_lines("x", [25, 60], spacing=5)
        device.add_grid_lines("y", [0, 30], spacing=5)
        device.add_grid_lines("z", EXTENT, spacing=5)
        device.add_region(EXTENT, "GaAs", layers=[(2, 0)])
        findings = device.validate()
        self.assertEqual(len(findings), 1)
        self.assertIn("x = [20.0, 50.0]", findings[0])

    def test_an_axis_with_no_grid_line_covers_nothing(self):
        device = DeviceBuilder(make_library())
        device.add_region(EXTENT, "GaAs", layers=[(1, 0)], name="pad")
        findings = device.validate()
        self.assertEqual(len(findings), 3)
        for axis, finding in zip("xyz", findings, strict=True):
            self.assertIn(f"no {axis} grid line covers", finding)

    def test_the_outermost_line_counts_as_covered(self):
        device = DeviceBuilder(make_library())
        device.add_grid_lines("x", [0, 10], spacing=1)
        device.add_grid_lines("y", [0, 10], spacing=1)
        device.add_grid_lines("z", EXTENT, spacing=1)
        device.add_region(EXTENT, "GaAs", layers=[(1, 0)])
        self.assertEqual(device.validate(), [])

    def test_a_vertex_a_hair_outside_the_grid_is_within_tolerance(self):
        device = DeviceBuilder(one_polygon_library([(0, 0), (10 + 1e-9, 0), (10, 10), (0, 10)]))
        device.add_grid_lines("x", [0, 10], spacing=1)
        device.add_grid_lines("y", [0, 10], spacing=1)
        device.add_grid_lines("z", EXTENT, spacing=1)
        device.add_region(EXTENT, "GaAs", layers=[(1, 0)])
        self.assertEqual(device.validate(), [])

    def test_coverage_follows_the_axis_permutation(self):
        device = DeviceBuilder(make_library())
        device.add_grid_lines("x", EXTENT, spacing=5)
        device.add_grid_lines("y", [0, 10], spacing=5)
        device.add_grid_lines("z", [0, 10], spacing=5)
        device.add_region(EXTENT, "GaAs", layers=[(1, 0)], axes=("y", "z", "x"))
        self.assertEqual(device.validate(), [])

    def test_each_region_is_checked_on_its_own(self):
        self.device.add_region(EXTENT, "GaAs", layers=[(1, 0)], name="inside")
        self.device.add_region((0, 500), "AlAs", layers=[(1, 0)], name="too_deep")
        findings = self.device.validate()
        self.assertEqual(len(findings), 1)
        self.assertIn("'too_deep'", findings[0])

    def test_removing_doping_refers_to_no_impurity(self):
        self.device.add_region(EXTENT, "GaAs", layers=[(1, 0)], doping="remove")
        self.assertEqual(self.device.validate(), [])

    def test_findings_do_not_stop_the_export(self):
        self.device.add_region(EXTENT, "GaAs", layers=[(1, 0)], contact="gate")
        self.assertNotEqual(self.device.validate(), [])
        self.assertIn("contact{ name = gate }", self.device.structure_text())


class TestGridText(unittest.TestCase):
    def setUp(self):
        self.device = DeviceBuilder(make_library())

    def test_one_axis(self):
        self.device.add_grid_lines("x", [0, 50], spacing=2.5)
        self.assertEqual(
            self.device.grid_text(),
            IA.grid_block(IA.grid_x((0, 2.5), (50, 2.5))),
        )

    def test_lines_come_out_sorted_by_position(self):
        self.device.add_grid_lines("x", [50, 0], spacing=2.5)
        self.device.add_grid_lines("x", [25], spacing=0.5)
        self.assertEqual(
            self.device.grid_text(),
            IA.grid_block(IA.grid_x((0, 2.5), (25, 0.5), (50, 2.5))),
        )

    def test_axes_come_out_in_x_y_z_order(self):
        self.device.add_grid_lines("z", [0, 20], spacing=1.0)
        self.device.add_grid_lines("y", [0, 30], spacing=2.0)
        self.device.add_grid_lines("x", [0, 50], spacing=2.5)
        self.assertEqual(
            self.device.grid_text(),
            IA.grid_block(
                IA.grid_x((0, 2.5), (50, 2.5)),
                IA.grid_y((0, 2.0), (30, 2.0)),
                IA.grid_z((0, 1.0), (20, 1.0)),
            ),
        )

    def test_one_block_holds_every_axis(self):
        self.device.add_grid_lines("x", [0, 50], spacing=2.5)
        self.device.add_grid_lines("z", [0, 20], spacing=1.0)
        text = self.device.grid_text()
        self.assertEqual(text.count("grid{"), 3)  # the block itself, then xgrid and zgrid
        self.assertTrue(text.startswith("grid{"))

    def test_no_grid_lines_render_as_nothing(self):
        self.assertEqual(self.device.grid_text(), "")


class TestGridFromRegions(unittest.TestCase):
    def setUp(self):
        self.device = DeviceBuilder(make_library())

    def test_every_axis_by_default(self):
        self.device.add_region(EXTENT, "GaAs", layers=[(1, 0)])
        self.device.add_grid_lines_from_regions(spacing=1.0)
        self.assertEqual(
            {axis: sorted(spec.lines) for axis, spec in self.device.grid.items()},
            {"x": [0.0, 10.0], "y": [0.0, 10.0], "z": [0.0, 20.0]},
        )

    def test_the_vertices_and_the_extent_reach_the_text(self):
        self.device.add_region(EXTENT, "GaAs", layers=[(2, 5)])
        self.device.add_grid_lines_from_regions(spacing=2.0)
        self.assertEqual(
            self.device.grid_text(),
            IA.grid_block(
                IA.grid_x((0.0, 2.0), (10.0, 2.0)),
                IA.grid_y((20.0, 2.0), (30.0, 2.0)),
                IA.grid_z((0.0, 2.0), (20.0, 2.0)),
            ),
        )

    def test_one_axis_at_a_time(self):
        self.device.add_region(EXTENT, "GaAs", layers=[(1, 0)])
        self.device.add_grid_lines_from_regions(spacing=1.0, axes=("z",))
        self.assertEqual(list(self.device.grid), ["z"])
        self.assertEqual(sorted(self.device.grid["z"].lines), [0.0, 20.0])

    def test_the_extent_follows_the_region_axes(self):
        self.device.add_region(EXTENT, "GaAs", layers=[(1, 0)], axes=("y", "z", "x"))
        self.device.add_grid_lines_from_regions(spacing=1.0)
        self.assertEqual(sorted(self.device.grid["x"].lines), [0.0, 20.0])
        self.assertEqual(sorted(self.device.grid["y"].lines), [0.0, 10.0])
        self.assertEqual(sorted(self.device.grid["z"].lines), [0.0, 10.0])

    def test_every_region_contributes(self):
        self.device.add_region(EXTENT, "GaAs", layers=[(1, 0)])
        self.device.add_region((20, 25), "AlAs", layers=[(2, 5)])
        self.device.add_grid_lines_from_regions(spacing=1.0, axes=("y", "z"))
        self.assertEqual(sorted(self.device.grid["y"].lines), [0.0, 10.0, 20.0, 30.0])
        self.assertEqual(sorted(self.device.grid["z"].lines), [0.0, 20.0, 25.0])

    def test_a_shared_vertex_gives_one_line(self):
        self.device.add_region(EXTENT, "GaAs", layers=[(2, 0)])
        self.device.add_grid_lines_from_regions(spacing=1.0, axes=("y",))
        self.assertEqual(sorted(self.device.grid["y"].lines), [0.0, 10.0])

    def test_a_position_within_tolerance_merges_into_the_declared_line(self):
        self.device.add_grid_lines("x", [0, 10 + 1e-9], spacing=1.0)
        self.device.add_region(EXTENT, "GaAs", layers=[(1, 0)])
        self.device.add_grid_lines_from_regions(spacing=1.0, axes=("x",))
        self.assertEqual(sorted(self.device.grid["x"].lines), [0, 10 + 1e-9])

    def test_a_conflicting_spacing_raises_and_changes_nothing(self):
        self.device.add_grid_lines("z", EXTENT, spacing=5.0)
        self.device.add_region(EXTENT, "GaAs", layers=[(1, 0)])
        with self.assertRaises(ValueError):
            self.device.add_grid_lines_from_regions(spacing=1.0, axes=("z",))
        self.assertEqual(self.device.grid["z"].lines, {0: 5.0, 20: 5.0})

    def test_a_conflict_on_a_later_axis_leaves_the_earlier_one_written(self):
        self.device.add_grid_lines("y", [0], spacing=5.0)
        self.device.add_region(EXTENT, "GaAs", layers=[(1, 0)])
        with self.assertRaises(ValueError):
            self.device.add_grid_lines_from_regions(spacing=1.0, axes=("x", "y"))
        self.assertEqual(sorted(self.device.grid["x"].lines), [0.0, 10.0])
        self.assertEqual(self.device.grid["y"].lines, {0: 5.0})

    def test_a_region_added_afterwards_gets_no_lines(self):
        self.device.add_region(EXTENT, "GaAs", layers=[(1, 0)])
        self.device.add_grid_lines_from_regions(spacing=1.0, axes=("z",))
        self.device.add_region((100, 200), "AlAs", layers=[(2, 5)])
        self.assertEqual(sorted(self.device.grid["z"].lines), [0.0, 20.0])

    def test_no_regions_raises(self):
        with self.assertRaises(ValueError):
            self.device.add_grid_lines_from_regions(spacing=1.0)

    def test_axes_must_be_distinct_and_known(self):
        self.device.add_region(EXTENT, "GaAs", layers=[(1, 0)])
        for axes in ((), ("x", "x"), ("x", "w"), "xyz w"):
            with self.subTest(axes=axes), self.assertRaises(ValueError):
                self.device.add_grid_lines_from_regions(spacing=1.0, axes=axes)

    def test_a_non_positive_spacing_raises(self):
        self.device.add_region(EXTENT, "GaAs", layers=[(1, 0)])
        for spacing in (0, -1.0, None):
            with self.subTest(spacing=spacing), self.assertRaises(ValueError):
                self.device.add_grid_lines_from_regions(spacing=spacing)

    def test_matching_every_point_covers_every_region(self):
        self.device.add_region(EXTENT, "GaAs", layers=[(1, 0)])
        self.device.add_region((20, 25), "AlAs", layers=[(2, 0)])
        self.device.add_grid_lines_from_regions(spacing=1.0)
        self.assertEqual(self.device.validate(), [])


class TestGridDeclaration(unittest.TestCase):
    def setUp(self):
        self.device = DeviceBuilder(make_library())

    def test_an_axis_appears_only_once_it_has_lines(self):
        self.device.add_grid_lines("x", [0, 50], spacing=2.5)
        self.assertEqual(list(self.device.grid), ["x"])
        self.assertEqual(self.device.grid["x"].lines, {0: 2.5, 50: 2.5})

    def test_identical_redeclaration_is_a_no_op(self):
        self.device.add_grid_lines("x", [0, 50], spacing=2.5)
        self.device.add_grid_lines("x", [50, 100], spacing=2.5)
        self.assertEqual(self.device.grid["x"].lines, {0: 2.5, 50: 2.5, 100: 2.5})

    def test_a_conflicting_spacing_raises(self):
        self.device.add_grid_lines("x", [0, 50], spacing=2.5)
        with self.assertRaises(ValueError):
            self.device.add_grid_lines("x", [50], spacing=0.5)

    def test_a_conflict_leaves_the_axis_as_it_was(self):
        self.device.add_grid_lines("x", [0], spacing=2.5)
        with self.assertRaises(ValueError):
            self.device.add_grid_lines("x", [10, 0], spacing=0.5)
        self.assertEqual(self.device.grid["x"].lines, {0: 2.5})

    def test_a_rejected_first_call_declares_no_axis(self):
        with self.assertRaises(ValueError):
            self.device.add_grid_lines("x", [0, "edge"], spacing=2.5)
        self.assertEqual(self.device.grid, {})

    def test_a_conflict_on_one_axis_leaves_the_others_alone(self):
        self.device.add_grid_lines("x", [0], spacing=2.5)
        self.device.add_grid_lines("z", [0], spacing=1.0)
        with self.assertRaises(ValueError):
            self.device.add_grid_lines("x", [0], spacing=0.5)
        self.assertEqual(self.device.grid["z"].lines, {0: 1.0})

    def test_an_unknown_axis_raises(self):
        for axis in ("w", "X", "xy"):
            with self.subTest(axis=axis), self.assertRaises(ValueError):
                self.device.add_grid_lines(axis, [0, 50], spacing=2.5)

    def test_no_positions_raises(self):
        with self.assertRaises(ValueError):
            self.device.add_grid_lines("x", [], spacing=2.5)

    def test_a_position_that_is_not_a_number_raises(self):
        with self.assertRaises(ValueError):
            self.device.add_grid_lines("x", [0, "edge"], spacing=2.5)

    def test_a_non_positive_spacing_raises(self):
        for spacing in (0, -2.5, None):
            with self.subTest(spacing=spacing), self.assertRaises(ValueError):
                self.device.add_grid_lines("x", [0, 50], spacing=spacing)

    def test_grid_property_is_a_copy(self):
        self.device.add_grid_lines("x", [0, 50], spacing=2.5)
        grid = self.device.grid
        grid["z"] = None
        grid["x"].lines[25] = 0.5
        self.assertEqual(list(self.device.grid), ["x"])
        self.assertEqual(self.device.grid["x"].lines, {0: 2.5, 50: 2.5})


class TestUnwrappedBlocks(unittest.TestCase):
    """The `block=False` form of each section: the inner blocks, no enclosing block."""

    def setUp(self):
        self.device = DeviceBuilder(make_library())

    def test_contacts(self):
        self.device.add_contact("up", barrier=0.75)
        self.device.add_contact("down", kind="fermi", bias=0.1)
        self.assertEqual(
            self.device.contacts_text(block=False),
            IA.lines(IA.contacts_schottky("up", 0.0, 0.75), IA.contacts_fermi("down", 0.1)),
        )

    def test_impurities(self):
        self.device.add_impurity("Si", energy=0.05, degeneracy=2)
        self.assertEqual(
            self.device.impurities_text(block=False),
            IA.impurities_donor("Si", 0.05, 2),
        )

    def test_grid(self):
        self.device.add_grid_lines("x", [0, 50], spacing=2.5)
        self.device.add_grid_lines("z", EXTENT, spacing=1.0)
        self.assertEqual(
            self.device.grid_text(block=False),
            IA.lines(IA.grid_x((0, 2.5), (50, 2.5)), IA.grid_z((0, 1.0), (20, 1.0))),
        )

    def test_structure(self):
        self.device.add_region(EXTENT, "GaAs", layers=[(1, 0)], name="pad")
        self.assertEqual(
            self.device.structure_text(block=False),
            IA.lines("# pad", IA.region_block(prism(SQUARE_10), IA.region_binary("GaAs"))),
        )

    def test_the_enclosing_block_is_the_only_difference(self):
        self.device.add_contact("up", barrier=0.75)
        self.device.add_grid_lines("x", [0, 50], spacing=2.5)
        self.device.add_impurity("Si", energy=0.05, degeneracy=2)
        self.device.add_region(EXTENT, "GaAs", layers=[(1, 0)])
        for name, method in (
            ("contacts", self.device.contacts_text),
            ("grid", self.device.grid_text),
            ("impurities", self.device.impurities_text),
            ("structure", self.device.structure_text),
        ):
            with self.subTest(block=name):
                inner = method(block=False)
                self.assertFalse(inner.startswith(f"{name}{{"))
                self.assertEqual(method(), IA.merge_blocks(name, inner))

    def test_block_true_is_the_default(self):
        self.device.add_contact("up", barrier=0.75)
        self.device.add_region(EXTENT, "GaAs", layers=[(1, 0)])
        self.assertEqual(self.device.contacts_text(), self.device.contacts_text(block=True))
        self.assertEqual(self.device.structure_text(), self.device.structure_text(block=True))

    def test_an_empty_section_is_empty_either_way(self):
        for block in (True, False):
            with self.subTest(block=block):
                self.assertEqual(self.device.contacts_text(block=block), "")
                self.assertEqual(self.device.impurities_text(block=block), "")
                self.assertEqual(self.device.grid_text(block=block), "")
                self.assertEqual(self.device.structure_text(block=block), "")


class TestText(unittest.TestCase):
    def setUp(self):
        self.device = DeviceBuilder(make_library())

    def test_the_sections_follow_input_file_order(self):
        self.device.add_grid_lines("x", [0, 50], spacing=2.5)
        self.device.add_contact("gate", barrier=0.75)
        self.device.add_impurity("Si", energy=0.05, degeneracy=2)
        self.device.add_region(EXTENT, "GaAs", layers=[(1, 0)])
        self.assertEqual(
            self.device.text(),
            "\n\n".join(
                (
                    self.device.grid_text(),
                    self.device.impurities_text(),
                    self.device.contacts_text(),
                    self.device.structure_text(),
                )
            ),
        )

    def test_an_absent_section_is_left_out(self):
        self.device.add_region(EXTENT, "GaAs", layers=[(1, 0)])
        self.assertEqual(self.device.text(), self.device.structure_text())

    def test_an_empty_device_is_an_empty_string(self):
        self.assertEqual(self.device.text(), "")

    def test_no_global_block_is_emitted(self):
        self.device.add_contact("gate", barrier=0.75)
        self.device.add_region(EXTENT, "GaAs", layers=[(1, 0)])
        self.assertNotIn("global{", self.device.text())
