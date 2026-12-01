import unittest

from nextnanopy.nnp.assistants import InputAssistant


class TestPoint(unittest.TestCase):
    def setUp(self):
        self.ia = InputAssistant()

    def test_point_wraps_values_in_brackets(self):
        self.assertEqual(self.ia.point("range_y", 0, 10), "range_y = [0, 10]")

    def test_point_accepts_any_number_of_values(self):
        self.assertEqual(self.ia.point("pos", 1, 2, 3), "pos = [1, 2, 3]")


class TestOutputSection(unittest.TestCase):
    def setUp(self):
        self.ia = InputAssistant()

    def test_coords_are_emitted(self):
        out = self.ia.output_section("my_section", dim=2, x=5)
        self.assertIn("name = my_section", out)
        self.assertIn("x = 5", out)
        self.assertTrue(out.startswith("section2D{"))

    def test_ranges_are_emitted(self):
        """range_* used to be silently dropped: the loop iterated an empty dict."""
        out = self.ia.output_section("s", dim=2, x=5, range_y=[0, 10], range_z=[0, 3])
        self.assertIn("range_y = [0, 10]", out)
        self.assertIn("range_z = [0, 3]", out)

    def test_ranges_accept_tuple_or_list(self):
        as_list = self.ia.output_section("s", dim=2, x=5, range_y=[0, 10])
        as_tuple = self.ia.output_section("s", dim=2, x=5, range_y=(0, 10))
        self.assertEqual(as_list, as_tuple)

    def test_range_values_are_unpacked_not_stringified(self):
        """point(key, value) would emit 'range_y = [(0, 10)]'; point(key, *value) is correct."""
        out = self.ia.output_section("s", dim=2, x=5, range_y=(0, 10))
        self.assertIn("range_y = [0, 10]", out)
        self.assertNotIn("(0, 10)", out)

    def test_omitted_ranges_are_absent(self):
        out = self.ia.output_section("s", dim=2, x=5)
        for key in ("range_x", "range_y", "range_z"):
            self.assertNotIn(key, out)

    def test_all_three_ranges(self):
        out = self.ia.output_section(
            "cut", dim=1, x=1, y=2, range_x=[0, 1], range_y=[0, 2], range_z=[0, 3]
        )
        self.assertIn("range_x = [0, 1]", out)
        self.assertIn("range_y = [0, 2]", out)
        self.assertIn("range_z = [0, 3]", out)
        self.assertTrue(out.startswith("section1D{"))

    def test_dim_selects_block_name(self):
        self.assertTrue(self.ia.output_section("s", dim=3, x=1).startswith("section3D{"))


class TestContacts(unittest.TestCase):
    def setUp(self):
        self.ia = InputAssistant()

    def test_steps_is_absent_when_omitted(self):
        calls = (
            self.ia.contacts_schottky("gate", 0, 0.75),
            self.ia.contacts_fermi("lead", 0),
            self.ia.contacts_ohmic("source", 0),
        )
        for out in calls:
            with self.subTest(out=out.split("{")[0]):
                self.assertNotIn("steps", out)

    def test_steps_is_absent_when_none(self):
        calls = (
            self.ia.contacts_schottky("gate", 0, 0.75, steps=None),
            self.ia.contacts_fermi("lead", 0, steps=None),
            self.ia.contacts_ohmic("source", 0, steps=None),
        )
        for out in calls:
            with self.subTest(out=out.split("{")[0]):
                self.assertNotIn("steps", out)

    def test_steps_is_emitted_when_given(self):
        calls = (
            self.ia.contacts_schottky("gate", [0, 1], 0.75, steps=4),
            self.ia.contacts_fermi("lead", [0, 1], steps=4),
            self.ia.contacts_ohmic("source", [0, 1], steps=4),
        )
        for out in calls:
            with self.subTest(out=out.split("{")[0]):
                self.assertIn("steps = 4", out)

    def test_a_single_step_is_emitted_like_any_other(self):
        for out in (
            self.ia.contacts_schottky("gate", 0, 0.75, steps=1),
            self.ia.contacts_fermi("lead", 0, steps=1),
            self.ia.contacts_ohmic("source", 0, steps=1),
        ):
            with self.subTest(out=out.split("{")[0]):
                self.assertIn("steps = 1", out)

    def test_block_contents(self):
        self.assertEqual(
            self.ia.contacts_schottky("gate", [0, 1], 0.75, steps=4),
            "schottky{ \n   name = gate\n   bias = [0, 1]\n   barrier = 0.75\n   steps = 4\n }",
        )

    def test_keys_keep_their_order_with_steps_last(self):
        out = self.ia.contacts_ohmic("source", 0, shift=0.05, steps=2)
        self.assertLess(out.index("name"), out.index("bias"))
        self.assertLess(out.index("bias"), out.index("shift"))
        self.assertLess(out.index("shift"), out.index("steps"))

    def test_ohmic_shift_defaults_to_zero(self):
        self.assertIn("shift = 0", self.ia.contacts_ohmic("source", 0))

    def test_empty_bias_raises(self):
        with self.assertRaises(ValueError):
            self.ia.contacts_schottky("gate", [], 0.75)
        with self.assertRaises(ValueError):
            self.ia.contacts_fermi("lead", [])
        with self.assertRaises(ValueError):
            self.ia.contacts_ohmic("source", [])


class TestEqualLines(unittest.TestCase):
    def setUp(self):
        self.ia = InputAssistant()

    def test_one_line_per_keyword(self):
        self.assertEqual(self.ia.equal_lines(name="gate", bias=0), "name = gate\nbias = 0")

    def test_none_values_are_left_out(self):
        self.assertEqual(self.ia.equal_lines(name="gate", bias=None), "name = gate")

    def test_falsy_values_that_are_not_none_are_kept(self):
        out = self.ia.equal_lines(zero=0, empty="", false=False)
        self.assertEqual(out, "zero = 0\nempty = \nfalse = False")

    def test_every_value_none_gives_an_empty_body(self):
        self.assertEqual(self.ia.equal_lines(a=None, b=None), "")

    def test_equal_block_leaves_none_out(self):
        self.assertEqual(
            self.ia.equal_block("donor", dict(name="Si", energy=0.05, degeneracy=None)),
            "donor{ \n   name = Si\n   energy = 0.05\n }",
        )


if __name__ == "__main__":
    unittest.main()
