"""
A cylinder exported to a STEP file, then read back.

Created on Thu Apr  2 10:51:54 2020

@author: Mack Pro
"""

import os
import tempfile

import design3d as d3d
from design3d import core, primitives3d
from design3d.step import Step

# The frame gives the center and the axis (w) of the cylinder
cylinder = primitives3d.Cylinder(d3d.OXYZ, radius=5e-3, length=0.1, name="Cylinder")
model = core.VolumeModel([cylinder], name="cylinder model")

with tempfile.TemporaryDirectory() as folder:
    file_path = os.path.join(folder, "cylinder.step")
    model.to_step(file_path)
    model2 = Step.from_file(file_path).to_volume_model()

print("volume:", cylinder.volume(), "read back:", model2.primitives[0].volume())
model2.babylonjs()
