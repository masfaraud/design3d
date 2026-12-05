"""
Tests of the finite element mesher, that writes gmsh .msh files without gmsh.
"""

import io
import math
import os
import tempfile
import unittest

import numpy as np

import design3d
import design3d.edges
import design3d.faces
import design3d.shells
import design3d.surfaces
import design3d.wires
from design3d import curves
from design3d.core import VolumeModel
from design3d.fem_mesher import TETRAHEDRON_EDGES, TETRAHEDRON_FACES, FEMMesher, _keys, _quality, _signed_volumes
from design3d.gmsh_vm import GmshParser
from design3d.primitives3d import Block, Cone, Cylinder, ExtrudedProfile, Sphere


def read_msh(mesher: FEMMesher) -> GmshParser:
    """Writes the mesh in a .msh file and reads it back."""
    with tempfile.TemporaryDirectory() as folder:
        return GmshParser.from_file(mesher.to_msh(os.path.join(folder, "mesh")))


class TestFEMMesherBlock(unittest.TestCase):
    def test_curves_mesh(self):
        mesher = FEMMesher.from_volume_model(VolumeModel([Block(design3d.OXYZ)]), factor=0.5).generate(1)
        msh = read_msh(mesher)
        # The size is (1 / 5) * 0.5 = 0.1: 10 segments on each of the 12 edges, like gmsh
        self.assertEqual(len(msh.nodes["all_nodes"]), 8 + 12 * 9)
        self.assertEqual(sum(len(block) for block in msh.elements["elements_type_1"]), 120)
        self.assertEqual(sum(len(block) for block in msh.elements["elements_type_15"]), 8)
        self.assertNotIn("elements_type_2", msh.elements)
        self.assertEqual(len(msh.entities["points"]), 8)
        self.assertEqual(len(msh.entities["curves"]), 12)
        self.assertEqual(len(msh.entities["surfaces"]), 6)
        self.assertEqual(len(msh.entities["volumes"]), 1)

    def test_surfaces_mesh(self):
        mesher = FEMMesher.from_volume_model(VolumeModel([Block(design3d.OXYZ)]), factor=0.5).generate(2)
        msh = read_msh(mesher)
        points = np.array([[*node] for node in msh.nodes["all_nodes"]])
        triangles = np.vstack(msh.elements["elements_type_2"])
        corners = points[triangles]
        areas = 0.5 * np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1)
        self.assertAlmostEqual(areas.sum(), 6.0)
        self.assertEqual(len(msh.elements["elements_type_2"]), 6)
        # Each edge of the closed surface mesh is shared by two triangles
        edges = np.sort(np.vstack([triangles[:, [0, 1]], triangles[:, [1, 2]], triangles[:, [2, 0]]]), axis=1)
        _, counts = np.unique(edges, axis=0, return_counts=True)
        self.assertTrue(np.all(counts == 2))
        mesh = msh.define_triangular_element_mesh()
        self.assertEqual(len(mesh.elements_groups), 6)

    def test_volume_mesh(self):
        mesher = FEMMesher.from_volume_model(VolumeModel([Block(design3d.OXYZ)]), factor=0.5).generate(3)
        msh = read_msh(mesher)
        points = np.array([[*node] for node in msh.nodes["all_nodes"]])
        tetrahedra = np.vstack(msh.elements["elements_type_4"])
        volumes = _signed_volumes(points[tetrahedra]) / 6
        self.assertTrue(np.all(volumes > 0))
        self.assertAlmostEqual(volumes.sum(), 1.0)
        self.assertGreater(_quality(points[tetrahedra]).min(), 0.1)
        mesh = msh.define_tetrahedron_element_mesh()
        self.assertEqual(len(mesh.elements_groups), 1)

    def test_second_order_mesh(self):
        mesher = FEMMesher.from_volume_model(VolumeModel([Block(design3d.OXYZ)]), factor=1).generate(3, 2)
        msh = read_msh(mesher)
        self.assertIn("elements_type_8", msh.elements)
        self.assertIn("elements_type_9", msh.elements)
        points = np.array([[*node] for node in msh.nodes["all_nodes"]])
        tetrahedra = np.vstack(msh.elements["elements_type_11"])
        for position, (i, j) in enumerate(TETRAHEDRON_EDGES):
            middles = (points[tetrahedra[:, i]] + points[tetrahedra[:, j]]) / 2
            self.assertTrue(np.allclose(points[tetrahedra[:, 4 + position]], middles))
        mesh = msh.define_quadratic_tetrahedron_element_mesh()
        self.assertEqual(len(mesh.elements_groups), 1)

    def test_reproducible(self):
        model = VolumeModel([Block(design3d.OXYZ)])
        lines1 = FEMMesher.from_volume_model(model, factor=1).generate(3).to_msh_lines()
        lines2 = FEMMesher.from_volume_model(model, factor=1).generate(3).to_msh_lines()
        self.assertEqual(lines1, lines2)

    def test_errors(self):
        model = VolumeModel([Block(design3d.OXYZ)])
        with self.assertRaises(ValueError):
            FEMMesher(model.primitives, [])
        with self.assertRaises(ValueError):
            FEMMesher.from_volume_model(model, factor=1).generate(4)
        with self.assertRaises(ValueError):
            FEMMesher.from_volume_model(model, factor=1).generate(3, 3)
        with self.assertRaises(RuntimeError):
            FEMMesher.from_volume_model(model, factor=1).to_msh_lines()
        mesher = FEMMesher.from_volume_model(model, factor=1).generate(1)
        with self.assertRaises(RuntimeError):
            mesher.generate(2)

    def test_element_size(self):
        self.assertAlmostEqual(FEMMesher.element_size(0.5, 10.0), 1.0)
        self.assertAlmostEqual(FEMMesher.element_size(0, 10.0), 2e-3)


