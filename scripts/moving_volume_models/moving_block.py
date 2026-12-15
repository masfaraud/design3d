#!/usr/bin/env python3
"""
A moving volume model: a block moves and turns step by step, while a second block stays in the global frame.

Created on Mon Jan 27 10:54:45 2020

@author: masfaraud
"""

import tempfile
import webbrowser

import design3d as d3d
from design3d import core, primitives3d

block1 = primitives3d.Block(d3d.OXYZ, color=(0.8, 0.1, 0.1), alpha=0.5, name="Block 1")
block2 = primitives3d.Block(d3d.OXYZ, color=(0.1, 0.1, 0.8), alpha=0.5, name="Block 2")

# At each step, the first block turns around Z and moves along X
moving_frames = [d3d.OXYZ]
for _ in range(4):
    moving_frames.append(moving_frames[-1].rotation(d3d.O3D, d3d.Z3D, 0.1).translation(0.1 * d3d.X3D))

model = core.MovingVolumeModel([block1, block2], [[frame, d3d.OXYZ] for frame in moving_frames])
model.babylonjs()

# The babylon data can be edited before building the page, here to set custom labels of the steps
babylon_data = model.babylon_data()
for i, step in enumerate(babylon_data["steps"]):
    step["label"] = f"custom label {i + 1}"

with tempfile.NamedTemporaryFile(suffix=".html", delete=False, mode="w", encoding="utf-8") as page:
    page.write(model.babylonjs_script(babylon_data, title="Moving block with custom labels"))
webbrowser.open(f"file://{page.name}")
