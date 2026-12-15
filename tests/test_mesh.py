"""
Tests of the mesh module.
"""

import unittest

import design3d
from design3d import mesh


class TestMeshPointToElement(unittest.TestCase):
    def setUp(self):
        nodes = [mesh.Node2D(0.0, 0.0), mesh.Node2D(0.1, 0.0), mesh.Node2D(0.1, 0.1), mesh.Node2D(0.0, 0.1)]
        self.lower_triangle = mesh.TriangularElement2D([nodes[0], nodes[1], nodes[2]])
        self.upper_triangle = mesh.TriangularElement2D([nodes[0], nodes[2], nodes[3]])
        self.mesh = mesh.Mesh([mesh.ElementsGroup([self.lower_triangle, self.upper_triangle], name="square")])

    def test_triangular_element_2d_is_a_contour(self):
        self.assertEqual(len(self.lower_triangle.primitives), 3)
        self.assertTrue(self.lower_triangle.point_belongs(design3d.Point2D(0.05, 0.0)))

    def test_point_inside_an_element(self):
        self.assertIs(self.mesh.point_to_element(design3d.Point2D(0.08, 0.02)), self.lower_triangle)
        self.assertIs(self.mesh.point_to_element(design3d.Point2D(0.02, 0.08)), self.upper_triangle)

    def test_point_on_an_edge(self):
        self.assertIs(self.mesh.point_to_element(design3d.Point2D(0.05, 0.0)), self.lower_triangle)

    def test_point_outside_the_mesh(self):
        self.assertIsNone(self.mesh.point_to_element(design3d.Point2D(0.2, 0.05)))


if __name__ == "__main__":
    unittest.main()
