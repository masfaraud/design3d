import math
import os
import tempfile
import unittest
from collections import Counter

import design3d
from design3d.core import VolumeModel
from design3d.parts import DetailLevel, Side, get_material
from design3d.parts.data import iso_4762
from design3d.parts.fasteners import HexagonHeadBolt, SocketHeadCapScrew
from design3d.parts.fasteners.screws import HEAD_CHAMFER_RATIO, THREAD_HEIGHT_RATIO
from design3d.shells import ClosedShell3D


def chamfer_volume(radius: float, size: float) -> float:
    """Volume removed by a 45° chamfer of a given size on a circular edge of a given radius (Pappus theorem)."""
    return 2 * math.pi * (radius - size / 3) * 0.5 * size**2


class TestSocketHeadCapScrew(unittest.TestCase):
    def setUp(self):
        self.screw = SocketHeadCapScrew("M8", 0.03, "12.9")
        # ISO 4762 M8: dk = 13 mm, k = 8 mm, s = 6 mm, t = 4 mm, P = 1.25 mm
        self.envelope_volume = math.pi / 4 * (0.013**2 * 0.008 + 0.008**2 * 0.03)

    def test_dimensions(self):
        self.assertAlmostEqual(self.screw.nominal_diameter, 0.008)
        self.assertAlmostEqual(self.screw.pitch, 0.00125)
        self.assertAlmostEqual(self.screw.head_diameter, 0.013)
        self.assertAlmostEqual(self.screw.head_height, 0.008)
        self.assertAlmostEqual(self.screw.socket_size, 0.006)
        self.assertAlmostEqual(self.screw.socket_depth, 0.004)
        self.assertIs(self.screw.material, get_material("34CrNiMo6"))
        self.assertIs(SocketHeadCapScrew("M8", 0.03, "A4-70").material, get_material("1.4404"))

    def test_thread_length(self):
        # Fully threaded when shorter than the reference thread length b = 28 mm
        self.assertAlmostEqual(SocketHeadCapScrew("M8", 0.02).thread_length, 0.02)
        self.assertAlmostEqual(self.screw.thread_length, 0.028)
        # ISO 4762 gives a single thread length by size, b = 2 d + 12 mm, for the long screws too
        self.assertAlmostEqual(SocketHeadCapScrew("M20", 0.15).thread_length, 0.052)

    def test_standard_lengths(self):
        lengths = SocketHeadCapScrew.standard_lengths("M8")
        self.assertAlmostEqual(lengths[0], 0.012)
        self.assertAlmostEqual(lengths[-1], 0.08)
        self.assertEqual(lengths, sorted(lengths))

    def test_invalid_parameters(self):
        with self.assertRaises(ValueError) as context:
            SocketHeadCapScrew("M7", 0.03)
        self.assertIn("M8", str(context.exception))
        with self.assertRaises(ValueError):
            SocketHeadCapScrew("M8", 0.03, "5.6")
        with self.assertRaises(ValueError):
            SocketHeadCapScrew("M8", -0.03, standard_length_only=False)
        with self.assertRaises(ValueError) as context:
            SocketHeadCapScrew("M8", 0.032)
        self.assertIn("standard_length_only=False", str(context.exception))
        self.assertAlmostEqual(SocketHeadCapScrew("M8", 0.032, standard_length_only=False).length, 0.032)

    def test_designation(self):
        self.assertEqual(self.screw.designation, "ISO 4762 - M8 x 30 - 12.9")
        self.assertEqual(SocketHeadCapScrew("M1.6", 0.0025).designation, "ISO 4762 - M1.6 x 2.5 - 8.8")

    def test_from_designation(self):
        for designation in ("M8 x 30 - 12.9", "M8x30-12.9", "ISO 4762 - M8 x 30 - 12.9", " iso 4762 m8×30 - 12.9"):
            with self.subTest(designation=designation):
                screw = SocketHeadCapScrew.from_designation(designation)
                self.assertEqual(screw.designation, self.screw.designation)
        screw = SocketHeadCapScrew.from_designation("M2.5x4", detail_level=DetailLevel.ENVELOPE, name="Cover screw")
        self.assertEqual((screw.size, screw.property_class, screw.name), ("M2.5", "8.8", "Cover screw"))
        self.assertIs(screw.detail_level, DetailLevel.ENVELOPE)
        with self.assertRaises(ValueError):
            SocketHeadCapScrew.from_designation("8 x 30")

    def test_interfaces(self):
        self.assertEqual(list(self.screw.interfaces), ["head_bearing", "head_top", "tip", "shank", "thread"])
        self.assertAlmostEqual(self.screw.interface("head_top").frame.w.z, -1.0)
        thread = self.screw.interface("thread")
        self.assertEqual((thread.size, thread.side), ("M8", Side.EXTERNAL))
        # Thread of b = 28 mm on an M8 x 30, ending at the tip
        self.assertAlmostEqual(thread.frame.origin.z, 0.002)
        self.assertAlmostEqual(thread.length, 0.028)
        self.assertAlmostEqual(self.screw.interface("shank").diameter, 0.008)
        self.assertTrue(self.screw.interface("head_top").frame.origin.is_close(design3d.Point3D(0.0, 0.0, -0.008)))
        self.assertTrue(self.screw.interface("tip").frame.origin.is_close(design3d.Point3D(0.0, 0.0, 0.03)))

    def test_placement_in_hole(self):
        # Hole entering a plate along -x from its face at x = 0.1: the tip of the screw goes in the plate
        hole_entry = design3d.Frame3D(design3d.Point3D(0.1, 0.0, 0.0), design3d.Y3D, design3d.Z3D, -design3d.X3D)
        placement = self.screw.placement("head_bearing", hole_entry)
        self.assertTrue(self.screw.interface_frame("tip", placement).origin.is_close(design3d.Point3D(0.07, 0.0, 0.0)))
        bounding_box = self.screw.placed(placement).bounding_box
        self.assertAlmostEqual(bounding_box.xmin, 0.07, 6)
        self.assertAlmostEqual(bounding_box.xmax, 0.108, 6)

    def test_envelope(self):
        screw = SocketHeadCapScrew("M8", 0.03, detail_level=DetailLevel.ENVELOPE)
        self.assertAlmostEqual(screw.volume() / self.envelope_volume, 1.0, 4)
        self.assertAlmostEqual(screw.mass(), screw.volume() * get_material("C45").density)

    def test_simplified(self):
        expected_volume = (
            self.envelope_volume
            - chamfer_volume(0.0065, HEAD_CHAMFER_RATIO * 0.008)
            - chamfer_volume(0.004, THREAD_HEIGHT_RATIO * 0.00125)
        )
        self.assertAlmostEqual(self.screw.volume() / expected_volume, 1.0, 4)

    def test_detailed(self):
        screw = SocketHeadCapScrew("M8", 0.03, detail_level=DetailLevel.DETAILED)
        # Hexagon of 6 mm across flats, 4 mm deep
        socket_volume = math.sqrt(3) / 2 * 0.006**2 * 0.004
        expected_volume = (
            self.envelope_volume
            - chamfer_volume(0.0065, HEAD_CHAMFER_RATIO * 0.008)
            - chamfer_volume(0.004, THREAD_HEIGHT_RATIO * 0.00125)
            - socket_volume
        )
        self.assertAlmostEqual(screw.volume() / expected_volume, 1.0, 4)

    def test_detailed_shell(self):
        # One shell holding the socket, with no internal face
        screw = SocketHeadCapScrew("M8", 0.03, detail_level=DetailLevel.DETAILED)
        self.assertIsInstance(screw.solid, ClosedShell3D)
        self.assertFalse(screw.solid.point_inside(design3d.Point3D(0.0, 0.0, -0.006)))
        self.assertTrue(screw.solid.point_inside(design3d.Point3D(0.0, 0.0, -0.002)))
        self.assertTrue(screw.solid.point_inside(design3d.Point3D(0.005, 0.0, -0.006)))
        # The volume of the triangulated shell is the one of the screw, but for the facets of the cylinders
        self.assertAlmostEqual(screw.solid.volume() / screw.volume(), 1.0, delta=0.01)
        # The 18 edges of the socket are each shared by two faces
        edges_count = Counter()
        for face in screw.solid.faces:
            for contour in [face.outer_contour3d, *face.inner_contours3d]:
                for edge in contour.primitives:
                    middle = edge.middle_point()
                    if middle.z < -0.0039 and math.hypot(middle.x, middle.y) < 0.0036:
                        edges_count[(round(middle.x, 7), round(middle.y, 7), round(middle.z, 7))] += 1
        self.assertEqual(len(edges_count), 18)
        self.assertEqual(set(edges_count.values()), {2})

    def test_all_sizes(self):
        for (
            size,
            (_, head_diameter, head_height, *_),
        ) in iso_4762.DIMENSIONS.items():
            with self.subTest(size=size):
                length = SocketHeadCapScrew.standard_lengths(size)[0]
                screw = SocketHeadCapScrew(size, length, detail_level=DetailLevel.DETAILED)
                bounding_box = screw.bounding_box
                self.assertAlmostEqual(bounding_box.zmin, -1e-3 * head_height, 9)
                self.assertAlmostEqual(bounding_box.zmax, length, 9)
                self.assertAlmostEqual(bounding_box.xmax, 0.5e-3 * head_diameter, 9)

    def test_to_step(self):
        model = VolumeModel([self.screw])
        with tempfile.TemporaryDirectory() as directory:
            filepath = os.path.join(directory, "screw.step")
            model.to_step(filepath)
            self.assertGreater(os.path.getsize(filepath), 0)


