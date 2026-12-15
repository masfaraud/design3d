import math
import os
import tempfile
import unittest

import design3d
from design3d import curves, edges, primitives3d, wires
from design3d.core import Assembly, VolumeModel
from design3d.parts import CylinderInterface, Interface, MateSolver, Part, PlaneInterface, Side, axial_frame
from design3d.parts.fasteners import HexagonNut, PlainWasher, SocketHeadCapScrew

PLATE_THICKNESS = 0.01


def cube() -> primitives3d.Block:
    """Cube of 10 mm, for the parts whose shape does not matter."""
    return primitives3d.Block(
        design3d.Frame3D(design3d.O3D, *(0.01 * axis for axis in (design3d.X3D, design3d.Y3D, design3d.Z3D)))
    )


class HoledPlate(Part):
    """
    Plate of 60 x 40 x 10 mm with a clearance hole of 9 mm for M8 (ISO 273, medium series), as designed by a user.

    The hole is centered on the local frame, the plate lying between z = 0 and z = 10 mm. The origin of the top face
    interface can be moved away from the hole: any point of the face defines the plane.
    """

    def __init__(self, top_origin: tuple[float, float] = (0.0, 0.0)):
        rectangle = wires.ClosedPolygon2D(
            [design3d.Point2D(x, y) for x, y in ((-0.03, -0.02), (0.03, -0.02), (0.03, 0.02), (-0.03, 0.02))]
        )
        hole = wires.Contour2D([edges.FullArc2D.from_curve(curves.Circle2D(design3d.OXY, 0.0045))])
        solid = primitives3d.ExtrudedProfile(design3d.OXYZ, rectangle, [hole], PLATE_THICKNESS)
        top_frame = axial_frame(PLATE_THICKNESS).translation(design3d.Vector3D(*top_origin, 0.0))
        interfaces = [
            PlaneInterface("top", top_frame, "Top face"),
            PlaneInterface("bottom", axial_frame(0.0, reverse=True), "Bottom face"),
            CylinderInterface("hole", axial_frame(0.0), diameter=0.009, length=PLATE_THICKNESS, side=Side.INTERNAL),
        ]
        super().__init__(solid, interfaces, name="Plate")


def bolted_plate(screw_length: float, plate: Part = None, plate_placement=design3d.OXYZ):
    """Screw, two washers and a nut through the hole of the plate, the head on the top face."""
    plate = plate or HoledPlate()
    screw = SocketHeadCapScrew("M8", screw_length)
    head_washer, nut_washer, nut = PlainWasher("M8"), PlainWasher("M8"), HexagonNut("M8")
    solver = MateSolver()
    solver.fix(plate, plate_placement)
    solver.mate(screw, "shank", plate, "hole")
    solver.mate(screw, "head_bearing", head_washer, "face_b")
    solver.mate(head_washer, "face_a", plate, "top")
    solver.mate(head_washer, "bore", screw, "shank")
    solver.mate(nut_washer, "face_a", plate, "bottom")
    solver.mate(nut_washer, "bore", screw, "shank")
    solver.mate(nut, "thread", screw, "thread")
    solver.mate(nut, "face_a", nut_washer, "face_b")
    return solver, (plate, screw, head_washer, nut_washer, nut)


