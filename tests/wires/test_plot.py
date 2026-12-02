"""
Tests of the matplotlib plots of the wires: they draw on an axis and return it, without showing the figure.
"""

import unittest
from unittest import mock

import matplotlib.pyplot as plt

import design3d
from design3d import edges, wires


class TestWiresPlotDoNotShow(unittest.TestCase):
    """The plot methods must not call plt.show(), which blocks the calling script until the window is closed."""

    def tearDown(self):
        plt.close("all")

    def _check_plot_does_not_show(self, wire):
        with mock.patch("matplotlib.pyplot.show") as show:
            ax = wire.plot()
        show.assert_not_called()
        self.assertIsNotNone(ax)

    def test_wire2d_plot(self):
        wire = wires.Wire2D(
            [
                edges.LineSegment2D(design3d.O2D, design3d.Point2D(1, 0)),
                edges.LineSegment2D(design3d.Point2D(1, 0), design3d.Point2D(1, 1)),
            ]
        )
        self._check_plot_does_not_show(wire)

    def test_contour2d_plot(self):
        contour = wires.Contour2D.from_points(
            [design3d.O2D, design3d.Point2D(1, 0), design3d.Point2D(1, 1), design3d.Point2D(0, 1)]
        )
        self._check_plot_does_not_show(contour)

    def test_wire3d_plot(self):
        wire = wires.Wire3D(
            [
                edges.LineSegment3D(design3d.O3D, design3d.Point3D(1, 0, 0)),
                edges.LineSegment3D(design3d.Point3D(1, 0, 0), design3d.Point3D(1, 1, 0)),
            ]
        )
        self._check_plot_does_not_show(wire)

    def test_closed_polygon2d_plot(self):
        polygon = wires.ClosedPolygon2D(
            [design3d.O2D, design3d.Point2D(1, 0), design3d.Point2D(1, 1), design3d.Point2D(0, 1)]
        )
        self._check_plot_does_not_show(polygon)


if __name__ == "__main__":
    unittest.main()
