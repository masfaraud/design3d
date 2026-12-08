import math
import unittest

import design3d
from design3d.core import Assembly
from design3d.parts import DetailLevel, Interface, Material, StandardPart, get_material
from design3d.primitives3d import Block


class Cube(StandardPart):
    """Minimal standard part to test the contract: a cube of a given side, centered on its local frame."""

    standard = "TEST 1"

    def __init__(self, side: float, **kwargs):
        StandardPart.__init__(self, **kwargs)
        self.side = side

    @property
    def designation(self) -> str:
        return f"{self.standard} - {1e3 * self.side:g}"

    def _interfaces(self):
        return [
            Interface("bottom", design3d.OXYZ.translation(design3d.Vector3D(0.0, 0.0, -0.5 * self.side))),
            Interface("top", design3d.OXYZ.translation(design3d.Vector3D(0.0, 0.0, 0.5 * self.side))),
        ]

    def _solids(self):
        frame = design3d.Frame3D(
            design3d.O3D, self.side * design3d.X3D, self.side * design3d.Y3D, self.side * design3d.Z3D
        )
        return [Block(frame)]


class TestDetailLevel(unittest.TestCase):
    def test_order(self):
        self.assertLess(DetailLevel.ENVELOPE, DetailLevel.SIMPLIFIED)
        self.assertLess(DetailLevel.SIMPLIFIED, DetailLevel.DETAILED)

    def test_from_int(self):
        self.assertIs(Cube(0.01, detail_level=2).detail_level, DetailLevel.DETAILED)


class TestStandardPart(unittest.TestCase):
    def setUp(self):
        self.cube = Cube(0.02)

    def test_name(self):
        self.assertEqual(self.cube.name, "TEST 1 - 20")
        self.assertEqual(Cube(0.02, name="Spacer").name, "Spacer")
        self.assertEqual(repr(self.cube), "Cube('TEST 1 - 20', detail_level=SIMPLIFIED)")

    def test_interface(self):
        self.assertEqual(list(self.cube.interfaces), ["bottom", "top"])
        self.assertTrue(self.cube.interface("top").frame.origin.is_close(design3d.Point3D(0.0, 0.0, 0.01)))

    def test_unknown_interface(self):
        with self.assertRaises(KeyError) as context:
            self.cube.interface("side")
        self.assertIn("available: bottom, top", str(context.exception))

    def test_placement(self):
        # Target frame rotated and translated: the interface placed on it must coincide with it
        target = design3d.Frame3D(design3d.Point3D(1.0, 2.0, 3.0), design3d.Y3D, design3d.Z3D, design3d.X3D).rotation(
            design3d.Point3D(1.0, 2.0, 3.0), design3d.Vector3D(1.0, 1.0, 0.0).unit_vector(), 0.3
        )
        placement = self.cube.placement("bottom", target)
        self.assertTrue(self.cube.interface_frame("bottom", placement).is_close(target))
        # The center of the cube is half a side along the w axis of the target
        self.assertTrue(placement.origin.is_close(target.origin + 0.01 * target.w))

    def test_solids(self):
        solids = self.cube.solids
        self.assertIs(solids, self.cube.solids)
        steel = get_material("S235JR")
        self.assertIs(self.cube.material, steel)
        self.assertEqual(solids[0].color, steel.color)
        self.assertTrue(all(face.color == steel.color for face in solids[0].faces))
        self.assertEqual(solids[0].name, "TEST 1 - 20")

    def test_volume_mass(self):
        self.assertAlmostEqual(self.cube.volume(), 8e-6)
        self.assertAlmostEqual(self.cube.mass(), 8e-6 * 7850.0)
        aluminium = Material("Aluminium", 2700.0, (0.8, 0.8, 0.82))
        self.assertAlmostEqual(Cube(0.02, material=aluminium).mass(), 8e-6 * 2700.0)

    def test_assembly(self):
        placement = self.cube.placement("bottom", design3d.OXYZ)
        assembly = self.cube.assembly(placement)
        self.assertIsInstance(assembly, Assembly)
        self.assertEqual(assembly.name, "TEST 1 - 20")
        bounding_box = assembly.bounding_box
        self.assertTrue(math.isclose(bounding_box.zmin, 0.0, abs_tol=1e-9))
        self.assertTrue(math.isclose(bounding_box.zmax, 0.02, abs_tol=1e-9))


if __name__ == "__main__":
    unittest.main()
