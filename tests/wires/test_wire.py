"""
Unit tests for design3d.wires.Wire
"""

import unittest

import matplotlib.pyplot as plt

import design3d
from design3d import curves, edges, wires


class TestWire(unittest.TestCase):
    def test_point_at_abscissa_closed_curve(self):
        circle = curves.Circle2D(design3d.OXY, 0.05)
        contour = wires.Contour2D([circle])
        start = circle.point_at_abscissa(0.0)
        self.assertTrue(contour.point_at_abscissa(0.0).is_close(start))
        self.assertTrue(contour.point_at_abscissa(contour.length()).is_close(start))
        points = contour.discretization_points(number_points=5)
        self.assertEqual(len(points), 5)
        self.assertTrue(points[-1].is_close(start))

    def test_from_edge(self):
        lns2d = edges.LineSegment2D(design3d.Point2D(0.2, 0.1), design3d.Point2D(0.5, 0.8))
        wire = wires.Wire2D.from_edge(lns2d, 2)
        self.assertAlmostEqual(len(wire.primitives), 2)

    def test_wires_from_edges(self):
        primitives = [
            edges.LineSegment2D(design3d.Point2D(-0.2, -0.2), design3d.Point2D(0.2, -0.2)),
            edges.LineSegment2D(design3d.Point2D(-0.1, 0.6), design3d.Point2D(-0.1, 0.2)),
            edges.LineSegment2D(design3d.Point2D(0.2, -0.2), design3d.Point2D(0.2, 0.2)),
            edges.LineSegment2D(design3d.Point2D(0.3, 0.2), design3d.Point2D(0.3, 0.6)),
            edges.LineSegment2D(design3d.Point2D(-0.2, 0.2), design3d.Point2D(-0.2, -0.2)),
            edges.LineSegment2D(design3d.Point2D(0.3, 0.6), design3d.Point2D(-0.1, 0.6)),
        ]

        list_wires = wires.Wire2D.wires_from_edges(primitives)
        self.assertAlmostEqual(len(list_wires), 2)
        for wire in list_wires:
            self.assertAlmostEqual(len(wire.primitives), 3)

        primitives_1 = [
            edges.LineSegment2D(design3d.Point2D(-0.2, 0.2), design3d.Point2D(-0.2, -0.2)),
            edges.LineSegment2D(design3d.Point2D(-0.2, -0.2), design3d.Point2D(0.2, -0.2)),
            edges.LineSegment2D(design3d.Point2D(0.2, -0.2), design3d.Point2D(0.2, 0.2)),
        ]

        primitives_2 = [
            edges.LineSegment2D(design3d.Point2D(0.3, 0.2), design3d.Point2D(0.3, 0.6)),
            edges.LineSegment2D(design3d.Point2D(0.3, 0.6), design3d.Point2D(-0.1, 0.6)),
            edges.LineSegment2D(design3d.Point2D(-0.1, 0.6), design3d.Point2D(-0.1, 0.2)),
        ]

        self.assertTrue(list_wires[0], primitives_1)
        self.assertTrue(list_wires[1], primitives_2)

    def test_wire3d_plot(self):
        self.addCleanup(plt.close, "all")
        wire = wires.Wire3D.from_points([design3d.Point3D(0, 0, 0), design3d.Point3D(1, 0, 0)])
        self.assertIsNotNone(wire.plot())

    def test_wire3d_extrusion_and_distance(self):
        wire = wires.Wire3D.from_points(
            [design3d.Point3D(0, 0, 0), design3d.Point3D(1, 0, 0), design3d.Point3D(1, 1, 0)]
        )
        faces = wire.extrusion(design3d.Z3D)
        self.assertEqual(len(faces), 2)
        self.assertAlmostEqual(sum(face.area() for face in faces), 2.0)
        other_wire = wires.Wire3D.from_points([design3d.Point3D(0, 0, 2), design3d.Point3D(1, 0, 2)])
        self.assertAlmostEqual(wire.minimum_distance(other_wire), 2.0)


if __name__ == "__main__":
    unittest.main()
