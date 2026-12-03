import unittest
from math import pi

import design3d
from design3d.primitives3d import Sphere


class TestSphere(unittest.TestCase):
    def setUp(self):
        self.sphere = Sphere(
            center=design3d.O3D,
            radius=0.02,
        )

    def test_point_belongs(self):
        self.assertTrue(self.sphere.point_belongs(design3d.O3D))
        self.assertFalse(self.sphere.point_belongs(design3d.Point3D(1, 0, 0)))

    def test_volume(self):
        volume = 4 / 3 * pi * self.sphere.radius**3
        self.assertEqual(self.sphere.volume(), volume)

    def test_skin_and_inner_points(self):
        sphere = Sphere(design3d.O3D, 1)
        skin_points = sphere.skin_points(resolution=0.3)
        self.assertGreater(len(skin_points), 10)
        for point in skin_points:
            self.assertAlmostEqual(point.norm(), 1.0)
        inner_points = sphere.inner_points(resolution=0.3)
        self.assertTrue(inner_points[0].is_close(design3d.O3D))
        for point in inner_points:
            self.assertLess(point.norm(), 1.0)


if __name__ == "__main__":
    unittest.main()
