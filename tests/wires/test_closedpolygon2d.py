"""
Unittest for ClosedPolygon2D class
"""

import unittest

import numpy as np

import design3d
import design3d.display as d3dd
import design3d.wires as d3dw


class TestClosedPolygon2D(unittest.TestCase):
    # Create a ClosedPolygon2D object with a list of points
    points = [design3d.Point2D(0, 0), design3d.Point2D(1, 0), design3d.Point2D(1, 1), design3d.Point2D(0, 1)]
    polygon = d3dw.ClosedPolygon2D(points)

    def test_name(self):
        polygon = d3dw.ClosedPolygon2D(self.points, name="square")
        self.assertEqual(polygon.name, "square")
        self.assertEqual(polygon.reference_path, design3d.PATH_ROOT)

    def test_center_of_mass(self):
        triangle_points = [design3d.Point2D(0, 0), design3d.Point2D(3, 0), design3d.Point2D(0, 3)]
        for points in (triangle_points, triangle_points[::-1]):
            center_of_mass = d3dw.ClosedPolygon2D(points).center_of_mass()
            self.assertAlmostEqual(center_of_mass.x, 1.0)
            self.assertAlmostEqual(center_of_mass.y, 1.0)
        self.assertTrue(d3dw.ClosedPolygon2D(self.points[:2]).center_of_mass().is_close(design3d.Point2D(0.5, 0)))

    def test_triangulation(self):

        # Call the triangulation method with different options
        mesh1 = self.polygon.triangulation()
        mesh2 = self.polygon.triangulation("p")
        mesh3 = self.polygon.triangulation("pa0.25")  # No triangles with area greter than 0.25

        # Assert that the returned object is a d3dd.DisplayMesh2D
        self.assertIsInstance(mesh1, d3dd.Mesh2D)
        self.assertIsInstance(mesh2, d3dd.Mesh2D)
        self.assertIsInstance(mesh3, d3dd.Mesh2D)

        # Assert that the mesh has the correct number of points and triangles
        self.assertEqual(len(mesh1.vertices), 4)
        self.assertEqual(len(mesh1.triangles), 2)
        self.assertEqual(len(mesh2.vertices), 4)
        self.assertEqual(len(mesh2.triangles), 2)
        self.assertEqual(len(mesh3.vertices), 5)
        self.assertEqual(len(mesh3.triangles), 4)

    def test_point_belongs(self):
        # create a star-shaped polygon with 5 points
        polygon = d3dw.ClosedPolygon2D(
            [
                design3d.Point2D(0, 0),
                design3d.Point2D(1, 2),
                design3d.Point2D(3, 0),
                design3d.Point2D(2, -2),
                design3d.Point2D(0, -1),
            ]
        )

        # test points inside the polygon
        points_inside = [design3d.Point2D(1, 1), design3d.Point2D(1.5, 0), design3d.Point2D(2, -1)]
        for point in points_inside:
            self.assertTrue(polygon.point_inside(point))
            self.assertTrue(polygon.point_inside(point, include_edge_points=True))

        # test points on the edge of the polygon
        edge_points = [
            design3d.Point2D(0, 0),
            design3d.Point2D(0.5, 1),
            design3d.Point2D(1, 2),
            design3d.Point2D(2, 1),
            design3d.Point2D(3, 0),
            design3d.Point2D(2.5, -1),
            design3d.Point2D(2, -2),
            design3d.Point2D(1, -1.5),
            design3d.Point2D(0, -1),
            design3d.Point2D(0, -0.5),
        ]
        for point in edge_points:
            self.assertFalse(polygon.point_inside(point))
            self.assertTrue(polygon.point_inside(point, include_edge_points=True))

        # test a point outside the polygon
        point = design3d.Point2D(4, 0)
        self.assertFalse(polygon.point_inside(point))
        self.assertFalse(polygon.point_inside(point, include_edge_points=True))
        polygon = d3dw.ClosedPolygon2D(
            [
                design3d.Point2D(0.025066533673536538, 0.0257663365438965),
                design3d.Point2D(0.02895747485348258, 0.026481373525337516),
                design3d.Point2D(0.03197047286753098, 0.03014226404424863),
                design3d.Point2D(0.031092529701331955, 0.03308811758234674),
                design3d.Point2D(0.027201595008037212, 0.03237308848256351),
                design3d.Point2D(0.0241885905068443, 0.028712190081863796),
            ]
        )
        point = design3d.Point2D(0.027822689953649605, 0.02627283447706946)
        self.assertTrue(polygon.point_inside(point, True))
        self.assertFalse(polygon.point_inside(point, False))

    def test_points_in_polygon(self):
        x = np.linspace(0, 1, num=12, dtype=np.float64)
        y = np.linspace(0, 1, num=4, dtype=np.float64)
        # Generate all points in the grid
        grid_points = np.array([[xi, yi] for xi in x for yi in y], dtype=np.float64)
        test = self.polygon.points_in_polygon(grid_points, include_edge_points=True)
        for value in test:
            self.assertTrue(value)

    def test_point_in_polygon(self):
        # Convex polygon: the barycenter is inside and is returned
        self.assertTrue(self.polygon.point_in_polygon().is_close(design3d.Point2D(0.5, 0.5)))

        # The barycenter (1, 0.5) is the reflex vertex, on the border
        arrow = d3dw.ClosedPolygon2D(
            [
                design3d.Point2D(0, 0),
                design3d.Point2D(2, 0),
                design3d.Point2D(2, 1),
                design3d.Point2D(1, 0.5),
                design3d.Point2D(0, 1),
            ]
        )
        self.assertTrue(arrow.point_inside(arrow.point_in_polygon()))

        # C-shaped polygon far from the origin, with the barycenter in the notch
        c_shape = d3dw.ClosedPolygon2D(
            [
                design3d.Point2D(10, 10),
                design3d.Point2D(13, 10),
                design3d.Point2D(13, 11),
                design3d.Point2D(11, 11),
                design3d.Point2D(11, 12),
                design3d.Point2D(13, 12),
                design3d.Point2D(13, 13),
                design3d.Point2D(10, 13),
            ]
        )
        self.assertFalse(c_shape.point_inside(c_shape.barycenter()))
        self.assertTrue(c_shape.point_inside(c_shape.point_in_polygon()))

    def assert_valid_convex_hull(self, points, hull, expected_vertices):
        """Checks that hull is the counterclockwise convex hull of points, with the expected vertices."""
        self.assertEqual(len(hull.points), len(expected_vertices))
        for vertex in expected_vertices:
            self.assertTrue(any(vertex.is_close(hull_point) for hull_point in hull.points))
        self.assertFalse(hull.self_intersects()[0])
        self.assertTrue(hull.is_trigo)
        for point in points:
            self.assertTrue(hull.point_inside(point, include_edge_points=True))

    def test_points_convex_hull(self):
        # A grid with duplicated points, collinear points on the hull edges and points sharing x or y
        grid = [design3d.Point2D(0.5 * i, 0.5 * j) for i in range(5) for j in range(4)]
        points = grid + [point.copy() for point in grid[:5]] + [grid[-1].copy()]
        corners = [
            design3d.Point2D(0, 0),
            design3d.Point2D(2, 0),
            design3d.Point2D(2, 1.5),
            design3d.Point2D(0, 1.5),
        ]
        hull = d3dw.ClosedPolygon2D.points_convex_hull(points)
        self.assert_valid_convex_hull(points, hull, corners)
        self.assertAlmostEqual(hull.area(), 3.0)

        # An octagon with points inside, duplicated vertices and points on its edges
        octagon = [
            design3d.Point2D(1, 0),
            design3d.Point2D(2, 0),
            design3d.Point2D(3, 1),
            design3d.Point2D(3, 2),
            design3d.Point2D(2, 3),
            design3d.Point2D(1, 3),
            design3d.Point2D(0, 2),
            design3d.Point2D(0, 1),
        ]
        points = (
            [design3d.Point2D(1.5, 1.5), design3d.Point2D(1, 1), design3d.Point2D(2, 2), design3d.Point2D(1, 2)]
            + octagon[::-1]
            + [design3d.Point2D(1.5, 0), design3d.Point2D(3, 1.5), design3d.Point2D(0.5, 2.5)]
            + [point.copy() for point in octagon[::3]]
        )
        hull = d3dw.ClosedPolygon2D.points_convex_hull(points)
        self.assert_valid_convex_hull(points, hull, octagon)
        self.assertAlmostEqual(hull.area(), 7.0)

        self.assertIsNone(d3dw.ClosedPolygon2D.points_convex_hull(octagon[:2]))
        aligned_points = [design3d.Point2D(0.1 * i, 0.2 * i) for i in range(5)]
        self.assertIsNone(d3dw.ClosedPolygon2D.points_convex_hull(aligned_points + aligned_points[:2]))

    def test_self_intersects(self):
        self.assertFalse(self.polygon.self_intersects()[0])
        bow_tie = d3dw.ClosedPolygon2D(
            [design3d.Point2D(0, 0), design3d.Point2D(1, 1), design3d.Point2D(1, 0), design3d.Point2D(0, 1)]
        )
        self.assertTrue(bow_tie.self_intersects()[0])

        # A concave polygon, whose points are not sorted along x, and its offset
        polygon = d3dw.ClosedPolygon2D(
            [
                design3d.Point2D(*xy)
                for xy in [
                    (4.8, 32.2),
                    (-37.1, 27.2),
                    (-24.8, -20.9),
                    (-0.9, -19.1),
                    (6.0, -18.7),
                    (10.5, -18.2),
                    (15.4, -17.9),
                    (12.9, 4.7),
                    (7.8, 4.1),
                    (5.4, 26.6),
                ]
            ]
        )
        self.assertFalse(polygon.self_intersects()[0])
        self.assertFalse(polygon.offset(-2.13).self_intersects()[0])

    def test_offset(self):
        polygon = d3dw.ClosedPolygon2D(
            [
                design3d.Point2D(0, 0),
                design3d.Point2D(2, 0),
                design3d.Point2D(2, 1),
                design3d.Point2D(1, 0.5),
                design3d.Point2D(0, 1),
            ]
        )
        self.assertAlmostEqual(polygon.area(), 1.5)
        self.assertGreater(polygon.offset(0.1).area(), polygon.area())
        self.assertLess(polygon.offset(-0.1).area(), polygon.area())


if __name__ == "__main__":
    unittest.main()