class TestBoltedPlate(unittest.TestCase):
    def check_stack(self, solution, parts, frame=design3d.OXYZ):
        """Checks the positions of the parts along the axis of the hole, given in the frame of the plate."""
        _, screw, head_washer, nut_washer, nut = parts
        expected = {
            (screw, "head_bearing"): PLATE_THICKNESS + 0.0016,
            (head_washer, "face_a"): PLATE_THICKNESS,
            (nut_washer, "face_a"): 0.0,
            (nut, "face_a"): -0.0016,
            (nut, "face_b"): -0.0016 - 0.0068,
            (screw, "tip"): PLATE_THICKNESS + 0.0016 - screw.length,
        }
        for (part, interface_name), z in expected.items():
            with self.subTest(part=part.name, interface=interface_name):
                interface_frame = solution.interface_frame(part, interface_name)
                expected_origin = frame.local_to_global_coordinates(design3d.Point3D(0.0, 0.0, z))
                self.assertTrue(interface_frame.origin.is_close(expected_origin, 1e-9), interface_frame.origin)
        # The screw points down, from its head on the top face to its tip under the nut
        self.assertTrue(solution.placement(screw).w.is_close(-frame.w, 1e-9))

    def test_bolted_plate(self):
        solver, parts = bolted_plate(0.025)
        solution = solver.solve()
        self.assertTrue(solution.converged)
        self.assertEqual(solution.issues, [])
        # Rotations of the screw, the two washers and the nut around the axis
        self.assertEqual(solution.free_degrees_of_freedom, 4)
        self.check_stack(solution, parts)

    def test_assembly(self):
        # The result is an assembly of the parts at their placements, not of moved shells
        solver, parts = bolted_plate(0.025)
        solution = solver.solve()
        assembly = solution.assembly("Bolted plate")
        self.assertIsInstance(assembly, Assembly)
        self.assertEqual({id(part) for part in assembly.components}, {id(part) for part in parts})
        self.assertEqual(assembly.positions, solution.placements)
        # From the tip of the screw to the top of its head
        self.assertAlmostEqual(assembly.bounding_box.zmin, 0.0116 - 0.025, 9)
        self.assertAlmostEqual(assembly.bounding_box.zmax, 0.0116 + 0.008, 9)

    def test_initial_guess_away(self):
        # The top face interface is away from the hole: the propagation places the head washer off the axis, and
        # the solver must bring it, the screw, the other washer and the nut back on the axis of the hole
        plate_placement = design3d.Frame3D(
            design3d.Point3D(0.1, -0.2, 0.3), design3d.Y3D, design3d.Z3D, design3d.X3D
        ).rotation(design3d.Point3D(0.1, -0.2, 0.3), design3d.Vector3D(1.0, 2.0, 3.0).unit_vector(), 0.7)
        solver, parts = bolted_plate(0.025, HoledPlate(top_origin=(0.02, 0.01)), plate_placement)
        solution = solver.solve()
        self.assertTrue(solution.converged, solution.issues)
        self.check_stack(solution, parts, plate_placement)

    def test_short_screw(self):
        # Grip of 13.2 mm, the M8 x 16 screw leaves 2.8 mm of thread for the 6.8 mm high nut
        solver, parts = bolted_plate(0.016)
        solution = solver.solve()
        self.assertTrue(solution.converged)
        self.assertEqual(len(solution.issues), 1)
        self.assertIn("Thread not fully engaged", solution.issues[0])
        self.assertIn("2.8 mm engaged out of 6.8 mm", solution.issues[0])

    def test_to_step(self):
        solver, _ = bolted_plate(0.025)
        model = VolumeModel([solver.solve().assembly("Bolted plate")])
        with tempfile.TemporaryDirectory() as directory:
            filepath = os.path.join(directory, "bolted_plate.step")
            model.to_step(filepath)
            self.assertGreater(os.path.getsize(filepath), 0)


class TestMateSolver(unittest.TestCase):
    def test_incompatible_mate(self):
        solver = MateSolver()
        with self.assertRaises(ValueError) as context:
            solver.mate(HexagonNut("M10"), "thread", SocketHeadCapScrew("M8", 0.03), "thread")
        self.assertIn("Different thread sizes: M10 and M8", str(context.exception))
        self.assertEqual(solver.parts, [])
        screw = SocketHeadCapScrew("M8", 0.03)
        with self.assertRaises(ValueError):
            solver.mate(screw, "tip", screw, "head_top")

    def test_no_fixed_part(self):
        # The first part stays at the origin
        nut, washer = HexagonNut("M8"), PlainWasher("M8")
        solver = MateSolver()
        solver.mate(washer, "face_b", nut, "face_a")
        with self.assertRaises(ValueError) as context:
            solver.mate(washer, "bore", nut, "thread")
        self.assertIn("both internal", str(context.exception))
        solution = solver.solve()
        self.assertTrue(solution.placement(washer).is_close(design3d.OXYZ))
        self.assertTrue(solution.interface_frame(nut, "face_a").origin.is_close(design3d.Point3D(0.0, 0.0, 0.0016)))
        # Planar joint only: the nut slides and turns on the washer
        self.assertEqual(solution.free_degrees_of_freedom, 3)

    def test_rigid_mate_and_unconnected_part(self):
        support, block, alone = (
            Part(
                cube(), [Interface("frame", design3d.OXYZ.translation(design3d.Vector3D(0.0, 0.0, offset)))], name=name
            )
            for name, offset in (("Support", 0.1), ("Block", -0.05), ("Alone", 0.0))
        )
        solver = MateSolver()
        solver.fix(support)
        solver.mate(block, "frame", support, "frame")
        solver.add(alone)
        solution = solver.solve()
        self.assertTrue(solution.converged)
        self.assertTrue(solution.placement(block).origin.is_close(design3d.Point3D(0.0, 0.0, 0.15)))
        self.assertEqual(solution.free_degrees_of_freedom, 6)
        self.assertIn("Alone is not connected", solution.issues[0])
        with self.assertRaises(KeyError):
            solution.placement(Part(cube(), name="Other"))

    def test_rotated_rigid_mate(self):
        # Initial guess exact: the solver keeps it
        target = design3d.OXYZ.rotation(design3d.O3D, design3d.X3D, 0.5 * math.pi)
        support = Part(cube(), [Interface("frame", target)], name="Support")
        block = Part(cube(), [Interface("frame", design3d.OXYZ)], name="Block")
        solver = MateSolver()
        solver.fix(support)
        solver.mate(support, "frame", block, "frame")
        solution = solver.solve()
        self.assertTrue(solution.placement(block).is_close(target))
        self.assertEqual(solution.free_degrees_of_freedom, 0)


if __name__ == "__main__":
    unittest.main()
