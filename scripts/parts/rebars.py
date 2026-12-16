"""
Reinforcing bars of the library: the diameters in increasing order along a line.
"""

from parts_grid import parts_grid

from design3d.parts.structures import ReinforcingBar

lines = {
    "EN 10080 - B500B": {diameter: ReinforcingBar(diameter, 0.2) for diameter in ReinforcingBar.standard_diameters()}
}

model = parts_grid(lines, "Reinforcing bars")
model.babylonjs()
