import unittest
from pathlib import Path

import gdstk

from nextnanopy.nnp.assistants import InputAssistant
from nextnanopy.nnp.gds import ContactSpec, DeviceBuilder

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

    def test_no_contact_is_declared_to_begin_with(self):
        self.assertEqual(DeviceBuilder(make_library()).contacts, {})


class TestContactText(unittest.TestCase):
    def setUp(self):
        self.device = DeviceBuilder(make_library())

    def test_schottky(self):
        self.device.add_contact("gate", kind="schottky", bias=0.0, barrier=0.75)
        self.assertEqual(
            self.device.contacts_text(),
            IA.contacts_block(IA.contacts_schottky("gate", 0.0, 0.75, steps=1)),
        )

    def test_fermi(self):
        self.device.add_contact("lead", kind="fermi", bias=[0.0, 0.1], steps=3)
        self.assertEqual(
            self.device.contacts_text(),
            IA.contacts_block(IA.contacts_fermi("lead", [0.0, 0.1], steps=3)),
        )

    def test_ohmic(self):
        self.device.add_contact("source", kind="ohmic", bias=[0.2, 0.4], shift=0.05, steps=2)
        self.assertEqual(
            self.device.contacts_text(),
            IA.contacts_block(IA.contacts_ohmic("source", [0.2, 0.4], shift=0.05, steps=2)),
        )

    def test_omitted_ohmic_shift_is_declared_as_zero(self):
        self.device.add_contact("source", kind="ohmic", bias=0.0)
        self.assertEqual(self.device.contacts["source"].shift, 0)
        self.assertEqual(
            self.device.contacts_text(),
            IA.contacts_block(IA.contacts_ohmic("source", 0.0, shift=0, steps=1)),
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
                IA.contacts_fermi("b", 0.0, steps=1),
                IA.contacts_ohmic("a", 0.0, shift=0, steps=1),
                IA.contacts_schottky("c", 0.0, 0.5, steps=1),
            ),
        )

    def test_a_swept_schottky_emits_its_steps(self):
        self.device.add_contact("gate", kind="schottky", bias=[0.0, 0.5], barrier=0.75, steps=6)
        self.assertEqual(
            self.device.contacts_text(),
            IA.contacts_block(IA.contacts_schottky("gate", [0.0, 0.5], 0.75, steps=6)),
        )

    def test_omitted_steps_fall_back_to_one(self):
        self.device.add_contact("lead", kind="fermi", bias=[0.0, 0.1])
        self.assertEqual(
            self.device.contacts_text(),
            IA.contacts_block(IA.contacts_fermi("lead", [0.0, 0.1], steps=1)),
        )

    def test_no_contacts_render_as_nothing(self):
        self.assertEqual(self.device.contacts_text(), "")


class TestContactDeclaration(unittest.TestCase):
    def setUp(self):
        self.device = DeviceBuilder(make_library())

    def test_identical_redeclaration_is_a_no_op(self):
        self.device.add_contact("gate", kind="schottky", bias=0, barrier=0.75)
        self.device.add_contact("gate", kind="schottky", bias=0, barrier=0.75)
        self.assertEqual(
            self.device.contacts, {"gate": ContactSpec("gate", "schottky", 0, 0.75, None, 1)}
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

    def test_steps_needs_a_bias_sweep(self):
        for kind, extra in (
            ("schottky", {"barrier": 0.75}),
            ("fermi", {}),
            ("ohmic", {"shift": 0.05}),
        ):
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                self.device.add_contact("gate", kind=kind, bias=0.0, steps=3, **extra)

    def test_steps_is_accepted_for_a_single_element_sweep(self):
        self.device.add_contact("gate", kind="schottky", bias=[0.5], barrier=0.75, steps=3)
        self.assertEqual(self.device.contacts["gate"].steps, 3)

    def test_declaring_a_default_matches_omitting_it(self):
        self.device.add_contact("lead", kind="fermi", bias=[0.0, 0.1])
        self.device.add_contact("lead", kind="fermi", bias=[0.0, 0.1], steps=1)
        self.device.add_contact("source", kind="ohmic", bias=0.0)
        self.device.add_contact("source", kind="ohmic", bias=0.0, shift=0)
        self.assertEqual(list(self.device.contacts), ["lead", "source"])

    def test_an_inapplicable_parameter_stays_none(self):
        self.device.add_contact("gate", kind="schottky", bias=0.0, barrier=0.75)
        self.device.add_contact("lead", kind="fermi", bias=0.0)
        self.assertIsNone(self.device.contacts["gate"].shift)
        self.assertIsNone(self.device.contacts["lead"].shift)
        self.assertIsNone(self.device.contacts["lead"].barrier)
        self.assertEqual(self.device.contacts["lead"].steps, 1)

    def test_empty_bias_raises(self):
        with self.assertRaises(ValueError):
            self.device.add_contact("gate", kind="schottky", bias=[], barrier=0.75)

    def test_contacts_property_is_a_copy(self):
        self.device.add_contact("gate", kind="schottky", bias=0, barrier=0.75)
        contacts = self.device.contacts
        contacts["gate"] = None
        contacts["extra"] = None
        self.assertEqual(
            self.device.contacts, {"gate": ContactSpec("gate", "schottky", 0, 0.75, None, 1)}
        )


if __name__ == "__main__":
    unittest.main()
