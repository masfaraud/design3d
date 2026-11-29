"""
Lazy import of heavy dependencies.

Plotting (matplotlib), mesh processing (trimesh) and graph (networkx) libraries take seconds to import, while most
computations never use them. A module imported with `lazy_import` is only imported at the first access to one of its
attributes, so that importing design3d does not pay for them.
"""

import importlib


class LazyModule:
    """
    Proxy of a module, imported at the first access to one of its attributes.

    :param module_name: The full name of the module, for instance `matplotlib.pyplot`.
    """

    def __init__(self, module_name: str):
        self._module_name = module_name

    def _module(self):
        """Returns the module, importing it at the first call (it is then cached in `sys.modules`)."""
        return importlib.import_module(self._module_name)

    def __getattr__(self, attribute_name: str):
        # Only called for attributes the proxy does not have, that is the attributes of the module
        return getattr(self._module(), attribute_name)

    def __dir__(self):
        return dir(self._module())

    def __repr__(self):
        return f"<lazy module '{self._module_name}'>"


def lazy_import(module_name: str) -> LazyModule:
    """
    Returns a proxy of a module, that imports it only when one of its attributes is used.

    :param module_name: The full name of the module, for instance `matplotlib.pyplot`.
    """
    return LazyModule(module_name)
