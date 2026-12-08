import unittest

import design3d
from design3d.parts.interfaces import (
    CylinderInterface,
    Interface,
    JointType,
    PlaneInterface,
    Side,
    ThreadInterface,
    axial_frame,
    check_compatibility,
)


def thread(side: Side, size: str = "M8", pitch: float = 0.00125, right_hand: bool = True) -> ThreadInterface:
    diameter = 1e-3 * float(size[1:])
    return ThreadInterface(
        "thread", axial_frame(0.0), size=size, diameter=diameter, pitch=pitch, length=0.01, side=side,
        right_hand=right_hand,
    )  # fmt: skip


def cylinder(side: Side, diameter: float) -> CylinderInterface:
    return CylinderInterface("cylinder", axial_frame(0.0), diameter=diameter, length=0.01, side=side)


class TestAxialFrame(unittest.TestCase):
    def test_frames(self):
        frame = axial_frame(0.01)
        self.assertTrue(frame.origin.is_close(design3d.Point3D(0.0, 0.0, 0.01)))
        self.assertTrue(frame.w.is_close(design3d.Z3D))
        reversed_frame = axial_frame(0.01, reverse=True)
        self.assertTrue(reversed_frame.w.is_close(-design3d.Z3D))
        # Direct frame: u x v = w
        self.assertTrue(reversed_frame.u.cross(reversed_frame.v).is_close(reversed_frame.w))


class TestCompatibility(unittest.TestCase):
    def test_threads(self):
        compatibility = check_compatibility(thread(Side.EXTERNAL), thread(Side.INTERNAL))
        self.assertTrue(compatibility.compatible)
        self.assertEqual(compatibility.joint, JointType.HELICAL)
        self.assertEqual(compatibility.joint.degrees_of_freedom, 1)

    def test_incompatible_threads(self):
        cases = {
            "both external": (thread(Side.EXTERNAL), thread(Side.EXTERNAL)),
            "Different thread sizes": (thread(Side.EXTERNAL), thread(Side.INTERNAL, "M10", 0.00125)),
            "Different pitches": (thread(Side.EXTERNAL), thread(Side.INTERNAL, pitch=0.001)),
            "Different thread hands": (thread(Side.EXTERNAL), thread(Side.INTERNAL, right_hand=False)),
        }
        for message, (interface1, interface2) in cases.items():
            with self.subTest(message=message):
                compatibility = check_compatibility(interface1, interface2)
                self.assertFalse(compatibility.compatible)
                self.assertIn(message, " ".join(compatibility.messages))

    def test_cylinders(self):
        compatibility = check_compatibility(cylinder(Side.INTERNAL, 0.009), cylinder(Side.EXTERNAL, 0.008))
        self.assertEqual(compatibility.joint, JointType.CYLINDRICAL)
        self.assertEqual(compatibility.messages, ["Diametral clearance 1 mm"])
        too_large = check_compatibility(cylinder(Side.EXTERNAL, 0.01), cylinder(Side.INTERNAL, 0.009))
        self.assertFalse(too_large.compatible)
        self.assertIn("is larger than", too_large.messages[0])
        self.assertFalse(check_compatibility(cylinder(Side.INTERNAL, 0.01), cylinder(Side.INTERNAL, 0.01)).compatible)

    def test_thread_in_cylinder(self):
        # A screw in a clearance hole
        compatibility = check_compatibility(thread(Side.EXTERNAL), cylinder(Side.INTERNAL, 0.009))
        self.assertEqual(compatibility.joint, JointType.CYLINDRICAL)

    def test_planes_and_frames(self):
        plane = PlaneInterface("face", axial_frame(0.0))
        frame = Interface("frame", design3d.OXYZ)
        self.assertEqual(check_compatibility(plane, plane).joint, JointType.PLANAR)
        self.assertEqual(check_compatibility(frame, frame).joint, JointType.RIGID)
        compatibility = check_compatibility(plane, cylinder(Side.INTERNAL, 0.01))
        self.assertFalse(compatibility.compatible)
        self.assertIn("cannot mate", compatibility.messages[0])
        self.assertFalse(check_compatibility(frame, plane).compatible)


if __name__ == "__main__":
    unittest.main()
