import math
import unittest

import design3d
from design3d import curves


class TestLine2D(unittest.TestCase):
    def test_point_distance(self):
        line_2d = curves.Line2D(design3d.Point2D(0, 0), design3d.Point2D(1, 1))
        self.assertEqual(line_2d.point_distance(design3d.Point2D(2, 2)), 0.0)
        self.assertEqual(line_2d.point_distance(design3d.Point2D(1, 2)), 0.7071067811865475)

    def test_point_belongs(self):
        line = curves.Line2D(design3d.O2D, design3d.Point2D(1, 1))
        point1 = design3d.Point2D(2, 2)
        point2 = design3d.Point2D(1, 2)
        self.assertTrue(line.point_belongs(point1))
        self.assertFalse(line.point_belongs(point2))

    def test_sort_points_along_line(self):
        line2d = curves.Line2D(design3d.O2D, design3d.Point2D(1, 2))
        list_points2d = [
            design3d.Point2D(2, 4),
            design3d.Point2D(1.5, 3),
            design3d.Point2D(4, 8),
            design3d.Point2D(2.5, 5),
        ]
        sorted_points_along_line2d = line2d.sort_points_along_curve(list_points2d)
        expected_sorted_points2d = [
            design3d.Point2D(1.5, 3),
            design3d.Point2D(2, 4),
            design3d.Point2D(2.5, 5),
            design3d.Point2D(4, 8),
        ]
        for point, expected_point in zip(sorted_points_along_line2d, expected_sorted_points2d):
            self.assertEqual(point, expected_point)

    def assert_tangent_circle(self, circle, line1, line2, point):
        self.assertAlmostEqual(line1.point_distance(circle.center), circle.radius)
        self.assertAlmostEqual(line2.point_distance(circle.center), circle.radius)
        self.assertAlmostEqual(circle.center.point_distance(point), circle.radius)

    def test_create_tangent_circle_parallel_lines(self):
        line1 = curves.Line2D(design3d.O2D, design3d.Point2D(1, 0))
        line2 = curves.Line2D(design3d.Point2D(0, 2), design3d.Point2D(1, 2))
        point = design3d.Point2D(0.5, 0)
        circle1, circle2 = line1.create_tangent_circle(point, line2)
        self.assertTrue(circle1.center.is_close(design3d.Point2D(0.5, 1)))
        self.assertAlmostEqual(circle1.radius, 1.0)
        self.assert_tangent_circle(circle1, line1, line2, point)
        self.assertIsNone(circle2)

    def test_create_tangent_circle_perpendicular_lines(self):
        line1 = curves.Line2D(design3d.O2D, design3d.Point2D(1, 0))
        line2 = curves.Line2D(design3d.Point2D(1, -1), design3d.Point2D(1, 1))
        point = design3d.Point2D(3, 0)
        circles = line1.create_tangent_circle(point, line2)
        self.assertEqual(sorted((circle.center.x, circle.center.y) for circle in circles), [(3.0, -2.0), (3.0, 2.0)])
        for circle in circles:
            self.assertAlmostEqual(circle.radius, 2.0)
            self.assert_tangent_circle(circle, line1, line2, point)

    def test_create_tangent_circle_concurrent_lines(self):
        line1 = curves.Line2D(design3d.O2D, design3d.Point2D(1, 0))
        line2 = curves.Line2D(design3d.O2D, design3d.Point2D(1, 1))
        point = design3d.Point2D(3, 0)
        circle1, circle2 = line1.create_tangent_circle(point, line2)
        # The circles are in the two angles between the lines: radius 3*tan(pi/8) and 3*tan(3*pi/8)
        self.assertTrue(circle1.center.is_close(design3d.Point2D(3, 3 * math.tan(math.pi / 8))))
        self.assertTrue(circle2.center.is_close(design3d.Point2D(3, -3 * math.tan(3 * math.pi / 8))))
        for circle in (circle1, circle2):
            self.assert_tangent_circle(circle, line1, line2, point)
        # The point can be given on the other line
        point = design3d.Point2D(2, 2)
        for circle in line1.create_tangent_circle(point, line2):
            self.assert_tangent_circle(circle, line1, line2, point)

    def test_create_tangent_circle_same_line(self):
        line1 = curves.Line2D(design3d.O2D, design3d.Point2D(1, 0))
        line2 = curves.Line2D(design3d.Point2D(2, 0), design3d.Point2D(3, 0))
        self.assertEqual(line1.create_tangent_circle(design3d.Point2D(0.5, 0), line2), (None, None))

    def test_create_tangent_circle_point_not_on_lines(self):
        line1 = curves.Line2D(design3d.O2D, design3d.Point2D(1, 0))
        line2 = curves.Line2D(design3d.O2D, design3d.Point2D(1, 1))
        with self.assertRaises(AttributeError):
            line1.create_tangent_circle(design3d.Point2D(1, 3), line2)


if __name__ == "__main__":
    unittest.main()
