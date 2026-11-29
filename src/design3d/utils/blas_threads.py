"""
Limitation of the number of BLAS threads during geometric computations.

The geometric computations of design3d call BLAS and LAPACK (through scipy's optimizers and linear solvers) on tiny
problems, typically with 2 or 3 unknowns, a great many times. On such problems, the threads of OpenBLAS cost much
more than the computation: reading a STEP file of B-spline faces is up to 14 times faster on a single BLAS thread.

The limit is applied around the computations of design3d only, and the previous number of threads is restored
afterwards, so that the user's own numpy computations keep their threads.
"""

import contextlib
import threading

from threadpoolctl import ThreadpoolController

_controller = None
_limiter = None
_depth = 0
_lock = threading.Lock()


def _get_controller() -> ThreadpoolController:
    """
    Returns the threadpool controller, created at the first call.

    Creating it inspects the loaded libraries, which takes about a millisecond: it is done once, when numpy and
    scipy, and so their BLAS libraries, are already loaded by design3d.
    """
    global _controller
    if _controller is None:
        _controller = ThreadpoolController()
    return _controller


class single_threaded_blas(contextlib.ContextDecorator):
    """
    Context manager and decorator limiting BLAS libraries to a single thread.

    Nested uses keep the limit of the outermost one and cost nothing, so that the decorator can be put both on entry
    points (such as reading a STEP file) and on the low level methods they call.

    The number of BLAS threads is global to the process: while a thread runs a limited computation, the BLAS calls
    of the other threads are limited too.

    .. code-block:: python

        @single_threaded_blas()
        def my_computation(): ...


        with single_threaded_blas():
            model = step.to_volume_model()
    """

    def __enter__(self):
        global _depth, _limiter
        with _lock:
            _depth += 1
            if _depth == 1:
                _limiter = _get_controller().limit(limits=1, user_api="blas")
        return self

    def __exit__(self, *exc):
        global _depth, _limiter
        with _lock:
            _depth -= 1
            if _depth == 0:
                _limiter.restore_original_limits()
                _limiter = None
        return False
