import io
import math
import os
import tempfile
import unittest
from copy import deepcopy

import design3d
from design3d.core import BoundingBox, MovingVolumeModel, VolumeModel
from design3d.gmsh_vm import GmshParser
from design3d.primitives3d import Block


class TestVolumeModel(unittest.TestCase):
    def setUp(self):
        self.frame = design3d.Frame3D.from_point_and_vector(design3d.O3D, design3d.Vector3D(1.0, 1.0, 1.0))
        self.block1 = Block(design3d.OXYZ)
        self.block2 = Block(self.frame)
        self.primitives = [self.block1, self.block2]
        self.volume_model = VolumeModel(deepcopy(self.primitives))

    def test_eq(self):
        different_volume_model = VolumeModel([deepcopy(self.block2)])
        self.assertNotEqual(self.volume_model, different_volume_model)
        self.assertEqual(self.volume_model, self.volume_model)

    def test_volume(self):
        self.assertEqual(self.volume_model.volume(), sum(p.volume() for p in self.primitives))

    def test_rotation(self):
        center = design3d.Point3D(0.0, 0.0, 0.0)
        axis = design3d.Vector3D(0.0, 0.0, 1.0)
        angle = math.pi / 4
        rotated_volume_model = self.volume_model.rotation(center, axis, angle)

        for p1, p2 in zip(rotated_volume_model.primitives, self.primitives):
            self.assertNotEqual(p1, p2)
            p2 = p2.rotation(center, axis, angle)
            self.assertEqual(p1, p2)

    def test_translation(self):
        offset = design3d.Vector3D(1.0, 1.0, 1.0)
        translated_volume_model = self.volume_model.translation(offset)

        for p1, p2 in zip(translated_volume_model.primitives, self.primitives):
            self.assertNotEqual(p1, p2)
            p2 = p2.translation(offset)
            self.assertEqual(p1, p2)

    def test_frame_mapping(self):
        frame = design3d.Frame3D.from_point_and_vector(
            design3d.Point3D(1.0, 1.0, 1.0), design3d.Vector3D(1.0, 1.0, 1.0)
        )
        side = "old"
        mapped_volume_model = self.volume_model.frame_mapping(frame, side)

        for p1, p2 in zip(mapped_volume_model.primitives, self.primitives):
            self.assertNotEqual(p1, p2)
            p2 = p2.frame_mapping(frame, side)
            self.assertEqual(p1, p2)

    def test_bounding_box(self):
        self.assertEqual(
            self.volume_model.bounding_box, BoundingBox.from_bounding_boxes([p.bounding_box for p in self.primitives])
        )

    def test_plot(self):
        volume_model_plot_lines = self.volume_model.plot().lines
        primitives_plot_lines = [line for p in self.primitives for line in p.plot().lines]
        self.assertEqual(len(volume_model_plot_lines), len(primitives_plot_lines))

    def test_to_stl(self):
        self.volume_model.to_stl("volume_model")

    def test_to_mesh3d(self):
        mesh = self.volume_model.to_mesh()

        self.assertEqual(20, mesh.n_vertices)
        self.assertEqual(24, mesh.n_triangles)

    def test_to_msh_stream(self):
        stream = io.StringIO()
        with tempfile.TemporaryDirectory() as folder:
            VolumeModel([Block(design3d.OXYZ)]).to_msh_stream(
                mesh_dimension=3, factor=0.5, stream=stream, file_name=os.path.join(folder, "block")
            )
        msh = stream.getvalue()
        self.assertTrue(msh.startswith("$MeshFormat"))
        self.assertIn("$Nodes", msh)
        self.assertIn("$Elements", msh)

    def test_to_msh(self):
        with tempfile.TemporaryDirectory() as folder:
            file_name = os.path.join(folder, "block")
            VolumeModel([Block(design3d.OXYZ)]).to_msh(mesh_dimension=3, factor=0.5, file_name=file_name)
            self.assertTrue(os.path.isfile(file_name + ".geo"))
            self.assertTrue(os.path.isfile(file_name + ".msh"))
            msh = GmshParser.from_file(file_name + ".msh")
        self.assertIn("elements_type_4", msh.elements)

    def test_to_msh_file(self):
        with tempfile.TemporaryDirectory() as folder:
            file_name = os.path.join(folder, "block.msh")
            VolumeModel([Block(design3d.OXYZ)]).to_msh_file(
                mesh_dimension=2, factor=1, mesh_order=2, file_name=file_name
            )
            msh = GmshParser.from_file(file_name)
        self.assertIn("elements_type_9", msh.elements)
        self.assertNotIn("elements_type_11", msh.elements)

    def test_save_babylonjs_to_file(self):
        with tempfile.TemporaryDirectory() as folder:
            file_path = VolumeModel([Block(design3d.OXYZ)]).save_babylonjs_to_file(os.path.join(folder, "block"))
            self.assertTrue(file_path.endswith(".html"))
            self.assertTrue(os.path.isfile(file_path))

    def test_save_babylonjs_to_file_same_page_as_babylonjs(self):
        # The saved page shows the name of the model, and its meshes can be kept face by face, like babylonjs()
        model = VolumeModel([Block(design3d.OXYZ, name="block")], name="saved model")
        with tempfile.TemporaryDirectory() as folder:
            file_path = model.save_babylonjs_to_file(os.path.join(folder, "model"), merge_meshes=False)
            with open(file_path, encoding="utf-8") as file:
                page = file.read()
        self.assertIn("<title>design3d: saved model</title>", page)
        self.assertIn(str(model.babylon_data(merge_meshes=False)["meshes"]), page)
        self.assertNotIn(str(model.babylon_data(merge_meshes=True)["meshes"]), page)

    def test_moving_volume_model(self):
        block = Block(design3d.OXYZ)
        model = MovingVolumeModel([block], [[design3d.OXYZ], [design3d.OXYZ.translation(design3d.X3D)]])
        self.assertTrue(model.is_consistent())
        moved_center = model.step_volume_model(1).primitives[0].bounding_box.center
        self.assertTrue(moved_center.is_close(design3d.Point3D(1, 0, 0)))
        self.assertEqual(len(model.babylon_data()["steps"]), 2)
        # One frame per primitive is expected at each step
        with self.assertRaises(RuntimeError):
            MovingVolumeModel([block], [[design3d.OXYZ, design3d.OXYZ]])


if __name__ == "__main__":
    unittest.main()
