import math
import unittest

from design3d.core import VolumeModel
from design3d.parts import DetailLevel, Side, get_material
from design3d.parts.data import iso_4032
from design3d.parts.fasteners import HexagonNut


class TestHexagonNut(unittest.TestCase):
    def setUp(self):
        # ISO 4032 M8: P = 1.25 mm, s = 13 mm, m = 6.8 mm
        self.nut = HexagonNut("M8")

    def test_dimensions(self):
        self.assertAlmostEqual(self.nut.pitch, 0.00125)
        self.assertAlmostEqual(self.nut.width_across_flats, 0.013)
        self.assertAlmostEqual(self.nut.height, 0.0068)
        self.assertAlmostEqual(self.nut.minor_diameter, 0.008 - 1.0825 * 0.00125)
        self.assertAlmostEqual(self.nut.width_across_corners, 0.013 * 2 / math.sqrt(3))
        self.assertEqual(self.nut.designation, "ISO 4032 - M8 - 8")
        self.assertIs(self.nut.material, get_material("C45"))
        self.assertIs(HexagonNut("M8", "A2-70").material, get_material("1.4301"))

    def test_invalid_parameters(self):
        with self.assertRaises(ValueError):
            HexagonNut("M7")
        with self.assertRaises(ValueError):
            HexagonNut("M8", "12.9")

    def test_interfaces(self):
        self.assertEqual(list(self.nut.interfaces), ["face_a", "face_b", "thread"])
        thread = self.nut.interface("thread")
        self.assertEqual((thread.size, thread.side), ("M8", Side.INTERNAL))
        self.assertAlmostEqual(thread.length, 0.0068)
        self.assertAlmostEqual(self.nut.interface("face_a").frame.w.z, -1.0)
        self.assertAlmostEqual(self.nut.interface("face_b").frame.origin.z, 0.0068)

    def test_volumes(self):
        hexagon_area = math.sqrt(3) / 2 * 0.013**2
        bore_area = math.pi / 4 * self.nut.minor_diameter**2
        self.assertAlmostEqual(self.nut.volume() / ((hexagon_area - bore_area) * 0.0068), 1.0, 4)
        envelope = HexagonNut("M8", detail_level=DetailLevel.ENVELOPE)
        self.assertAlmostEqual(envelope.volume() / (math.pi / 4 * envelope.width_across_corners**2 * 0.0068), 1.0, 4)

    def test_all_sizes(self):
        for size, (_, width_across_flats, height) in iso_4032.DIMENSIONS.items():
            with self.subTest(size=size):
                bounding_box = VolumeModel(HexagonNut(size).solids).bounding_box
                self.assertAlmostEqual(bounding_box.zmax, 1e-3 * height, 9)
                # Two flats parallel to the x axis
                self.assertAlmostEqual(bounding_box.ymax, 0.5e-3 * width_across_flats, 9)


if __name__ == "__main__":
    unittest.main()
