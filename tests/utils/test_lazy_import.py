import subprocess
import sys
import unittest

from design3d.utils.lazy_import import LazyModule, lazy_import


class TestLazyImport(unittest.TestCase):
    def test_lazy_module(self):
        module = lazy_import("json.decoder")
        self.assertIsInstance(module, LazyModule)
        self.assertEqual(repr(module), "<lazy module 'json.decoder'>")
        self.assertEqual(module.JSONDecoder().decode("[1, 2]"), [1, 2])
        self.assertIn("JSONDecoder", dir(module))
        with self.assertRaises(AttributeError):
            _ = module.not_an_attribute

    def test_import_does_not_import_heavy_dependencies(self):
        # Run in a new interpreter, as the tests already imported these dependencies
        heavy_modules = ["matplotlib", "trimesh", "networkx", "sklearn", "scipy.stats", "scipy.integrate"]
        code = (
            "import sys\n"
            "import design3d.cloud, design3d.primitives2d, design3d.primitives3d, design3d.shells, design3d.step\n"
            f"print([name for name in {heavy_modules!r} if name in sys.modules])"
        )
        result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
        self.assertEqual(result.stdout.strip(), "[]")


if __name__ == "__main__":
    unittest.main()