class TestFEMMesherVolumes(unittest.TestCase):
    def check_volume_mesh(self, mesher: FEMMesher, volume: float, places: int):
        """Checks that the tetrahedra fill the expected volume, and that their boundary is the surface mesh."""
        points = mesher.nodes.array
        number = len(points)
        for mesh_volume in mesher.volumes:
            tetrahedra = mesh_volume.tetrahedra
            self.assertTrue(np.all(_signed_volumes(points[tetrahedra]) > 0))
            keys, counts = np.unique(_keys(tetrahedra[:, TETRAHEDRON_FACES], number), return_counts=True)
            surface_triangles = np.vstack([mesher.surfaces[index].triangles for index in mesh_volume.surfaces])
            self.assertTrue(np.array_equal(keys[counts == 1], np.unique(_keys(surface_triangles, number))))
            self.assertTrue(np.all(counts <= 2))
        total = sum(_signed_volumes(points[volume.tetrahedra]).sum() / 6 for volume in mesher.volumes)
        self.assertAlmostEqual(total, volume, places=places)

    def test_cylinder(self):
        mesher = FEMMesher([Cylinder(design3d.OXYZ, 0.3, 1.0)], [0.1]).generate(3)
        self.check_volume_mesh(mesher, math.pi * 0.09, 2)

    def test_cylinder_second_order(self):
        mesher = FEMMesher([Cylinder(design3d.OXYZ, 0.3, 1.0)], [0.15]).generate(3, 2)
        lateral = [index for index, surface in enumerate(mesher.surfaces) if not surface.planar][0]
        points = mesher.nodes.array
        middle_nodes = [node for node, entity in enumerate(mesher.nodes.entities) if entity == (2, lateral)]
        radii = np.linalg.norm(points[middle_nodes][:, :2], axis=1)
        # The middle nodes are on the cylinder, not on the chords of the triangles
        self.assertTrue(np.allclose(radii, 0.3))

    def test_cone(self):
        mesher = FEMMesher([Cone(design3d.OXYZ, 0.3, 1.0)], [0.1]).generate(3)
        self.check_volume_mesh(mesher, math.pi * 0.09 / 3, 2)

    def test_sphere(self):
        mesher = FEMMesher([Sphere(design3d.O3D, 0.5)], [0.1]).generate(3)
        self.check_volume_mesh(mesher, 4 / 3 * math.pi * 0.5**3, 1)

    def test_holed_extrusion(self):
        outer = design3d.wires.Contour2D.from_points(
            [design3d.Point2D(0, 0), design3d.Point2D(1, 0), design3d.Point2D(1, 0.6), design3d.Point2D(0, 0.6)]
        )
        circle = curves.Circle2D(design3d.Frame2D(design3d.Point2D(0.5, 0.3), design3d.X2D, design3d.Y2D), 0.15)
        inner = design3d.wires.Contour2D([design3d.edges.FullArc2D.from_curve(circle)])
        profile = ExtrudedProfile(design3d.OXYZ, outer, [inner], 0.3)
        mesher = FEMMesher.from_volume_model(VolumeModel([profile]), factor=0.5).generate(3)
        self.check_volume_mesh(mesher, (0.6 - math.pi * 0.15**2) * 0.3, 2)

    def test_touching_blocks(self):
        model = VolumeModel([Block(design3d.OXYZ), Block(design3d.OXYZ.translation(design3d.X3D))])
        mesher = FEMMesher.from_volume_model(model, factor=0.5).generate(3)
        # The common face of the blocks is meshed once
        self.assertEqual(len(mesher.surfaces), 11)
        self.assertEqual(len(mesher.curves), 20)
        self.check_volume_mesh(mesher, 2.0, 6)

    def test_open_shell(self):
        face = design3d.faces.PlaneFace3D.from_surface_rectangular_cut(
            design3d.surfaces.Plane3D(design3d.OXYZ), 0, 1, 0, 2
        )
        model = VolumeModel([design3d.shells.OpenShell3D([face])])
        mesher = FEMMesher.from_volume_model(model, factor=0.5).generate(3)
        self.assertEqual(len(mesher.volumes), 0)
        corners = mesher.nodes.array[mesher.surfaces[0].triangles]
        areas = 0.5 * np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1)
        self.assertAlmostEqual(areas.sum(), 2.0)

    def test_min_points_and_curvature(self):
        model = VolumeModel([Cylinder(design3d.OXYZ, 0.3, 1.0)])
        mesher = FEMMesher.from_volume_model(model, factor=1, curvature_mesh_size=20, min_points=10).generate(1)
        for curve in mesher.curves:
            if isinstance(curve.edge, design3d.edges.FullArc3D):
                self.assertGreaterEqual(len(curve.nodes), 20)
            else:
                # The size is 0.36 ** (1 / 3) / 5 = 0.14: the line is shorter than 10 sizes
                self.assertEqual(len(curve.nodes), 10)


