import unittest

from threadpoolctl import threadpool_info, threadpool_limits

from design3d.utils.blas_threads import single_threaded_blas


def blas_threads():
    """Returns the numbers of threads of the loaded BLAS libraries."""
    return [library["num_threads"] for library in threadpool_info() if library["user_api"] == "blas"]


class TestSingleThreadedBlas(unittest.TestCase):
    def test_context_manager_and_decorator(self):
        with threadpool_limits(limits=2, user_api="blas"):
            original_threads = blas_threads()

            @single_threaded_blas()
            def decorated():
                return blas_threads()

            with single_threaded_blas():
                self.assertTrue(all(threads == 1 for threads in blas_threads()))
                # A nested use keeps the limit, and leaving it does not restore the threads
                self.assertTrue(all(threads == 1 for threads in decorated()))
                self.assertTrue(all(threads == 1 for threads in blas_threads()))
            self.assertEqual(blas_threads(), original_threads)

            self.assertTrue(all(threads == 1 for threads in decorated()))
            self.assertEqual(blas_threads(), original_threads)

    def test_threads_restored_on_exception(self):
        original_threads = blas_threads()
        with self.assertRaises(ValueError), single_threaded_blas():
            raise ValueError
        self.assertEqual(blas_threads(), original_threads)


if __name__ == "__main__":
    unittest.main()
