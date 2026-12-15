import math
import os
import unittest

import numpy

import design3d
from design3d import edges, faces, primitives2d, primitives3d, shells, surfaces, wires
from design3d.base import SerializableObject

folder = os.path.join(os.path.dirname(os.path.realpath(__file__)))


def box(x, y, z, size_x, size_y, size_z):
    """Block centered on (x, y, z), with edges parallel to the axes."""
    return primitives3d.Block(
        design3d.Frame3D(design3d.Point3D(x, y, z), size_x * design3d.X3D, size_y * design3d.Y3D, size_z * design3d.Z3D)
    )


def unmatched_edges(shell):
    """Edges of the faces of a shell not shared with exactly one other face: empty for a conforming closed shell."""
    face_edges = [
        (i, primitive)
        for i, face in enumerate(shell.faces)
        for contour in [face.outer_contour3d] + face.inner_contours3d
        for primitive in contour.primitives
    ]
    unmatched = []
    for i, primitive in face_edges:
        matches = [j for j, other in face_edges if j != i and primitive.direction_independent_is_close(other)]
        if len(matches) != 1:
            unmatched.append(primitive)
    return unmatched


class TestClosedShell3D(unittest.TestCase):
    def test_union_adjacent_blocks(self):
        frame1 = design3d.Frame3D(design3d.Point3D(0, 0, 0), design3d.X3D, design3d.Y3D, design3d.Z3D)
        frame2 = design3d.Frame3D(design3d.Point3D(0, 1, 0), design3d.X3D, design3d.Y3D, 3 * design3d.Z3D)
        block1 = primitives3d.Block(frame1)
        block2 = primitives3d.Block(frame2)
        closed_shell1 = shells.ClosedShell3D(block1.faces)
        closed_shell2 = shells.ClosedShell3D(block2.faces)
        block3 = closed_shell1.union(closed_shell2)
        block3[0].merge_faces()
        self.assertEqual(len(block3[0].faces), 10)

        contour = design3d.wires.ClosedPolygon2D(
            [
                design3d.Point2D(0, 0),
                design3d.Point2D(-1, 0),
                design3d.Point2D(-1, 1),
                design3d.Point2D(1, 1),
                design3d.Point2D(1, -1),
                design3d.Point2D(0, -1),
            ]
        )
        extrude1 = design3d.primitives3d.ExtrudedProfile(design3d.OXYZ, contour, [], -1)
        frame1 = design3d.Frame3D(design3d.Point3D(0, 0, 0.5), 2 * design3d.X3D, 2 * design3d.Y3D, design3d.Z3D)
        block1 = design3d.primitives3d.Block(frame1)
        union1 = extrude1.union(block1)
        union1[0].merge_faces()
        self.assertEqual(len(union1[0].faces), 9)

        contour_primitives = [
            edges.LineSegment2D(start, end)
            for start, end in [
                (design3d.Point2D(0.0, 0.0), design3d.Point2D(-0.03, 0.0)),
                (design3d.Point2D(-0.03, 0.0), design3d.Point2D(-0.03, 0.02)),
                (design3d.Point2D(-0.03, 0.02), design3d.Point2D(-0.020436, 0.029871)),
                (design3d.Point2D(-0.020436, 0.029871), design3d.Point2D(0.0, 0.029871)),
                (design3d.Point2D(0.0, 0.029871), design3d.Point2D(0.0, 0.0)),
            ]
        ]
        extruded_prifile1 = primitives3d.ExtrudedProfile(
            design3d.OYZX, wires.Contour2D(contour_primitives), [], 0.01, (0.4, 0.1, 0.1), 0.6
        )
        extruded_prifile2 = extruded_prifile1.translation(design3d.Vector3D(0.01, 0, 0))
        union_shell1_shell2 = extruded_prifile1.union(extruded_prifile2)[0]
        union_shell1_shell2.merge_faces()
        self.assertEqual(len(union_shell1_shell2.faces), 7)
        boundary1 = primitives3d.Block(
            design3d.Frame3D(design3d.O3D, design3d.X3D, 0.3 * design3d.Y3D, 0.1 * design3d.Z3D)
        )
        boundary2 = primitives3d.Block(
            design3d.Frame3D(design3d.O3D, 0.3 * design3d.X3D, 0.8 * design3d.Y3D, 0.2 * design3d.Z3D)
        )
        boundary2 = boundary2.translation(offset=(0.5 + 0.15) * design3d.X3D)
        union = boundary1.union(boundary2)[0]
        self.assertEqual(len(union.faces), 11)

    def test_set_operations_blocks(self):
        box_red = primitives3d.Block(
            design3d.Frame3D(
                design3d.Point3D(0, 0, 0),
                design3d.Vector3D(0.4, 0, 0),
                design3d.Vector3D(0, 0.4, 0),
                design3d.Vector3D(0, 0, 0.4),
            ),
            color=(0.2, 1, 0.4),
            alpha=0.6,
        )
        box_green = box_red.frame_mapping(
            design3d.Frame3D(
                design3d.Point3D(-0.4, 0, -0.1),
                design3d.Vector3D(1, 0, 0),
                design3d.Vector3D(0, 1, 0),
                design3d.Vector3D(0, 0, 1),
            ),
            "new",
        )
        union_red_green_boxes = box_red.union(box_green)[0]
        union_red_green_boxes.merge_faces()
        self.assertEqual(len(union_red_green_boxes.faces), 10)

        box_blue = primitives3d.Block(
            design3d.Frame3D(
                design3d.Point3D(0.1, 0, 0),
                design3d.Vector3D(0.2, 0, 0),
                design3d.Vector3D(0, 0.1, 0),
                design3d.Vector3D(0, 0, 1),
            ),
            alpha=0.6,
        )
        box_blue2 = box_blue.frame_mapping(
            design3d.Frame3D(
                design3d.Point3D(0.2, 0, 0),
                design3d.Vector3D(1, 0, 0),
                design3d.Vector3D(0, 1.8, 0),
                design3d.Vector3D(0, 0, 1),
            ),
            "old",
        )
        union_blue_blue2_boxes = box_blue.union(box_blue2)[0]
        union_blue_blue2_boxes.merge_faces()
        self.assertEqual(len(union_blue_blue2_boxes.faces), 10)

        union_box = union_red_green_boxes.union(union_blue_blue2_boxes)[0]
        union_box.merge_faces()
        self.assertEqual(len(union_box.faces), 28)
        # subtraction_box = union_red_green_boxes.subtract(union_blue_blue2_boxes)
        intersection_box = union_red_green_boxes.intersection(union_blue_blue2_boxes)[0]
        intersection_box.merge_faces()
        self.assertEqual(len(intersection_box.faces), 12)
        # subtraction_closedbox = union_red_green_boxes.subtract_to_closed_shell(union_blue_blue2_boxes)[0]
        # subtraction_closedbox.merge_faces()
        # self.assertEqual(len(subtraction_closedbox), 16)

    def test_union_equal_overlapping_blocks(self):
        frame1 = design3d.Frame3D(design3d.Point3D(0, 0, 0), design3d.X3D, design3d.Y3D, design3d.Z3D)
        frame2 = design3d.Frame3D(design3d.Point3D(0, 0.8, 0), design3d.X3D, design3d.Y3D, design3d.Z3D)
        block1 = design3d.primitives3d.Block(frame1)
        block2 = design3d.primitives3d.Block(frame2)
        block3 = block1.union(block2)
        block3[0].merge_faces()
        self.assertEqual(len(block3[0].faces), 6)

    def test_union_block1_inside_block1(self):
        contour = wires.ClosedPolygon2D(
            [
                design3d.Point2D(0, 0),
                design3d.Point2D(-1, 0),
                design3d.Point2D(-1, 1),
                design3d.Point2D(1, 1),
                design3d.Point2D(1, -1),
                design3d.Point2D(0, -1),
            ]
        )
        extrude1 = design3d.primitives3d.ExtrudedProfile(design3d.OXYZ, contour, [], -1)
        frame1 = design3d.Frame3D(design3d.Point3D(0, 0.5, -0.5), 2 * design3d.X3D, design3d.Y3D, design3d.Z3D)
        block1 = design3d.primitives3d.Block(frame1)
        union1 = extrude1.union(block1)[0]
        self.assertEqual(len(union1.faces), 8)

    def test_union_two_disjoint_objects(self):
        poly1_vol1 = wires.ClosedPolygon3D(
            [
                design3d.Point3D(-0.1, -0.05, 0),
                design3d.Point3D(-0.15, 0.1, 0),
                design3d.Point3D(0.05, 0.2, 0),
                design3d.Point3D(0.12, 0.15, 0),
                design3d.Point3D(0.1, -0.02, 0),
            ]
        )

        poly2_vol1 = poly1_vol1.rotation(design3d.O3D, design3d.Z3D, math.pi).translation(0.2 * design3d.Z3D)
        poly3_vol1 = poly2_vol1.rotation(design3d.O3D, design3d.Z3D, math.pi / 8).translation(
            0.1 * (design3d.Z3D + design3d.X3D + design3d.Y3D)
        )

        shell_faces = [
            faces.Triangle3D(*points) for points in poly1_vol1.sewing(poly2_vol1, design3d.X3D, design3d.Y3D)
        ] + [faces.Triangle3D(*points) for points in poly2_vol1.sewing(poly3_vol1, design3d.X3D, design3d.Y3D)]

        plane3d_1 = surfaces.Plane3D.from_plane_vectors(design3d.O3D, design3d.X3D, design3d.Y3D)
        surf2d_1 = surfaces.Surface2D(poly1_vol1.to_2d(design3d.O3D, design3d.X3D, design3d.Y3D), [])

        plane3d_2 = surfaces.Plane3D.from_plane_vectors(0.3 * design3d.Z3D.to_point(), design3d.X3D, design3d.Y3D)
        surf2d_2 = surfaces.Surface2D(poly3_vol1.to_2d(design3d.O3D, design3d.X3D, design3d.Y3D), [])
        shell_faces += [faces.PlaneFace3D(plane3d_1, surf2d_1), faces.PlaneFace3D(plane3d_2, surf2d_2)]

        shell1 = shells.ClosedShell3D(shell_faces)
        shell2 = shell1.translation(design3d.Point3D(0, -0.28, -0.2)).rotation(design3d.O3D, design3d.X3D, math.pi)
        union_shell1_shell2 = shell1.union(shell2)
        self.assertEqual(len(union_shell1_shell2), 2)

    def test_cut_by_plane(self):
        boundary1 = primitives3d.Block(
            design3d.Frame3D(design3d.O3D, design3d.X3D, 0.3 * design3d.Y3D, 0.1 * design3d.Z3D)
        )
        boundary2 = primitives3d.Block(
            design3d.Frame3D(design3d.O3D, 0.4 * design3d.X3D, 0.8 * design3d.Y3D, 0.4 * design3d.Z3D)
        )
        boundary2 = boundary2.translation(offset=(0.5 + 0.14) * design3d.X3D)
        boundary2 = boundary2.translation(offset=(0.1) * design3d.Z3D)
        union = boundary1.union(boundary2)[0]
        center = union.bounding_box.center
        plane = surfaces.Plane3D.from_normal(center, design3d.Y3D)
        cut_by_plane = union.cut_by_plane(plane)
        self.assertEqual(len(cut_by_plane), 1)
        self.assertAlmostEqual(cut_by_plane[0].area(), 0.254)

    def test_intersection(self):
        box1 = primitives3d.Block(
            design3d.Frame3D(
                design3d.Point3D(0, 0, 0),
                design3d.Vector3D(0.6, 0, 0),
                design3d.Vector3D(0, 0.6, 0),
                design3d.Vector3D(0, 0, 0.6),
            ),
            color=(1, 0.2, 0.2),
            alpha=0.6,
        )
        box2 = primitives3d.Block(
            design3d.Frame3D(
                design3d.Point3D(0, 0, 0),
                design3d.Vector3D(0.3, 0, 0),
                design3d.Vector3D(0, 0.3, 0),
                design3d.Vector3D(0, 0, 0.3),
            ),
            color=(0.1, 0.2, 1),
            alpha=0.6,
        )
        self.assertEqual(box1.intersection(box2)[0], box2)
        box3 = primitives3d.Block(
            design3d.Frame3D(
                design3d.Point3D(0.3, 0, 0),
                design3d.Vector3D(0.3, 0, 0),
                design3d.Vector3D(0, 0.3, 0),
                design3d.Vector3D(0, 0, 0.3),
            ),
            color=(0.1, 0.2, 1),
            alpha=0.6,
        )
        expected_box = primitives3d.Block(
            design3d.Frame3D(
                design3d.Point3D(0.15 * 3 / 2, 0, 0),
                design3d.Vector3D(0.15, 0, 0),
                design3d.Vector3D(0, 0.3, 0),
                design3d.Vector3D(0, 0, 0.3),
            ),
            color=(0.1, 0.2, 1),
            alpha=0.6,
        )
        self.assertTrue(all(expected_box.face_on_shell(face) for face in box1.intersection(box3)[0].faces))
        box4 = primitives3d.Block(
            design3d.Frame3D(
                design3d.Point3D(0.5, 0, 0),
                design3d.Vector3D(0.3, 0, 0),
                design3d.Vector3D(0, 0.3, 0),
                design3d.Vector3D(0, 0, 0.3),
            ),
            color=(0.1, 0.2, 1),
            alpha=0.6,
        )
        self.assertFalse(box1.intersection(box4))

    def test_subtract_shortcuts(self):
        box = primitives3d.Block(design3d.Frame3D(design3d.O3D, 2 * design3d.X3D, 2 * design3d.Y3D, 2 * design3d.Z3D))
        small_box = primitives3d.Block(
            design3d.Frame3D(design3d.O3D, 0.5 * design3d.X3D, 0.5 * design3d.Y3D, 0.5 * design3d.Z3D)
        )
        far_box = primitives3d.Block(
            design3d.Frame3D(design3d.Point3D(5, 0, 0), design3d.X3D, design3d.Y3D, design3d.Z3D)
        )
        # Disjoint shells: the subtracted shell must not be part of the result.
        self.assertEqual(box.subtract(far_box), [box])
        # A shell inside the subtracted shell vanishes.
        self.assertEqual(small_box.subtract(box), [])
        # The faces of a shell containing the subtracted shell are all kept.
        self.assertEqual(box.subtract(small_box), [box])

    def test_intersection_crossing_cylinders(self):
        cylinder_z = primitives3d.Cylinder(design3d.OXYZ, 0.5, 4)
        cylinder_x = primitives3d.Cylinder(
            design3d.Frame3D(design3d.O3D, design3d.Y3D, design3d.Z3D, design3d.X3D), 0.3, 4
        )
        # The intersection curves cut, on the lateral face of cylinder_z, a patch crossing its seam (two faces) and a
        # patch inside it (one face, closed cutting contour). The latter used to be lost when dividing the face.
        intersection = cylinder_z.intersection(cylinder_x)[0]
        self.assertEqual(len(intersection.faces), 4)
        self.assertEqual(sum(isinstance(face, faces.CylindricalFace3D) for face in intersection.faces), 4)
        for point, expected in [((0.45, 0, 0), True), ((-0.45, 0, 0), True), ((0, 0, 0.35), False), ((1, 0, 0), False)]:
            self.assertEqual(intersection.point_inside(design3d.Point3D(*point)), expected)

    def test_set_operations_coaxial_cylinders(self):
        cylinder1 = primitives3d.Cylinder(design3d.OXYZ, 0.5, 4)  # z in [-2, 2]
        cylinder2 = primitives3d.Cylinder(
            design3d.Frame3D(design3d.Point3D(0, 0, 2.5), design3d.X3D, design3d.Y3D, design3d.Z3D), 0.5, 2
        )  # z in [1.5, 3.5]
        points = [design3d.Point3D(0.2, 0.1, z) for z in (-1, 1.75, 3)]
        for result, expected_number_faces, expected_inside in [
            (cylinder1.union(cylinder2), 5, [True, True, True]),
            (cylinder1.subtract_to_closed_shell(cylinder2), 3, [True, False, False]),
            (cylinder1.intersection(cylinder2), 3, [False, True, False]),
        ]:
            self.assertEqual(len(result), 1)
            self.assertEqual(len(result[0].faces), expected_number_faces)
            self.assertEqual([result[0].point_inside(point) for point in points], expected_inside)

    def test_union_partially_coincident_faces(self):
        # The faces x = 1 of the boxes overlap on y in [0, 1]: the top and bottom faces of the boxes are coplanar and
        # adjacent along a part of their edges only, whose ends must be vertices of both faces.
        union = box(0, 0, 0, 2, 2, 2).union(box(2, 1, 0, 2, 2, 2))
        self.assertEqual(len(union), 1)
        self.assertEqual(len(union[0].faces), 12)
        self.assertEqual(unmatched_edges(union[0]), [])

    def test_set_operations_shells_touching_along_an_edge(self):
        box1 = box(0, 0, 0, 2, 2, 2)
        box2 = box(2, 2, 0, 2, 2, 2)
        self.assertEqual(box1.union(box2), [box1, box2])
        self.assertEqual(box1.intersection(box2), [])
        self.assertEqual(box1.subtract_to_closed_shell(box2), [box1])
        self.assertEqual(box1.subtract(box2), [box1])

    def test_set_operations_empty_results(self):
        box1 = box(0, 0, 0, 2, 2, 2)
        small_box = box(0, 0, 0, 0.5, 0.5, 0.5)
        # Shells in contact by a face, entirely or partially: no common volume.
        self.assertEqual(box1.intersection(box(2, 0, 0, 2, 2, 2)), [])
        self.assertEqual(box1.intersection(box(2, 1, 0, 2, 2, 2)), [])
        self.assertEqual(box1.subtract_to_closed_shell(box(0, 0, 0, 2, 2, 2)), [])
        self.assertEqual(small_box.subtract_to_closed_shell(box1), [])

    def test_subtract_to_closed_shell_inner_shell(self):
        box1 = box(0, 0, 0, 2, 2, 2)
        # The result would be a solid with a void, which a closed shell cannot represent.
        with self.assertWarns(UserWarning):
            self.assertEqual(box1.subtract_to_closed_shell(box(0, 0, 0, 0.5, 0.5, 0.5)), [box1])
        # A pocket flush with a face of the shell is not a void.
        pocket = box1.subtract_to_closed_shell(box(0, 0, 0.75, 1, 1, 0.5))
        self.assertEqual(len(pocket), 1)
        self.assertEqual(len(pocket[0].faces), 11)

    def test_set_operations_default_tolerance(self):
        # Faces closer than the default tolerance of 1e-6 are in contact.
        union = box(0, 0, 0, 2, 2, 2).union(box(2 + 1e-7, 0, 0, 2, 2, 2))
        self.assertEqual(len(union), 1)
        self.assertEqual(len(union[0].faces), 10)

    def test_set_operations_scale(self):
        # Coincident faces at a small and a large scale: the offsets used to classify the faces follow the size of
        # the shells.
        for scale in (1e-4, 1e3):
            box1 = box(0, 0, 0, 2 * scale, 2 * scale, 2 * scale)
            box2 = box(scale, 0, 0.5 * scale, 2 * scale, 2 * scale, scale)
            for result, expected_number_faces in [
                (box1.intersection(box2), 6),
                (box1.union(box2), 14),
                (box1.subtract_to_closed_shell(box2), 8),
            ]:
                self.assertEqual(len(result), 1)
                self.assertEqual(len(result[0].faces), expected_number_faces)
                self.assertEqual(unmatched_edges(result[0]), [])

    def test_union_list_of_shells_inputs_unchanged(self):
        boxes = [box(0, 0, 0, 2, 2, 2), box(2, 0, 0, 2, 2, 2), box(0, 0, 0, 0.5, 0.5, 0.5)]
        boxes_faces = [list(block.faces) for block in boxes]
        union = shells.union_list_of_shells(boxes)
        self.assertEqual(len(union), 1)
        self.assertEqual(len(union[0].faces), 6)
        self.assertEqual(len(boxes), 3)
        self.assertEqual([block.faces for block in boxes], boxes_faces)

    def test_get_coincident_faces_bspline(self):
        # A box whose top face is a B-spline face: B-spline surfaces have no frame to project the faces on.
        box1 = box(0, 0, 0, 1, 1, 1)
        control_points = [
            design3d.Point3D(x, y, 0.5 + (0.2 if x == y == 0 else 0)) for x in (-0.5, 0, 0.5) for y in (-0.5, 0, 0.5)
        ]
        surface = surfaces.BSplineSurface3D(2, 2, control_points, 3, 3, [3, 3], [3, 3], [0, 1], [0, 1])
        top_face = faces.BSplineFace3D.from_surface_rectangular_cut(surface, 0, 1, 0, 1)
        shell = shells.ClosedShell3D([face for face in box1.faces if face.bounding_box.center.z < 0.49] + [top_face])
        coincident_faces = shell.get_coincident_faces(shell)
        self.assertIn((top_face, top_face), coincident_faces)
        self.assertEqual(len(coincident_faces), 6)

    def test_merge_faces(self):
        union_faces = box(0, 0, 0, 2, 2, 2).union(box(2, 0, 0, 2, 2, 2))[0].faces
        shell = shells.ClosedShell3D(union_faces)
        number_faces = len(union_faces)
        shell.merge_faces()
        self.assertEqual(len(shell.faces), 6)
        # The list of faces given to the shell is not modified.
        self.assertEqual(len(union_faces), number_faces)
        # Only planar faces are merged.
        cylinder1 = primitives3d.Cylinder(design3d.OXYZ, 0.5, 4)
        cylinder2 = primitives3d.Cylinder(
            design3d.Frame3D(design3d.Point3D(0, 0, 2.5), design3d.X3D, design3d.Y3D, design3d.Z3D), 0.5, 2
        )
        union = cylinder1.union(cylinder2)[0]
        union.merge_faces()
        self.assertEqual(len(union.faces), 5)

    def test_point_inside_ray_through_edge(self):
        # L-shaped prism: the notch [1, 2] x [1, 2] is outside the shell but inside its bounding box.
        contour = design3d.wires.ClosedPolygon2D(
            [
                design3d.Point2D(0, 0),
                design3d.Point2D(2, 0),
                design3d.Point2D(2, 1),
                design3d.Point2D(1, 1),
                design3d.Point2D(1, 2),
                design3d.Point2D(0, 2),
            ]
        )
        prism = primitives3d.ExtrudedProfile(design3d.OXYZ, contour, [], 1)
        # The two faces sharing the vertical edge at (1, 1) come first, so that a count stopped at the first
        # duplicated intersection point is odd.
        edge_point = design3d.Point3D(1, 1, 0.5)
        shell = shells.ClosedShell3D(sorted(prism.faces, key=lambda face: not face.point_belongs(edge_point)))
        point = design3d.Point3D(1.5, 1.5, 0.5)
        # This ray enters the shell through the vertical edge at (1, 1) and leaves it through the one at (0, 0):
        # each crossing is found on two faces, the ray is ambiguous for the parity count.
        ray_through_edges = edges.LineSegment3D(point, design3d.Point3D(-1, -1, 0.5))
        clean_ray = edges.LineSegment3D(point, design3d.Point3D(3, 3, 0.5))
        for rays in ([ray_through_edges, clean_ray], [clean_ray, ray_through_edges]):
            shell.get_ray_casting_line_segment = lambda _point, rays=rays: rays
            self.assertFalse(shell.point_inside(point))

    def test_point_inside_ray_near_edge(self):
        # The first ray leaves the block by its top face, and crosses the plane of the side face 8e-7 above it: both
        # faces are crossed within the tolerance, at two points further apart than it.
        block = box(0, 0, 0, 1, 1, 1)
        ray_near_edge = edges.LineSegment3D(design3d.O3D, design3d.Point3D(1 - 1.6e-6, 0, 1))
        clean_ray = edges.LineSegment3D(design3d.O3D, design3d.Point3D(0.1, 0.2, 1))
        self.assertEqual(sum(len(points) for _, points in block.linesegment_intersections(ray_near_edge)), 2)
        block.get_ray_casting_line_segment = lambda _point: [ray_near_edge, clean_ray]
        self.assertTrue(block.point_inside(design3d.O3D))

    def test_point_belongs(self):
        closed_shell = SerializableObject.from_json(
            os.path.join(folder, "test_closed_shell_point_belongs2.json")
        ).primitives[0]
        points = [
            design3d.Point3D(-0.2, -0.6, 0.08),
            design3d.Point3D(-0.340920128805, -0.418071198223, 0.007036661148),
            design3d.Point3D(-0.287522562519, -0.574786328164, 0.157256628036),
            design3d.Point3D(-0.314221345662, -0.522547951517, 0.057109983444),
        ]
        expected_results = [True, True, False, True]
        for i, expected_result in enumerate(expected_results):
            self.assertEqual(closed_shell.point_inside(points[i]), expected_result)

    def test_minimum_distance(self):
        closed_shell = SerializableObject.from_json(os.path.join(folder, "test_shells_distance2.json"))
        u_vector = design3d.Vector3D(-0.5773502691896258, -0.5773502691896258, -0.5773502691896258)
        v_vector = design3d.Vector3D(0.8164965809277258, -0.40824829046386313, -0.40824829046386313)
        w_vector = design3d.Vector3D(0.0, -0.7071067811865476, 0.7071067811865476)
        frame = design3d.Frame3D(
            design3d.Point3D(-0.01661984584195119, -0.04221251977732219, -0.04351622102493058),
            u_vector,
            v_vector,
            w_vector,
        )
        fm_shell = closed_shell.frame_mapping(frame, "new")
        min_distance = closed_shell.minimum_distance(fm_shell, False)
        # Known limitation: faces without a specific distance method fall back to a distance between their
        # triangulations. The result is approximate (mesh error) and depends on the platform, hence 4 places.
        self.assertAlmostEqual(min_distance, 0.022811959708641426, 4)
        frame = design3d.Frame3D(
            design3d.Point3D(0.011516851705803667, 0.012859651289434018, 0.015147046170848444),
            u_vector,
            v_vector,
            w_vector,
        )
        fm_shell = closed_shell.frame_mapping(frame, "new")
        min_distance, point1, point2 = closed_shell.minimum_distance(fm_shell, True)
        self.assertEqual(min_distance, 0.0)

    def test_minimum_distance_parallel_faces(self):
        # The closest faces are parallel: the distance is the gap between them, not a corner-to-corner distance.
        block1 = box(0.0, 0.0, 0.0, 0.5, 0.5, 0.5)
        block2 = box(0.6, 0.0, 0.0, 0.2, 0.2, 0.2)
        for shell1, shell2 in [(block1, block2), (block2, block1)]:
            min_distance, point1, point2 = shell1.minimum_distance(shell2, return_points=True)
            self.assertAlmostEqual(min_distance, 0.25)
            self.assertAlmostEqual(point1.point_distance(point2), 0.25)
            self.assertTrue(any(face.point_belongs(point1) for face in shell1.faces))
            self.assertTrue(any(face.point_belongs(point2) for face in shell2.faces))

    def test_subtract_hexagon_socket_from_revolved_profile(self):
        # Screw with a hexagon socket: the outline of the socket surrounds the center of the top disc of the head
        head_diameter, head_height, width, depth, length = 0.013, 0.008, 0.006, 0.004, 0.030
        profiles = {
            "head": [(0, -head_height), (0.0065, -head_height), (0.0065, 0), (0, 0)],
            "screw": [
                (0, -head_height),
                (0.006, -head_height),
                (0.0065, -head_height + 0.0005),
                (0.0065, 0),
                (0.004, 0),
                (0.004, length - 0.00125),
                (0.00275, length),
                (0, length),
            ],
        }
        hexagon = primitives2d.RegularPolygon2D(6, width / math.sqrt(3))
        socket_frame = design3d.Frame3D(
            design3d.Point3D(0, 0, -head_height - 0.001), design3d.X3D, design3d.Y3D, design3d.Z3D
        )
        socket = primitives3d.ExtrudedProfile(socket_frame, hexagon, [], depth + 0.001)
        frame = design3d.Frame3D(design3d.O3D, design3d.X3D, design3d.Z3D, -design3d.Y3D)
        socket_volume = depth * math.sqrt(3) / 2 * width**2
        for name, points in profiles.items():
            with self.subTest(profile=name):
                contour = wires.ClosedPolygon2D([design3d.Point2D(x, y) for x, y in points])
                body = primitives3d.RevolvedProfile(frame, contour, design3d.O3D, design3d.Z3D)
                # The volume of a shell comes from its triangulation, 0.5 % under the exact volume of the body here.
                # The reference is the body with the edges split as in the result, for the same triangulation of the
                # curved faces.
                reference = shells.ClosedShell3D(shells.ClosedShell3D._imprint_vertices(body.faces))
                # Repeated, as the classification of the faces casts random rays
                for _ in range(5):
                    result = body.subtract_to_closed_shell(socket)
                    self.assertEqual(len(result), 1)
                    # The bottom and the six sides of the socket are added
                    self.assertEqual(len(result[0].faces), len(body.faces) + 7)
                self.assertAlmostEqual(result[0].volume() / (reference.volume() - socket_volume), 1.0, places=9)
                self.assertAlmostEqual(result[0].volume() / (body.volume() - socket_volume), 1.0, delta=0.006)
                bbox = result[0].bounding_box
                for bound, expected_bound in zip(
                    (bbox.xmin, bbox.xmax, bbox.ymin, bbox.ymax, bbox.zmin, bbox.zmax),
                    [-head_diameter / 2, head_diameter / 2] * 2 + [-head_height, points[-1][1]],
                ):
                    self.assertAlmostEqual(bound, expected_bound, places=9)

    def test_linesegment_intersections_near_circle(self):
        # A segment leaving a tube close to the rim of its end face, bounded by arcs, crosses one face only
        radius = 0.0065
        contour = wires.ClosedPolygon2D(
            [design3d.Point2D(x, y) for x, y in [(0.002, 0), (radius, 0), (radius, 0.008), (0.002, 0.008)]]
        )
        frame = design3d.Frame3D(design3d.O3D, design3d.X3D, design3d.Z3D, -design3d.Y3D)
        tube = primitives3d.RevolvedProfile(frame, contour, design3d.O3D, design3d.Z3D)
        direction = design3d.Vector3D(0.6, 0.8, 0.0)
        for distance, face_class in ((0.998 * radius, faces.PlaneFace3D), (1.002 * radius, faces.CylindricalFace3D)):
            with self.subTest(distance=distance):
                # The segment crosses the plane of the end face at the given distance from the axis
                middle = design3d.Point3D(0.0, 0.0, 0.008) + distance * direction
                offset = 0.5 * radius * direction + 0.002 * design3d.Z3D
                segment = edges.LineSegment3D(middle - offset, middle + offset)
                intersections = list(tube.linesegment_intersections(segment))
                self.assertEqual([type(face) for face, _ in intersections], [face_class])

    def test_volume(self):
        closed_shell = SerializableObject.from_json(os.path.join(folder, "test_shell_volume.json"))
        closed_shell2 = closed_shell.rotation(design3d.O3D - 0.95 * design3d.X3D, design3d.Z3D, numpy.pi / 2)
        closed_shell2 = closed_shell2.translation(-0.95 * design3d.X3D + 0.45 * design3d.Z3D + 0.2 * design3d.Y3D)
        self.assertAlmostEqual(closed_shell.volume(), closed_shell2.volume())

    @staticmethod
    def _stamped_cup(corner_radius: float, draft_angle: float):
        """
        Builds the outer shell and the inner tool of a stamped cup 1.5 mm thick, with an open top.

        :return: the outer shell, the inner tool, and the part of the inner tool inside the outer shell.
        """
        thickness = 0.0015
        inner_profile = primitives2d.RoundedRectangle2D(
            0.3 - 2 * thickness, 0.2 - 2 * thickness, max(corner_radius - thickness, 0.0)
        )
        outer = primitives3d.ExtrudedProfile(
            design3d.OXYZ,
            primitives2d.RoundedRectangle2D(0.3, 0.2, corner_radius),
            [],
            0.1,
            draft_angle=draft_angle,
        )
        inner = primitives3d.ExtrudedProfile(
            design3d.OXYZ, inner_profile, [], 0.1, draft_angle=draft_angle
        ).translation(thickness * design3d.Z3D)
        inner_inside_outer = primitives3d.ExtrudedProfile(
            design3d.OXYZ, inner_profile, [], 0.1 - thickness, draft_angle=draft_angle
        ).translation(thickness * design3d.Z3D)
        return outer, inner, inner_inside_outer

    def test_subtract_drafted_rounded_cup(self):
        # Drafted walls with rounded corners: planar and conical faces, the cones narrowing upwards
        outer, inner, _ = self._stamped_cup(0.03, math.radians(8))
        cup = outer.subtract_to_closed_shell(inner)
        self.assertEqual(len(cup), 1)
        # outer bottom, 4 walls and 4 corners; inner bottom, 4 walls and 4 corners; top rim
        self.assertEqual(len(cup[0].faces), 19)

    def test_volume_stamped_cup(self):
        # The cup is not star-shaped from the center of its bounding box, and its inner faces keep the orientation
        # of the inner tool faces
        for corner_radius, draft_angle, places in [
            (0.0, 0.0, 10),
            (0.0, math.radians(8), 10),
            (0.03, 0.0, 5),
            (0.03, math.radians(8), 5),
        ]:
            with self.subTest(corner_radius=corner_radius, draft_angle=draft_angle):
                outer, inner, inner_inside_outer = self._stamped_cup(corner_radius, draft_angle)
                cup = outer.subtract_to_closed_shell(inner)[0]
                # Rounded corners are triangulated: the volume is then approximate
                self.assertAlmostEqual(cup.volume(), outer.volume() - inner_inside_outer.volume(), places=places)


if __name__ == "__main__":
    unittest.main()