class TestFEMMesherSurface2D(unittest.TestCase):
    def setUp(self):
        outer = design3d.wires.Contour2D.from_points(
            [design3d.Point2D(0, 0), design3d.Point2D(2, 0), design3d.Point2D(2, 1), design3d.Point2D(0, 1)]
        )
        circle = curves.Circle2D(design3d.Frame2D(design3d.Point2D(1, 0.5), design3d.X2D, design3d.Y2D), 0.2)
        inner = design3d.wires.Contour2D([design3d.edges.FullArc2D.from_curve(circle)])
        self.surface = design3d.surfaces.Surface2D(outer, [inner])

    def test_to_msh(self):
        with tempfile.TemporaryDirectory() as folder:
            file_name = os.path.join(folder, "surface")
            msh_file = self.surface.to_msh(file_name, mesh_dimension=2, mesh_order=1, factor=0.5)
            self.assertTrue(os.path.isfile(file_name + ".geo"))
            msh = GmshParser.from_file(msh_file)
        self.assertIsInstance(msh.nodes["all_nodes"][0], design3d.mesh.Node2D)
        mesh = msh.define_triangular_element_mesh()
        area = sum(element.area for group in mesh.elements_groups for element in group.elements)
        # The hole is a polygon inscribed in the circle
        self.assertAlmostEqual(area, 2 - math.pi * 0.04, delta=0.01)
        self.assertGreater(area, 2 - math.pi * 0.04)

    def test_unordered_inner_contour(self):
        """An inner contour whose primitives do not follow each other raises an error, instead of a segfault."""
        outer = self.surface.outer_contour
        arc1 = design3d.edges.Arc2D.from_3_points(
            design3d.Point2D(0.8, 0.5), design3d.Point2D(1, 0.3), design3d.Point2D(1.2, 0.5)
        )
        arc2 = design3d.edges.Arc2D.from_3_points(
            design3d.Point2D(1.2, 0.5), design3d.Point2D(1, 0.7), design3d.Point2D(0.8, 0.5)
        )
        inner = design3d.wires.Contour2D([arc1, arc2.reverse()])
        surface = design3d.surfaces.Surface2D(outer, [inner])
        with self.assertRaisesRegex(ValueError, "not ordered"):
            FEMMesher.from_surface2d(surface, factor=0.5).generate(2)
        # The same contour, ordered, is meshed
        surface = design3d.surfaces.Surface2D(outer, [design3d.wires.Contour2D([arc1, arc2])])
        self.assertGreater(len(FEMMesher.from_surface2d(surface, factor=0.5).generate(2).nodes.array), 0)

    def test_second_order(self):
        mesher = FEMMesher.from_surface2d(self.surface, factor=0.5).generate(2, 2)
        points = mesher.nodes.array
        circle_curve = [index for index, curve in enumerate(mesher.curves) if curve.closed][0]
        middle_nodes = [node for node, entity in enumerate(mesher.nodes.entities) if entity == (1, circle_curve)]
        radii = np.linalg.norm(points[middle_nodes][:, :2] - [1, 0.5], axis=1)
        self.assertTrue(np.allclose(radii, 0.2))
        stream = io.StringIO()
        mesher.to_msh_stream(stream)
        self.assertIn("$Elements", stream.getvalue())


if __name__ == "__main__":
    unittest.main()
