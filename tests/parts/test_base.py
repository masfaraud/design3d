import io
import re
import unittest

import matplotlib.pyplot as plt

import design3d
from design3d.core import Assembly, VolumeModel
from design3d.parts import DetailLevel, Interface, Material, Part, StandardPart, get_material
from design3d.primitives3d import Block


class Cube(StandardPart):
    """Minimal standard part to test the contract: a cube of a given side, centered on its local frame."""

    standard = "TEST 1"

    def __init__(self, side: float, **kwargs):
        self.side = side
        frame = design3d.Frame3D(design3d.O3D, side * design3d.X3D, side * design3d.Y3D, side * design3d.Z3D)
        interfaces = [
            Interface("bottom", design3d.OXYZ.translation(design3d.Vector3D(0.0, 0.0, -0.5 * side))),
            Interface("top", design3d.OXYZ.translation(design3d.Vector3D(0.0, 0.0, 0.5 * side))),
        ]
        StandardPart.__init__(self, Block(frame), interfaces, **kwargs)

    @property
    def designation(self) -> str:
        return f"{self.standard} - {1e3 * self.side:g}"


class TestDetailLevel(unittest.TestCase):
    def test_order(self):
        self.assertLess(DetailLevel.ENVELOPE, DetailLevel.SIMPLIFIED)
        self.assertLess(DetailLevel.SIMPLIFIED, DetailLevel.DETAILED)

    def test_from_int(self):
        self.assertIs(Cube(0.01, detail_level=2).detail_level, DetailLevel.DETAILED)


class Spacer(Part):
    """Part designed by a user, without interfaces nor designation of its own."""

    def __init__(self, length: float, name: str = ""):
        self.length = length
        frame = design3d.Frame3D(design3d.O3D, 0.01 * design3d.X3D, 0.01 * design3d.Y3D, length * design3d.Z3D)
        super().__init__(Block(frame), name=name)


class TestPart(unittest.TestCase):
    def test_from_solid(self):
        solid = Block(design3d.OXYZ)
        part = Part(solid, [Interface("center", design3d.OXYZ)], material=get_material("C45"), name="Cover")
        self.assertIs(part.solid, solid)
        self.assertEqual((part.name, part.designation, solid.name), ("Cover",) * 3)
        self.assertEqual(solid.color, get_material("C45").color)
        self.assertEqual(list(part.interfaces), ["center"])
        self.assertEqual(repr(part), "Part('Cover')")

    def test_subclass(self):
        spacer = Spacer(0.02)
        self.assertEqual((spacer.name, spacer.designation), ("Spacer", "Spacer"))
        self.assertEqual(spacer.interfaces, {})
        self.assertAlmostEqual(spacer.mass(), 2e-6 * 7850.0)
        placed = spacer.placed(design3d.OXYZ.translation(design3d.Vector3D(1.0, 0.0, 0.0)))
        self.assertIsInstance(placed, Spacer)
        self.assertEqual(placed.length, 0.02)
        self.assertAlmostEqual(placed.bounding_box.xmax, 1.005)

    def test_rename(self):
        # The solid follows the name of the part, as it is written in the STEP files
        spacer = Spacer(0.02)
        spacer.name = "Left spacer"
        self.assertEqual(spacer.solid.name, "Left spacer")

    def test_standard_part_needs_a_designation(self):
        with self.assertRaises(TypeError):
            StandardPart(Block(design3d.OXYZ), [])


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

    def test_solid(self):
        solid = self.cube.solid
        steel = get_material("S235JR")
        self.assertIs(self.cube.material, steel)
        self.assertEqual(solid.color, steel.color)
        self.assertTrue(all(face.color == steel.color for face in solid.faces))
        self.assertEqual(solid.name, "TEST 1 - 20")

    def test_volume_mass(self):
        self.assertAlmostEqual(self.cube.volume(), 8e-6)
        self.assertAlmostEqual(self.cube.mass(), 8e-6 * 7850.0)
        aluminium = Material("Aluminium", 2700.0, (0.8, 0.8, 0.82))
        self.assertAlmostEqual(Cube(0.02, material=aluminium).mass(), 8e-6 * 2700.0)

    def test_placed(self):
        # The solid and the interfaces move together, the designation, material and color are kept
        target = design3d.Frame3D(design3d.Point3D(1.0, 2.0, 3.0), design3d.Y3D, design3d.Z3D, design3d.X3D)
        placed = self.cube.placed(self.cube.placement("bottom", target))
        self.assertIsInstance(placed, Cube)
        self.assertTrue(placed.interface("bottom").frame.is_close(target))
        self.assertAlmostEqual(placed.bounding_box.xmin, 1.0)
        self.assertAlmostEqual(placed.bounding_box.xmax, 1.02)
        self.assertEqual(placed.designation, self.cube.designation)
        self.assertEqual(placed.solid.color, self.cube.material.color)
        self.assertAlmostEqual(placed.mass(), self.cube.mass())
        # The part itself is not moved
        self.assertAlmostEqual(self.cube.bounding_box.xmax, 0.01)
        self.assertTrue(self.cube.interface("bottom").frame.origin.is_close(design3d.Point3D(0.0, 0.0, -0.01)))

    def test_in_assembly(self):
        # A part is a component of an assembly as a shell is, and stays a part once placed
        placement = design3d.OXYZ.translation(design3d.Vector3D(0.1, 0.0, 0.0))
        assembly = Assembly([self.cube, self.cube], [design3d.OXYZ, placement], name="Cubes")
        self.assertIsInstance(assembly.primitives[1], Cube)
        self.assertAlmostEqual(assembly.bounding_box.xmax, 0.11)
        model = VolumeModel([assembly, self.cube])
        self.assertEqual(len(model.get_shells()), 3)
        self.assertAlmostEqual(sum(shell.volume() for shell in model.get_shells()), 3 * 8e-6)
        tree = model.babylon_data()["tree"]
        self.assertEqual([node["name"] for node in tree[0]["children"]], ["TEST 1 - 20"] * 2)

    def test_to_step(self):
        # The entity numbers are unique, and the position of the part is written in the assembly
        placement = design3d.OXYZ.translation(design3d.Vector3D(0.125, 0.0, 0.0))
        for primitive in (self.cube, Assembly([self.cube], [placement], name="Cubes")):
            with self.subTest(primitive=primitive.name):
                stream = io.StringIO()
                VolumeModel([primitive]).to_step_stream(stream)
                content = stream.getvalue()
                numbers = re.findall(r"^#(\d+) =", content, re.MULTILINE)
                self.assertEqual(len(numbers), len(set(numbers)))
                self.assertEqual(content.count("MANIFOLD_SOLID_BREP"), 1)
                self.assertIn("TEST 1 - 20", content)

    def test_plot(self):
        self.addCleanup(plt.close, "all")
        self.assertIsNotNone(self.cube.plot())


if __name__ == "__main__":
    unittest.main()
