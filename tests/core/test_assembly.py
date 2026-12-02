import unittest

import matplotlib.pyplot as plt

import design3d
import design3d.core
import design3d.primitives3d as p3d


class TestAssembly(unittest.TestCase):
    def test_bounding_box(self):
        box1 = p3d.Block(design3d.OXYZ)
        components = [box1, box1]
        positions = [
            design3d.OXYZ,
            design3d.Frame3D(design3d.Point3D(0, 0, 1), design3d.X3D, design3d.Y3D, design3d.Z3D),
        ]
        assembly = design3d.core.Assembly(components, positions)
        self.assertAlmostEqual(assembly.bounding_box.volume(), 2.0)  # add assertion here

    def test_plot(self):
        self.addCleanup(plt.close, "all")
        assembly = design3d.core.Assembly(
            [p3d.Block(design3d.OXYZ), p3d.Block(design3d.OXYZ.translation(2 * design3d.X3D))],
            [design3d.OXYZ, design3d.OXYZ],
        )
        self.assertIsNotNone(assembly.plot())


if __name__ == "__main__":
    unittest.main()
