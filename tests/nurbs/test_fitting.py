"""
Unit tests for design3d.nurbs.fitting.

The interpolation functions are compared to a straightforward implementation of the NURBS Book algorithms, that
handles the curves one by one, as the vectorized implementation must give the same results.
"""

import math
import unittest

import numpy as np
from scipy.linalg import lu_factor, lu_solve

from design3d.nurbs import core, fitting


def reference_params_curve(points, centripetal):
    """Chord length or centripetal parametrization of one curve (Equations 9.4 to 9.6 of The NURBS Book)."""
    num_points = len(points)
    cds = np.zeros(num_points + 1)
    cds[num_points] = 1.0
    for i in range(1, num_points):
        distance = np.linalg.norm(points[i] - points[i - 1])
        cds[i] = math.sqrt(distance) if centripetal else distance
    total = np.sum(cds[1:num_points])
    return np.array([np.sum(cds[0 : i + 1]) / total for i in range(num_points)])


def reference_knot_vector(degree, num_points, params):
    """Knot vector by the averaging method (Equation 9.8 of The NURBS Book)."""
    knot_vector = [0.0] * (num_points + degree + 1)
    for i in range(num_points - degree - 1):
        knot_vector[degree + 1 + i] = (1.0 / degree) * sum(params[i + 1 : i + degree + 1])
    for i in range(num_points, num_points + degree + 1):
        knot_vector[i] = 1.0
    return np.array(knot_vector)


def reference_solve(points, degree, params):
    """Global interpolation of one curve at the given parameters."""
    knot_vector = reference_knot_vector(degree, len(points), params)
    matrix = core.build_coeff_matrix(degree, knot_vector, params, len(points))
    return lu_solve(lu_factor(matrix), points)


def reference_interpolate_surface(points, size_u, size_v, degree_u, degree_v, centripetal):
    """Surface interpolation (Algorithm A9.4 of The NURBS Book), curve by curve."""
    grid = points.reshape(size_u, size_v, -1)
    u_k = np.mean([reference_params_curve(grid[:, v], centripetal) for v in range(size_v)], axis=0)
    v_l = np.mean([reference_params_curve(grid[u], centripetal) for u in range(size_u)], axis=0)
    ctrlpts_r = np.stack([reference_solve(grid[:, v], degree_u, u_k) for v in range(size_v)], axis=1)
    ctrlpts = np.stack([reference_solve(ctrlpts_r[u], degree_v, v_l) for u in range(size_u)])
    return (
        ctrlpts.reshape(size_u * size_v, -1),
        reference_knot_vector(degree_u, size_u, u_k),
        reference_knot_vector(degree_v, size_v, v_l),
    )


def tube_grid(size_u, size_v):
    """Points of circles of radius 0.1 along a helix, as for a sweep: size_u circles of size_v points."""
    t = np.linspace(0.0, 2.0, size_u)
    theta = np.linspace(0.0, 2 * math.pi, size_v)
    centers = np.stack([np.cos(t), np.sin(t), 0.3 * t], axis=1)
    offsets = 0.1 * np.stack([np.cos(theta), np.sin(theta), np.zeros(size_v)], axis=1)
    return (centers[:, np.newaxis, :] + offsets[np.newaxis, :, :]).reshape(size_u * size_v, 3)


def random_grid(size_u, size_v):
    return np.random.default_rng(3).random((size_u * size_v, 3)) * 100.0


class TestInterpolateSurface(unittest.TestCase):
    def check_against_reference(self, points, size_u, size_v, degree_u, degree_v):
        scale = np.abs(points).max()
        for centripetal in (False, True):
            with self.subTest(centripetal=centripetal):
                ctrlpts, knots_u, multiplicities_u, knots_v, multiplicities_v = fitting.interpolate_surface(
                    points, size_u, size_v, degree_u, degree_v, centripetal=centripetal
                )
                expected_ctrlpts, expected_kv_u, expected_kv_v = reference_interpolate_surface(
                    points, size_u, size_v, degree_u, degree_v, centripetal
                )
                self.assertEqual(ctrlpts.shape, (size_u * size_v, 3))
                np.testing.assert_allclose(ctrlpts, expected_ctrlpts, rtol=0.0, atol=1e-12 * scale)
                np.testing.assert_allclose(np.repeat(knots_u, multiplicities_u), expected_kv_u, rtol=0.0, atol=1e-12)
                np.testing.assert_allclose(np.repeat(knots_v, multiplicities_v), expected_kv_v, rtol=0.0, atol=1e-12)

    def test_tube(self):
        self.check_against_reference(tube_grid(20, 12), 20, 12, 3, 3)

    def test_random_grid(self):
        self.check_against_reference(random_grid(7, 11), 7, 11, 3, 2)

    def test_extra_points_are_ignored(self):
        # As before the vectorization, only the first size_u * size_v points are used (BSplineSurface3D.merge_with
        # gives one more row of points than size_u when the surfaces do not share an edge)
        points = tube_grid(10, 8)
        size_u, size_v = 9, 8
        result = fitting.interpolate_surface(points, size_u, size_v, 3, 3)
        expected = fitting.interpolate_surface(points[: size_u * size_v].copy(), size_u, size_v, 3, 3)
        self.assertTrue(np.array_equal(result[0], expected[0]))
        np.testing.assert_array_equal(result[1], expected[1])
        np.testing.assert_array_equal(result[3], expected[3])

    def test_interpolates_the_points(self):
        size_u, size_v = 9, 6
        points = tube_grid(size_u, size_v)
        ctrlpts, knots_u, multiplicities_u, knots_v, multiplicities_v = fitting.interpolate_surface(
            points, size_u, size_v, 3, 3
        )
        grid = points.reshape(size_u, size_v, 3)
        u_k = np.mean([reference_params_curve(grid[:, v], False) for v in range(size_v)], axis=0)
        v_l = np.mean([reference_params_curve(grid[u], False) for u in range(size_u)], axis=0)
        basis_u = np.asarray(core.build_coeff_matrix(3, np.repeat(knots_u, multiplicities_u), u_k, size_u))
        basis_v = np.asarray(core.build_coeff_matrix(3, np.repeat(knots_v, multiplicities_v), v_l, size_v))
        evaluated = np.einsum("ik,jl,kld->ijd", basis_u, basis_v, ctrlpts.reshape(size_u, size_v, 3))
        np.testing.assert_allclose(evaluated, grid, rtol=0.0, atol=1e-12)


class TestInterpolateCurve(unittest.TestCase):
    def test_against_reference(self):
        points = np.ascontiguousarray(tube_grid(15, 4).reshape(15, 4, 3)[:, 1])
        for centripetal in (False, True):
            with self.subTest(centripetal=centripetal):
                ctrlpts, knots, multiplicities = fitting.interpolate_curve(points, 3, centripetal)
                params = reference_params_curve(points, centripetal)
                np.testing.assert_allclose(ctrlpts, reference_solve(points, 3, params), rtol=0.0, atol=1e-12)
                np.testing.assert_allclose(
                    np.repeat(knots, multiplicities), reference_knot_vector(3, 15, params), rtol=0.0, atol=1e-12
                )


if __name__ == "__main__":
    unittest.main()
