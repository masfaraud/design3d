"""
Tests for RevolvedProfile.
"""

import io
import math
import unittest

import design3d
import design3d.step
from design3d import wires
from design3d.core import VolumeModel
from design3d.primitives3d import RevolvedProfile


class TestRevolvedProfile(unittest.TestCase):
    def setUp(self):
        # Trapezoidal section away from the axis: its slanted sides give conical faces whose apex is not on the
        # revolution axis, hence a non-zero ref_radius.
        contour = wires.ClosedPolygon2D(
            [
                design3d.Point2D(-0.1, 0.25),
                design3d.Point2D(0.0, 0.2),
                design3d.Point2D(0.0, 0.15),
                design3d.Point2D(-0.1, 0.18),
            ]
        )
        frame = design3d.Frame3D(design3d.O3D, design3d.X3D, design3d.Z3D, -design3d.Y3D)
        self.profile = RevolvedProfile(frame, contour, design3d.O3D, design3d.X3D, angle=math.pi)

    @staticmethod
    def _rectangle(u_min, u_max, v_min, v_max):
        return wires.ClosedPolygon2D(
            [
                design3d.Point2D(u_min, v_min),
                design3d.Point2D(u_max, v_min),
                design3d.Point2D(u_max, v_max),
                design3d.Point2D(u_min, v_max),
            ]
        )

    def test_volume_cylinder(self):
        radius, height = 0.05, 0.1
        frame = design3d.Frame3D(design3d.O3D, design3d.X3D, design3d.Z3D, -design3d.Y3D)
        profile = RevolvedProfile(frame, self._rectangle(0.0, radius, 0.0, height), design3d.O3D, design3d.Z3D)
        self.assertAlmostEqual(profile.volume(), math.pi * radius**2 * height)

    def test_volume_ring(self):
        # Section away from the axis: Pappus theorem, volume = angle * centroid radius * section area
        r_in, r_out, height = 0.1, 0.15, 0.1
        frame = design3d.Frame3D(design3d.O3D, design3d.X3D, design3d.Z3D, -design3d.Y3D)
        contour = self._rectangle(r_in, r_out, 0.0, height)
        profile = RevolvedProfile(frame, contour, design3d.O3D, design3d.Z3D)
        self.assertAlmostEqual(profile.volume(), math.pi * (r_out**2 - r_in**2) * height)
        half_profile = RevolvedProfile(frame, contour, design3d.O3D, design3d.Z3D, angle=math.pi)
        self.assertAlmostEqual(half_profile.volume(), 0.5 * math.pi * (r_out**2 - r_in**2) * height)
        # A negative angle revolves the other way, and gives the same positive volume
        half_profile = RevolvedProfile(frame, contour, design3d.O3D, design3d.Z3D, angle=-math.pi)
        self.assertAlmostEqual(half_profile.volume(), 0.5 * math.pi * (r_out**2 - r_in**2) * height)

    def test_volume_frame_origin_off_axis(self):
        # The contour frame origin is not on the revolution axis: the section spans radii 0.2 to 0.25
        r_in, r_out, height = 0.2, 0.25, 0.1
        frame = design3d.Frame3D(design3d.Point3D(r_in, 0.0, 0.3), design3d.X3D, design3d.Z3D, -design3d.Y3D)
        axis_point = design3d.Point3D(0.0, 0.0, -0.4)
        profile = RevolvedProfile(frame, self._rectangle(0.0, r_out - r_in, 0.0, height), axis_point, design3d.Z3D)
        self.assertAlmostEqual(profile.volume(), math.pi * (r_out**2 - r_in**2) * height)

    def test_step_round_trip_conical_faces(self):
        stream = io.StringIO()
        VolumeModel([self.profile]).to_step_stream(stream)
        step = design3d.step.Step(stream.getvalue().splitlines(keepends=True))
        imported_shell = step.to_volume_model().primitives[0]

        def conical_surfaces(shell):
            return sorted(
                (face.surface3d for face in shell.faces if face.__class__.__name__ == "ConicalFace3D"),
                key=lambda surface: surface.ref_radius,
            )

        original_cones = conical_surfaces(self.profile)
        imported_cones = conical_surfaces(imported_shell)
        self.assertEqual(len(original_cones), 2)
        self.assertEqual(len(imported_cones), 2)
        # One of the cones narrows along its axis: its semi_angle is negative, which STEP forbids
        self.assertTrue(any(cone.semi_angle < 0 for cone in original_cones))
        for original, imported in zip(original_cones, imported_cones):
            self.assertGreater(imported.semi_angle, 0.0)
            # Same cone: same apex, same axis line, same opening and same section in the reference plane
            self.assertTrue(imported.apex.is_close(original.apex))
            self.assertAlmostEqual(abs(imported.frame.w.dot(original.frame.w)), 1.0, places=6)
            self.assertAlmostEqual(imported.semi_angle, abs(original.semi_angle), places=6)
            self.assertAlmostEqual(imported.ref_radius, original.ref_radius, places=6)

        # The imported faces must lie on the same radii as the original ones (0.15 to 0.25 from the axis)
        for face in imported_shell.faces:
            for point in face.triangulation().vertices:
                radius = math.hypot(point[1], point[2])
                self.assertGreater(radius, 0.15 - 1e-6)
                self.assertLess(radius, 0.25 + 1e-6)

    def test_volume(self):
        # Pappus theorem: a unit square whose center is at 1.5 from the axis, revolved by a full turn
        square = wires.Contour2D.from_points(
            [design3d.Point2D(1, 0), design3d.Point2D(2, 0), design3d.Point2D(2, 1), design3d.Point2D(1, 1)]
        )
        profile = RevolvedProfile(design3d.OXYZ, square, design3d.O3D, design3d.Y3D)
        self.assertAlmostEqual(profile.volume(), 3 * math.pi)


if __name__ == "__main__":
    unittest.main()
