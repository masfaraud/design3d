"""
Reads an STL file from a stream, and exports its volume model to an HTML page, in a stream.
"""

import io

from design3d.core import VolumeModel
from design3d.display import Mesh3D

with open("simple.stl", "rb") as file:
    mesh = Mesh3D.from_stl_stream(io.BytesIO(file.read()))

volume_model = VolumeModel([mesh])

html_stream = io.StringIO(volume_model.babylonjs_script(volume_model.babylon_data()))
print(f"{len(mesh.triangles)} triangles, HTML page of {len(html_stream.getvalue())} characters")
