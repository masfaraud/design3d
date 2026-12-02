Roadmap and current limitations
===============================

What's new
----------

The version 0.1.0 released on April 4, 2023 includes:

- a documentation
- method names follow the pep8 instructions, with possible backward
  compatibility

Current limitations
-------------------

Minimum distances
*****************

- Minimum distances between curved edges (BSpline curves, arcs, ellipses) are computed by numerical minimization.
  Results are accurate to about 1e-6 and may differ in the last digits from one platform to another.
- ``Face3D.face_minimum_distance`` falls back, when no specific method exists for the pair of faces, to the
  distance between the two face triangulations. This is an approximation: its error depends on the mesh
  refinement and is typically around 1e-4 relative. ``Shell3D.minimum_distance`` inherits this limitation.

Performance
***********

- The geometric computations call BLAS and LAPACK, through scipy, on tiny problems with 2 or 3 unknowns. On such
  problems the threads of OpenBLAS cost much more than the computation itself. design3d limits BLAS to a single
  thread in its main entry points (reading a STEP file, building faces from 3D contours, face intersections, Boolean
  operations and minimum distances of shells), and restores the number of threads afterwards. Code calling other
  geometric methods many times can apply the same limit with ``design3d.utils.blas_threads.single_threaded_blas``,
  as a context manager or a decorator:

  .. code-block:: python

      from design3d.utils.blas_threads import single_threaded_blas

      with single_threaded_blas():
          faces = [face.rotation(center, axis, angle) for face in faces]

- matplotlib, trimesh, networkx, scikit-learn, ``scipy.stats`` and ``scipy.integrate`` are imported at their first
  use, so that importing design3d takes about 2 seconds less when they are not needed.

Roadmap
-------

Performance
***********

The following improvements were identified by profiling STEP imports (``aircraft_engine.step`` and
``bracket3.step`` from the scripts) and the test suite. They are sorted by decreasing implementation difficulty.

1. **Analytical intersections of conics.** ``conic_intersections`` and ``Circle2D.ellipse_intersections`` find
   the intersections of circles and ellipses by discretizing one curve, intersecting the other with the
   segments and refining the matching segments (``get_bsplinecurve_intersections``). In the tests of faces, this
   accounts for 37 s of 111 s, and the cylinder/cylinder intersection of ``test_cylindricalface_intersections``
   takes 68 s. The coplanar case reduces to the real roots of a polynomial of degree 4 (for instance by
   substituting the parametric equation of one conic into the implicit equation of the other), and the
   non-coplanar case to the intersection of each conic with the plane of the other. The difficulty is the
   robustness: tangent conics give double roots, which must be detected with a tolerance and not lost or
   duplicated.

2. **A dedicated solver for the point inversion fallback.** ``BSplineSurface3D.point3d_to_2d`` falls back to
   ``point3d_to_2d_minimize`` when the Newton iterations of ``point_inversion`` do not converge, which happens
   for 17 % of the points of ``bracket3.step`` and 52 % of the points of ``aircraft_engine.step``. The fallback
   calls ``scipy.optimize.minimize`` (L-BFGS-B) up to five times, on the distance itself, which is not
   differentiable at its minimum: about 28 iterations per call. Even with a single BLAS thread, it takes 72 % of
   the time of reading ``aircraft_engine.step``, mostly in the overhead of scipy for a problem with 2 unknowns.
   A damped Newton (Levenberg-Marquardt) on the squared distance, projected on the domain bounds, would
   converge in a few iterations without this overhead. It must keep the current handling of periodic seams and
   singular points, which is what the successive starting points of the fallback deal with.

3. **Continuation along curves in** ``bsplinecurve3d_to_2d``. Each discretization point of the curve is
   inverted independently, starting with a grid search on the whole surface (``point_inversion_grid_search``,
   2 to 3 s for the files above). Successive points are close on the surface: starting the Newton iterations
   from the parameters of the previous point would skip the grid search, and avoid most of the fallbacks of
   item 2. The grid search stays needed for the first point, and when the curve crosses a periodic seam or a
   singular point, where the parameters jump.

4. **Projection instead of iterative discretization in** ``get_point_distance_to_edge``. This function, and
   ``get_abscissa_discretization`` that it calls through ``local_discretization``, compute the distance from a point to an edge by refining a
   discretization of the edge into segments, in Python: 18.5 s in the tests of faces. An analytical projection
   for lines and conics, and a Newton projection on the curve parameter for B-spline curves (with the
   discretization as an initial guess only), would replace the refinement loop.
