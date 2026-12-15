import math
import unittest

import design3d
from design3d import edges


class TestLineSegment3D(unittest.TestCase):
    linesegment1 = edges.LineSegment3D(
        design3d.Point3D(-0.2, -0.2, 0.2), design3d.Point3D(-0.2, -0.2, -0.2), name="linesegment1"
    )
    linesegment2 = edges.LineSegment3D(
        design3d.Point3D(-0.225, -0.2, 0.125), design3d.Point3D(-0.225, -0.2, 0.275), name="linesegment2"
    )
    linesegment3 = edges.LineSegment3D(
        design3d.Point3D(-0.225, -0.2, 0.275), design3d.Point3D(0.225, -0.2, 0.275), name="linesegment3"
    )
    linesegment4 = edges.LineSegment3D(
        design3d.Point3D(0.225, -0.2, 0.275), design3d.Point3D(0.225, -0.2, 0.125), name="linesegment4"
    )
    linesegment5 = edges.LineSegment3D(
        design3d.Point3D(0.225, -0.2, 0.125), design3d.Point3D(-0.225, -0.2, 0.125), name="linesegment5"
    )

    def test_line_intersection(self):
        self.assertFalse(self.linesegment1.line_intersections(self.linesegment3.line))
        self.assertEqual(
            self.linesegment3.line_intersections(self.linesegment1.line), [design3d.Point3D(-0.2, -0.2, 0.275)]
        )

    def test_linesegment_intersection(self):
        for lineseg in [self.linesegment2, self.linesegment3, self.linesegment4]:
            self.assertFalse(self.linesegment1.linesegment_intersections(lineseg))
        self.assertTrue(
            self.linesegment1.linesegment_intersections(self.linesegment5)[0].is_close(
                design3d.Point3D(-0.2, -0.2, 0.125)
            )
        )

    def test_matrix_distance(self):
        edge1 = design3d.edges.LineSegment3D(design3d.Point3D(1, 1, 1), design3d.Point3D(2, 4, 5))
        edge2 = design3d.edges.LineSegment3D(design3d.Point3D(1, -1, 1), design3d.Point3D(3, -2, 7))
        matrix_distance = edge1.matrix_distance(edge2)
        self.assertEqual(matrix_distance[0], design3d.Point3D(1, 1, 1))
        self.assertEqual(matrix_distance[1], design3d.Point3D(1, -1, 1))

    def test_minimum_distance(self):
        lineseg1 = edges.LineSegment3D(
            design3d.Point3D(-1.405755599081579, -5.5244351616677, -0.9525260021364759),
            design3d.Point3D(-1.2354684565606084, -6.038042700761348, -0.991655683450264),
        )
        lineseg2 = edges.LineSegment3D(
            design3d.Point3D(-1.9316894719468425, -5.304938228054382, -0.7683127426847942),
            design3d.Point3D(0.15774316590678739, -6.857594985919942, -1.2858649953066474),
        )
        dist, min_dist_point1, min_dist_point2 = lineseg1.minimum_distance(lineseg2, True)
        self.assertAlmostEqual(dist, 0.050974695310070525)
        self.assertTrue(
            min_dist_point1.is_close(design3d.Point3D(-1.3261157928570702, -5.764638880417798, -0.9708261520557401))
        )
        self.assertTrue(
            min_dist_point2.is_close(design3d.Point3D(-1.3135876697596944, -5.764249489316487, -0.9214164964388291))
        )

    def test_revolution(self):
        expected_solutions = [
            [
                [("PlaneFace3D", 0.5235987755982988)],
                [("PlaneFace3D", 0.020943951023931956), ("PlaneFace3D", 0.5235987755982988)],
                [("PlaneFace3D", 0.5026548245743669)],
                [("ConicalFace3D", math.pi / 6 * math.sqrt(6))],
                [("ConicalFace3D", math.pi / 6 * 0.04 * math.sqrt(6)), ("ConicalFace3D", math.pi / 6 * math.sqrt(6))],
                [("ConicalFace3D", math.pi / 6 * 0.96 * math.sqrt(6))],
                [("CylindricalFace3D", math.pi / 3 * math.sqrt(2))],
            ],
            [
                [("PlaneFace3D", 3.141592653589793)],
                [("PlaneFace3D", 0.12566370614359174), ("PlaneFace3D", 3.141592653589793)],
                [("PlaneFace3D", 3.015928947446201)],
                [("ConicalFace3D", math.pi * math.sqrt(6))],
                [("ConicalFace3D", math.pi * 0.04 * math.sqrt(6)), ("ConicalFace3D", math.pi * math.sqrt(6))],
                [("ConicalFace3D", math.pi * 0.96 * math.sqrt(6))],
                [("CylindricalFace3D", 2 * math.pi * math.sqrt(2))],
            ],
        ]
        # Lateral areas: angle / 2 * (radius1 + radius2) * slant height for cones, angle * radius * height for
        # cylinders. The segment along (1, 1, 1) has a radius sqrt(2) and a slant height sqrt(3) at its end (1, 1, 1)
        revolution_axis = design3d.Z3D
        point_axis = design3d.O3D
        list_linesegments = [
            edges.LineSegment3D(design3d.O3D, design3d.Point3D(1.0, 0.0, 0.0)),
            edges.LineSegment3D(design3d.Point3D(-0.2, 0.0, 0.0), design3d.Point3D(1.0, 0.0, 0.0)),
            edges.LineSegment3D(design3d.Point3D(0.2, 0.0, 0.0), design3d.Point3D(1.0, 0.0, 0.0)),
            edges.LineSegment3D(design3d.O3D, design3d.Point3D(1.0, 1.0, 1.0)),
            edges.LineSegment3D(design3d.Point3D(-0.2, -0.2, -0.2), design3d.Point3D(1.0, 1.0, 1.0)),
            edges.LineSegment3D(design3d.Point3D(0.2, 0.2, 0.2), design3d.Point3D(1.0, 1.0, 1.0)),
            edges.LineSegment3D(design3d.Point3D(1.0, 1.0, 0.0), design3d.Point3D(1.0, 1.0, 1.0)),
        ]
        for i, angle in enumerate([math.pi / 3, math.pi * 2]):
            for j, linesegment in enumerate(list_linesegments):
                revolution = linesegment.revolution(point_axis, revolution_axis, angle)
                for solution, expected_solution in zip(revolution, expected_solutions[i][j]):
                    self.assertEqual(solution.__class__.__name__, expected_solution[0])
                    self.assertAlmostEqual(solution.area(), expected_solution[1])

        edge = edges.LineSegment3D(design3d.Point3D(0.0, 0.5, 0.5), design3d.Point3D(0.0, 1.0, 1.0))
        conical_face = edge.revolution(point_axis, revolution_axis, math.pi)[0]
        self.assertAlmostEqual(conical_face.surface2d.area(), 0.5 * math.pi)
        self.assertTrue(conical_face.surface3d.apex.is_close(design3d.O3D))
        self.assertTrue(conical_face.surface3d.frame.origin.is_close(design3d.Point3D(0.0, 0.0, 0.5)))
        self.assertAlmostEqual(conical_face.surface3d.ref_radius, 0.5)
        self.assertAlmostEqual(conical_face.surface3d.semi_angle, math.pi / 4)

    def test_revolution_full_turn_disc(self):
        # The disc is bounded by its circle only, without a slit from the axis to the circle
        for segment in (
            edges.LineSegment3D(design3d.O3D, design3d.Point3D(1.0, 0.0, 0.0)),
            edges.LineSegment3D(design3d.Point3D(1.0, 0.0, 0.0), design3d.O3D),
        ):
            for angle in (2 * math.pi, -2 * math.pi):
                with self.subTest(start=segment.start, angle=angle):
                    (disc,) = segment.revolution(design3d.O3D, design3d.Z3D, angle)
                    self.assertAlmostEqual(disc.area(), math.pi)
                    self.assertEqual(disc.surface2d.inner_contours, [])
                    self.assertAlmostEqual(disc.outer_contour3d.length(), 2 * math.pi)
                    self.assertTrue(disc.random_point_inside().is_close(design3d.O3D))


if __name__ == "__main__":
    unittest.main()
