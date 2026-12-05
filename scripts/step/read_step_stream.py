"""
Reads a STEP file from a stream, and exports its volume model to an HTML page, in a stream.
"""

import io

from design3d.step import Step

with open("shell0.step", "rb") as file:
    step = Step.from_stream(io.BytesIO(file.read()))

volume_model = step.to_volume_model()

html_stream = io.StringIO(volume_model.babylonjs_script(volume_model.babylon_data()))
print(f"{len(volume_model.primitives)} primitives, HTML page of {len(html_stream.getvalue())} characters")
