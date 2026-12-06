import math
import os
import unittest

import numpy as npy

import design3d
from design3d import surfaces, wires
from design3d.base import SerializableObject
from design3d.faces import SphericalFace3D

folder = os.path.join(os.path.dirname(os.path.realpath(__file__)), "objects_spherical_test")


def mesh_area(face):
    mesh = face.triangulation()
    triangles = npy.asarray(mesh.vertices)[npy.asarray(mesh.triangles)]
    normals = npy.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
    return 0.5 * npy.linalg.norm(normals, axis=1).sum()


class TestSphericalFace3D(unittest.TestCase):
    def test_from_contours3d_and_rectangular_cut(self):
        surface = surfaces.SphericalSurface3D.from_json(
            os.path.join(folder, "face_from_contours3d_and_rectangular_cut_surface.json")
        )
        point = SerializableObject.from_json(
            os.path.join(folder, "face_from_contours3d_and_rectangular_cut_point.json")
        )
        contour_0 = SerializableObject.from_json(
            os.path.join(folder, "face_from_contours3d_and_rectangular_cut_contour_0.json")
        )
        contour_1 = SerializableObject.from_json(
            os.path.join(folder, "face_from_contours3d_and_rectangular_cut_contour_1.json")
        )
        face = SphericalFace3D.from_contours3d_and_rectangular_cut(surface, [contour_0, contour_1], point)
        self.assertEqual(len(face.surface2d.inner_contours), 2)
        self.assertAlmostEqual(face.surface2d.outer_contour.area(), math.pi**2 * 2)

    def test_from_contours3d(self):
        surface = surfaces.SphericalSurface3D.from_json(
            os.path.join(folder, "sphericalface_disconnected_contours_surface.json")
        )
        contour_0 = SerializableObject.from_json(
            os.path.join(folder, "sphericalface_disconnected_contours_contour_0.json")
        )
        contour_1 = SerializableObject.from_json(
            os.path.join(folder, "sphericalface_disconnected_contours_contour_1.json")
        )
        face = SphericalFace3D.from_contours3d(surface, [contour_0, contour_1])
        self.assertAlmostEqual(face.surface2d.area(), 3.7274576655120804, 2)

        surface = surfaces.SphericalSurface3D.from_json(
            os.path.join(folder, "sphericalsurface_contour3d_to_2d_bug.json")
        )
        contour = SerializableObject.from_json(
            os.path.join(folder, "sphericalsurface_contour3d_to_2d_bug_contour.json")
        )
        face = SphericalFace3D.from_contours3d(surface, [contour])
        self.assertTrue(face.triangulation())

        surface = surfaces.SphericalSurface3D.from_json(
            os.path.join(folder, "sphericalface_from_contours3d_repair_primitives_periodicity_surface.json")
        )
        contour = SerializableObject.from_json(
            os.path.join(folder, "sphericalface_from_contours3d_repair_primitives_periodicity_contour.json")
        )
        face = SphericalFace3D.from_contours3d(surface, [contour])
        self.assertAlmostEqual(face.surface2d.area(), math.pi * math.pi)
        self.assertTrue(face.triangulation())

        surface = surfaces.SphericalSurface3D.from_json(
            os.path.join(folder, "sphericalface_from_contours3d_repair_primitives_periodicity_surface.json")
        )
        contour = SerializableObject.from_json(
            os.path.join(folder, "sphericalface_from_contours3d_repair_primitives_periodicity_contour.json")
        )
        face = SphericalFace3D.from_contours3d(surface, [contour])
        self.assertAlmostEqual(face.surface2d.area(), math.pi * math.pi)
        self.assertTrue(face.triangulation())

    def test_grid_points(self):
        surface3d = surfaces.SphericalSurface3D(design3d.OXYZ, 1)
        outer_contour2d = wires.Contour2D.rectangle(-math.pi, math.pi, -0.5 * math.pi, 0.5 * math.pi)
        inner_contour2d = wires.Contour2D.rectangle_from_center_and_sides(
            design3d.Point2D(0.0, 0.0), 0.5 * math.pi, 0.5 * math.pi, False
        )
        surface2d = surfaces.Surface2D(outer_contour2d, [inner_contour2d])
        face = SphericalFace3D(surface3d, surface2d)
        grid_points = face.grid_points([10, 10])
        self.assertEqual(len(grid_points), 518)

    def assert_bounding_box_almost_equal(self, bounding_box, expected_bounds, delta=1e-6):
        bounds = (
            bounding_box.xmin,
            bounding_box.xmax,
            bounding_box.ymin,
            bounding_box.ymax,
            bounding_box.zmin,
            bounding_box.zmax,
        )
        for value, expected_value in zip(bounds, expected_bounds):
            self.assertAlmostEqual(value, expected_value, delta=delta)

    def test_bounding_box_full_sphere(self):
        # The outer contour of a full sphere is only the seam half circle: the bounding box of the face is the one of
        # the whole sphere, not the one of its contour.
        center = design3d.Point3D(0.1, -0.2, 0.3)
        surface = surfaces.SphericalSurface3D(design3d.Frame3D(center, design3d.X3D, design3d.Y3D, design3d.Z3D), 0.5)
        face = SphericalFace3D.from_surface_rectangular_cut(surface)
        self.assert_bounding_box_almost_equal(face.bounding_box, (-0.4, 0.6, -0.7, 0.3, -0.2, 0.8))

    def test_bounding_box_equator_band(self):
        # Band around the equator: the farthest points from the axis are inside the face, not on its contours.
        surface = surfaces.SphericalSurface3D(design3d.OXYZ, 2.0)
        face = SphericalFace3D.from_surface_rectangular_cut(surface, 0.0, design3d.TWO_PI, -0.5, 0.3)
        self.assert_bounding_box_almost_equal(
            face.bounding_box, (-2.0, 2.0, -2.0, 2.0, -2.0 * math.sin(0.5), 2.0 * math.sin(0.3))
        )

    def test_bounding_box_hole_around_extremum(self):
        # The point of maximal x is in a hole of the face: the bounding box is bounded by the inner contour.
        surface = surfaces.SphericalSurface3D(design3d.OXYZ, 1.0)
        outer_contour2d = wires.Contour2D.rectangle(-math.pi, math.pi, -0.5 * math.pi, 0.5 * math.pi)
        inner_contour2d = wires.Contour2D.rectangle_from_center_and_sides(design3d.Point2D(0.0, 0.0), 0.6, 0.6, False)
        face = SphericalFace3D(surface, surfaces.Surface2D(outer_contour2d, [inner_contour2d]))
        self.assert_bounding_box_almost_equal(face.bounding_box, (-1.0, math.cos(0.3), -1.0, 1.0, -1.0, 1.0))

    def test_bounding_box_partial_face_of_tilted_sphere(self):
        center = design3d.Point3D(0.1, -0.2, 0.3)
        frame = design3d.Frame3D(center, design3d.X3D, design3d.Y3D, design3d.Z3D).rotation(
            center, design3d.Vector3D(1.0, 1.0, 0.0).unit_vector(), 0.7
        )
        surface = surfaces.SphericalSurface3D(frame, 0.5)
        for theta1, theta2, phi1, phi2 in [(-1.0, 2.5, -1.2, 1.0), (0.5, 4.0, 0.2, 1.4), (2.0, 7.0, -1.5, -0.3)]:
            face = SphericalFace3D.from_surface_rectangular_cut(surface, theta1, theta2, phi1, phi2)
            # Reference: dense sampling of the face
            points = npy.array(
                [
                    [*surface.point2d_to_3d(design3d.Point2D(theta, phi))]
                    for theta in npy.linspace(theta1, theta2, 300)
                    for phi in npy.linspace(phi1, phi2, 300)
                ]
            )
            expected_bounds = [bound for axis in range(3) for bound in (points[:, axis].min(), points[:, axis].max())]
            self.assert_bounding_box_almost_equal(face.bounding_box, expected_bounds, delta=1e-4)

    def test_area(self):
        # Whole sphere
        surface = surfaces.SphericalSurface3D(design3d.OXYZ, 0.2)
        face = SphericalFace3D.from_surface_rectangular_cut(surface, -math.pi, math.pi, -0.5 * math.pi, 0.5 * math.pi)
        self.assertAlmostEqual(face.area(), 4 * math.pi * 0.2**2)

        # Spherical zone: its area is 2 * pi * radius * height, here on a quarter turn
        face = SphericalFace3D.from_surface_rectangular_cut(surface, 0.0, 0.5 * math.pi, -0.3, 0.6)
        height = 0.2 * (math.sin(0.6) - math.sin(-0.3))
        self.assertAlmostEqual(face.area(), 0.25 * design3d.TWO_PI * 0.2 * height)

        # Face with a hole: compared with its triangulation
        hole = wires.Contour2D.from_points(
            [
                design3d.Point2D(0.5, -0.5),
                design3d.Point2D(0.5, 0.5),
                design3d.Point2D(1.0, 1.0),
                design3d.Point2D(1.0, -0.5),
            ]
        )
        face = SphericalFace3D(
            surface,
            surfaces.Surface2D(
                SphericalFace3D.from_surface_rectangular_cut(surface, 0.0, 2.0, -1.2, 1.2).surface2d.outer_contour,
                [hole.invert()],
            ),
        )
        self.assertAlmostEqual(face.area(), mesh_area(face), delta=0.01 * face.area())


if __name__ == "__main__":
    unittest.main()
