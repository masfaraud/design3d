#!/usr/bin/env python3
"""
Wraps the STL files of the current folder with alpha wraps, a watertight envelope of their triangles.

Created on Tue Aug 10 14:11:53 2021

@author: dasilva
"""

import os

from design3d.cad_simplification import AlphaWrapSimplify
from design3d.core import VolumeModel
from design3d.display import Mesh3D

for stl_file in sorted(os.listdir(os.getcwd())):
    if not stl_file.endswith(".stl"):
        continue
    mesh = Mesh3D.from_stl_file(stl_file)
    volume_model = VolumeModel([mesh], name=stl_file)
    wrapped_model = AlphaWrapSimplify(volume_model=volume_model).simplify(relative_alpha=10, relative_offset=300)

    for wrapped_shell in wrapped_model.get_shells():
        wrapped_shell.color = (1, 0.1, 0.1)
        wrapped_shell.alpha = 0.6
        volume_model.primitives.append(wrapped_shell)
    print(f"{stl_file}: {len(mesh.triangles)} triangles, wrapped in {len(wrapped_model.get_shells())} shell(s)")
    volume_model.babylonjs()
