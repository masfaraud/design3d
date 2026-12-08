import math
import unittest

from design3d.core import VolumeModel
from design3d.parts import Side, get_material
from design3d.parts.data import iso_7089
from design3d.parts.fasteners import PlainWasher


class TestPlainWasher(unittest.TestCase):
    def setUp(self):
        # ISO 7089 size 8: d1 = 8.4 mm, d2 = 16 mm, h = 1.6 mm
        self.washer = PlainWasher("M8")

    def test_dimensions(self):
        self.assertAlmostEqual(self.washer.inside_diameter, 0.0084)
        self.assertAlmostEqual(self.washer.outside_diameter, 0.016)
        self.assertAlmostEqual(self.washer.thickness, 0.0016)
        self.assertEqual(self.washer.designation, "ISO 7089 - 8 - 200 HV")
        self.assertIs(self.washer.material, get_material("S235JR"))
        self.assertIs(PlainWasher("M8", "A4").material, get_material("1.4404"))

    def test_invalid_parameters(self):
        with self.assertRaises(ValueError):
            PlainWasher("M7")
        with self.assertRaises(ValueError):
            PlainWasher("M8", "100 HV")

    def test_interfaces(self):
        self.assertEqual(list(self.washer.interfaces), ["face_a", "face_b", "bore"])
        bore = self.washer.interface("bore")
        self.assertEqual(bore.side, Side.INTERNAL)
        self.assertAlmostEqual(bore.diameter, 0.0084)

    def test_volume(self):
        expected_volume = math.pi / 4 * (0.016**2 - 0.0084**2) * 0.0016
        self.assertAlmostEqual(self.washer.volume() / expected_volume, 1.0, 4)

    def test_all_sizes(self):
        for size, (_, outside_diameter, thickness) in iso_7089.DIMENSIONS.items():
            with self.subTest(size=size):
                bounding_box = VolumeModel(PlainWasher(size).solids).bounding_box
                self.assertAlmostEqual(bounding_box.zmin, 0.0, 9)
                self.assertAlmostEqual(bounding_box.zmax, 1e-3 * thickness, 9)
                self.assertAlmostEqual(bounding_box.xmax, 0.5e-3 * outside_diameter, 9)


if __name__ == "__main__":
    unittest.main()
