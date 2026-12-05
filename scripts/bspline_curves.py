#!/usr/bin/env python3
"""
A 2D BSpline curve, defined by its degree, control points and knot vector.

Created on Thu Mar 3 2022.

@author: s.bendjebla
"""

import design3d
import design3d.edges

control_points = [
    design3d.Point2D(-0.4544751134860842, 1.5707977686871983),
    design3d.Point2D(-0.4553429239113792, 1.620595708870625),
    design3d.Point2D(-0.45583687948274487, 1.7225897961445817),
    design3d.Point2D(-0.4520590939005643, 1.8859455670744714),
    design3d.Point2D(-0.4432673038692045, 2.0505943691631203),
    design3d.Point2D(-0.43149023009611276, 2.196369778630224),
    design3d.Point2D(-0.41807624324211334, 2.3265228465729813),
    design3d.Point2D(-0.40398926099996524, 2.442576243391531),
    design3d.Point2D(-0.390014646035353, 2.5455258258288014),
    design3d.Point2D(-0.3767380630341135, 2.636436435451037),
    design3d.Point2D(-0.364420681738801, 2.717006060784525),
    design3d.Point2D(-0.352993811394062, 2.790125033607336),
    design3d.Point2D(-0.34264250918889616, 2.856354311373755),
    design3d.Point2D(-0.3334693750607423, 2.9167961005375314),
    design3d.Point2D(-0.3251167944404208, 2.9758770725556776),
    design3d.Point2D(-0.31834827936261717, 3.031890968787418),
    design3d.Point2D(-0.31362756905698363, 3.086173401011527),
    design3d.Point2D(-0.31239657524755504, 3.1230758830026706),
    design3d.Point2D(-0.3124009292097013, -3.141592653588988),
]
knots = [
    0.0,
    0.0625,
    0.125,
    0.1875,
    0.25,
    0.3125,
    0.375,
    0.4375,
    0.5,
    0.5625,
    0.625,
    0.6875,
    0.75,
    0.8125,
    0.875,
    0.9375,
    1.0,
]
knot_multiplicities = [4, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 4]

bspline_curve2d = design3d.edges.BSplineCurve2D(3, control_points, knot_multiplicities, knots)

print("length:", bspline_curve2d.length())
bspline_curve2d.plot()
