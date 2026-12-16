import math
import unittest

import design3d
from design3d import curves, surfaces, wires


class TestSurface2D(unittest.TestCase):
    contour = wires.Contour2D.from_points(
        [design3d.O2D, design3d.Point2D(1, 0), design3d.Point2D(1, 1), design3d.Point2D(0, 1)]
    )
    surface2d = surfaces.Surface2D(contour, [])

    def test_triangulation(self):
        tri = self.surface2d.triangulation()
        tri.plot()
        self.assertAlmostEqual(self.surface2d.triangulation().area(), 1)

    def test_second_moment_area(self):
        square = wires.Contour2D.from_points(
            [design3d.Point2D(0, 0), design3d.Point2D(1, 0), design3d.Point2D(1, 1), design3d.Point2D(0, 1)]
        )
        surface = surfaces.Surface2D(square, [])
        for value, expected in zip(surface.second_moment_area(design3d.O2D), (1 / 3, 1 / 3, 1 / 4)):
            self.assertAlmostEqual(value, expected)

    def test_axial_symmetry_and_rotation(self):
        square = wires.Contour2D.from_points(
            [design3d.Point2D(0, 0), design3d.Point2D(1, 0), design3d.Point2D(1, 1), design3d.Point2D(0, 1)]
        )
        surface = surfaces.Surface2D(square, [])
        symmetric = surface.axial_symmetry(curves.Line2D(design3d.O2D, design3d.Point2D(0, 1)))
        rotated = surface.rotation(design3d.O2D, math.pi / 2)
        for moved_surface in (symmetric, rotated):
            self.assertAlmostEqual(moved_surface.area(), 1.0)
            for bound, expected in zip(moved_surface.outer_contour.bounding_rectangle.bounds(), (-1, 0, 0, 1)):
                self.assertAlmostEqual(bound, expected)

    def test_random_point_inside_near_hole(self):
        # A point in the hole, or outside it but on its edge within the tolerance, is not inside the surface
        outer_contour = wires.ClosedPolygon2D([design3d.Point2D(*p) for p in [(-2, -2), (2, -2), (2, 2), (-2, 2)]])
        hole = wires.ClosedPolygon2D([design3d.Point2D(*p) for p in [(-1, -1), (1, -1), (1, 1), (-1, 1)]])
        surface = surfaces.Surface2D(outer_contour, [hole])
        valid_point = design3d.Point2D(1.5, 0.3)
        for x in (0.5, 1 - 5e-7, 1.0, 1 + 5e-7):
            with self.subTest(x=x):
                points = iter([design3d.Point2D(x, 0.3), valid_point])
                outer_contour.random_point_inside = lambda points=points: next(points)
                self.assertTrue(surface.random_point_inside().is_close(valid_point))


if __name__ == "__main__":
    unittest.main()
