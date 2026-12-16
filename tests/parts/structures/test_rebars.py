import math
import unittest

from design3d.parts import get_material
from design3d.parts.structures import ReinforcingBar


class TestReinforcingBar(unittest.TestCase):
    def test_bar(self):
        bar = ReinforcingBar(0.012, 3.0)
        self.assertEqual(bar.designation, "EN 10080 - Ø12 x 3000 - B500B")
        self.assertIs(bar.material, get_material("B500B"))
        self.assertEqual(list(bar.interfaces), ["start", "end", "outside"])
        # Nominal mass of EN 10080: 0.888 kg/m
        self.assertAlmostEqual(bar.mass() / 3.0, 0.888, 3)

    def test_all_diameters(self):
        for diameter in ReinforcingBar.standard_diameters():
            with self.subTest(diameter=diameter):
                self.assertAlmostEqual(ReinforcingBar(diameter, 1.0).volume() / (math.pi / 4 * diameter**2), 1.0, 6)

    def test_invalid_parameters(self):
        with self.assertRaises(ValueError) as context:
            ReinforcingBar(0.013, 1.0)
        self.assertIn("0.012", str(context.exception))
        with self.assertRaises(ValueError):
            ReinforcingBar(0.012, -1.0)


if __name__ == "__main__":
    unittest.main()
