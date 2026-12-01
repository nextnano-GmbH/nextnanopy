import unittest
from pathlib import Path

import gdstk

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