class TestHexagonHeadBolt(unittest.TestCase):
    def test_dimensions(self):
        bolt = HexagonHeadBolt("M20", 0.1, "10.9")
        self.assertEqual(bolt.designation, "ISO 4014 - M20 x 100 - 10.9")
        self.assertAlmostEqual(bolt.width_across_flats, 0.03)
        self.assertAlmostEqual(bolt.head_height, 0.0125)
        self.assertEqual(list(bolt.interfaces), ["head_bearing", "head_top", "tip", "shank", "thread"])
        self.assertEqual(HexagonHeadBolt.from_designation("iso 4014 - M20x100 - 10.9").designation, bolt.designation)
        with self.assertRaises(ValueError):
            HexagonHeadBolt.from_designation("ISO 4762 - M20 x 100")

    def test_thread_length(self):
        # b = 46 mm for M20 up to 125 mm, 52 mm up to 200 mm, and 73 mm for M24 above
        for size, length, thread_length in (("M20", 0.12, 0.046), ("M20", 0.2, 0.052), ("M24", 0.22, 0.073)):
            with self.subTest(size=size, length=length):
                self.assertAlmostEqual(HexagonHeadBolt(size, length).thread_length, thread_length)

    def test_solid(self):
        for size in HexagonHeadBolt.DIMENSIONS:
            with self.subTest(size=size):
                length = HexagonHeadBolt.standard_lengths(size)[0]
                bolt = HexagonHeadBolt(size, length)
                # Hexagonal head and shank in one shell, with no face between them
                self.assertAlmostEqual(bolt.bounding_box.zmin, -bolt.head_height)
                self.assertAlmostEqual(bolt.bounding_box.zmax, length)
                self.assertAlmostEqual(bolt.bounding_box.xmax, 0.5 * bolt.width_across_corners)
                head = math.sqrt(3) / 2 * bolt.width_across_flats**2 * bolt.head_height
                shank = math.pi / 4 * bolt.nominal_diameter**2 * length
                self.assertAlmostEqual(bolt.volume() / (head + shank), 1.0, delta=0.01)
                self.assertAlmostEqual(bolt.solid.volume() / bolt.volume(), 1.0, delta=0.01)
                envelope = HexagonHeadBolt(size, length, detail_level=DetailLevel.ENVELOPE)
                self.assertGreater(envelope.volume(), bolt.volume())

    def test_head_and_shank_joined(self):
        bolt = HexagonHeadBolt("M20", 0.1)
        for z in (-0.006, -1e-5, 1e-5, 0.05):
            self.assertTrue(bolt.solid.point_inside(design3d.Point3D(0.001, 0.002, z)))
        self.assertFalse(bolt.solid.point_inside(design3d.Point3D(0.012, 0.001, 0.001)))


if __name__ == "__main__":
    unittest.main()
