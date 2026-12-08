"""
Checks that the methods of design3d.curves that build edges, wires, surfaces or faces work when only design3d.curves is
imported: the modules they use must be imported by design3d.curves, not by the caller.
"""

import subprocess
import sys
import textwrap
import unittest

CASES = {
    "Line2D.is_between_points": """
        line = curves.Line2D(design3d.O2D, design3d.Point2D(1, 0))
        assert line.is_between_points(design3d.Point2D(0.5, -1), design3d.Point2D(0.5, 1))
    """,
    "Circle2D.split": """
        circle = curves.Circle2D(design3d.OXY, 1)
        arcs = circle.split(design3d.Point2D(1, 0), design3d.Point2D(-1, 0))
        assert len(arcs) == 2
    """,
    "Circle2D.cut_by_line": """
        circle = curves.Circle2D(design3d.OXY, 1)
        contours = circle.cut_by_line(curves.Line2D(design3d.O2D, design3d.Point2D(1, 0)))
        assert len(contours) == 2
    """,
    "Circle3D.split": """
        circle = curves.Circle3D(design3d.OXYZ, 1)
        arcs = circle.split(design3d.Point3D(1, 0, 0), design3d.Point3D(-1, 0, 0))
        assert len(arcs) == 2
    """,
    "Circle3D.extrusion": """
        circle = curves.Circle3D(design3d.OXYZ, 1)
        faces = circle.extrusion(design3d.Vector3D(0, 0, 2))
        assert len(faces) == 1
    """,
    "Circle3D.revolution": """
        circle = curves.Circle3D(design3d.Frame3D(design3d.Point3D(3, 0, 0), design3d.X3D, design3d.Z3D,
                                                  -design3d.Y3D), 1)
        faces = circle.revolution(design3d.O3D, design3d.Z3D, 1.0)
        assert len(faces) == 1
    """,
    "Ellipse3D.trim": """
        ellipse = curves.Ellipse3D(2, 1, design3d.OXYZ)
        arc = ellipse.trim(design3d.Point3D(2, 0, 0), design3d.Point3D(0, 1, 0))
        assert arc.__class__.__name__ == "ArcEllipse3D"
    """,
}


class TestCurvesImports(unittest.TestCase):
    def test_methods_with_only_curves_imported(self):
        for name, case in CASES.items():
            with self.subTest(name):
                code = "import design3d\nimport design3d.curves as curves\n" + textwrap.dedent(case)
                result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False)
                self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
