"""
Checks that the methods of design3d.edges that build wires, surfaces or faces work when only design3d.edges is
imported: the modules they use must be imported by design3d.edges, not by the caller.
"""

import subprocess
import sys
import textwrap
import unittest

CASES = {
    "FullArc2D.polygonization": """
        arc = edges.FullArc2D(curves.Circle2D(design3d.OXY, 1), design3d.Point2D(1, 0))
        polygon = arc.polygonization()
        assert polygon.__class__.__name__ == "ClosedPolygon2D"
    """,
    "LineSegment3D.extrusion": """
        line_segment = edges.LineSegment3D(design3d.O3D, design3d.Point3D(1, 0, 0))
        faces = line_segment.extrusion(design3d.Vector3D(0, 0, 2))
        assert len(faces) == 1
    """,
    "LineSegment3D.revolution cylindrical": """
        line_segment = edges.LineSegment3D(design3d.Point3D(1, 0, 0), design3d.Point3D(1, 0, 1))
        faces = line_segment.revolution(design3d.O3D, design3d.Z3D, 1.0)
        assert len(faces) == 1
    """,
    "LineSegment3D.revolution conical": """
        line_segment = edges.LineSegment3D(design3d.Point3D(1, 0, 0), design3d.Point3D(2, 0, 1))
        faces = line_segment.revolution(design3d.O3D, design3d.Z3D, 1.0)
        assert len(faces) == 1
    """,
    "LineSegment3D.revolution planar": """
        line_segment = edges.LineSegment3D(design3d.Point3D(1, 0, 0), design3d.Point3D(2, 0, 0))
        for angle in (1.0, 2 * math.pi):
            faces = line_segment.revolution(design3d.O3D, design3d.Z3D, angle)
            assert len(faces) == 1
    """,
    "Arc3D.extrusion": """
        arc = edges.Arc3D.from_3_points(
            design3d.Point3D(1, 0, 0), design3d.Point3D(0, 1, 0), design3d.Point3D(-1, 0, 0)
        )
        faces = arc.extrusion(design3d.Vector3D(0, 0, 2))
        assert len(faces) == 1
    """,
    "Arc3D.revolution spherical": """
        arc = edges.Arc3D.from_3_points(
            design3d.Point3D(0, 0, 1), design3d.Point3D(math.sqrt(0.5), 0, math.sqrt(0.5)), design3d.Point3D(1, 0, 0)
        )
        faces = arc.revolution(design3d.O3D, design3d.Z3D, 1.0)
        assert len(faces) == 1
    """,
    "Arc3D.revolution toroidal": """
        arc = edges.Arc3D.from_3_points(
            design3d.Point3D(3, 0, 1), design3d.Point3D(4, 0, 0), design3d.Point3D(3, 0, -1)
        )
        faces = arc.revolution(design3d.O3D, design3d.Z3D, 1.0)
        assert len(faces) == 1
    """,
    "BSplineCurve3D.revolution": """
        bspline = edges.BSplineCurve3D.from_points_interpolation(
            [design3d.Point3D(1, 0, 0), design3d.Point3D(2, 0, 1), design3d.Point3D(1.5, 0, 2)], 2
        )
        face = bspline.revolution(design3d.O3D, design3d.Z3D, 1.0)
        assert face.__class__.__name__ == "RevolutionFace3D"
    """,
    "BSplineCurve3D.from_bsplines": """
        bspline1 = edges.BSplineCurve3D.from_points_interpolation(
            [design3d.O3D, design3d.Point3D(1, 1, 0), design3d.Point3D(2, 0, 0)], 2
        )
        bspline2 = edges.BSplineCurve3D.from_points_interpolation(
            [design3d.Point3D(2, 0, 0), design3d.Point3D(3, -1, 0), design3d.Point3D(4, 0, 0)], 2
        )
        bspline = edges.BSplineCurve3D.from_bsplines([bspline1, bspline2])
        assert bspline.start.is_close(design3d.O3D) and bspline.end.is_close(design3d.Point3D(4, 0, 0))
    """,
}


class TestEdgesImports(unittest.TestCase):
    def test_methods_with_only_edges_imported(self):
        for name, case in CASES.items():
            with self.subTest(name):
                code = (
                    "import math\nimport design3d\nimport design3d.curves as curves\nimport design3d.edges as edges\n"
                )
                code += textwrap.dedent(case)
                result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False)
                self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
