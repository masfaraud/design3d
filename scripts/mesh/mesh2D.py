#!/usr/bin/env python3
"""
A mesh of a square, made by hand with two triangular elements.

Created on Fri May 12 10:04:09 2017

@author: steven
"""

from design3d import mesh as d3dmesh

side = 0.1

node1 = d3dmesh.Node2D(0, 0)
node2 = d3dmesh.Node2D(side, 0)
node3 = d3dmesh.Node2D(side, side)
node4 = d3dmesh.Node2D(0, side)

triangle1 = d3dmesh.TriangularElement2D([node1, node2, node3])
triangle2 = d3dmesh.TriangularElement2D([node1, node3, node4])

elements_group = d3dmesh.ElementsGroup([triangle1, triangle2], "first_element")
square_mesh = d3dmesh.Mesh([elements_group])

print("number of nodes:", len(square_mesh.nodes))
print("area:", triangle1.area + triangle2.area)

square_mesh.plot()
