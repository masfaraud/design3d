"""
Unittest for Triangle2D class
"""

import math
import unittest

import design3d
from design3d import wires


class TestTriangle2D(unittest.TestCase):
    def test_right_triangle(self):
        triangle = wires.Triangle2D(design3d.Point2D(0, 0), design3d.Point2D(1, 0), design3d.Point2D(0, 1))
        self.assertAlmostEqual(triangle.circumcircle_radius(), math.sqrt(2) / 2)
        self.assertAlmostEqual(triangle.incircle_radius(), 1 - math.sqrt(2) / 2)
        self.assertGreater(triangle.aspect_ratio(), 1.0)

    def test_equilateral_triangle(self):
        triangle = wires.Triangle2D(
            design3d.Point2D(0, 0), design3d.Point2D(1, 0), design3d.Point2D(0.5, math.sqrt(3) / 2)
        )
        self.assertAlmostEqual(triangle.circumcircle_radius(), 1 / math.sqrt(3))
        self.assertAlmostEqual(triangle.incircle_radius(), 1 / (2 * math.sqrt(3)))
        self.assertAlmostEqual(triangle.aspect_ratio(), 1.0)


if __name__ == "__main__":
    unittest.main()
