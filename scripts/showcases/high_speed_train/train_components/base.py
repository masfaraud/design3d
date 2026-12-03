"""
Recursive data model of the product: copied from the car showcase, to be shared later.

A product is a tree of components: a SubAssembly places child components in its own frame, a Part is a leaf that
builds its geometry. The same component instance can be placed several times (identical cars, bogies, wheelsets),
its geometry is then built only once.

Coordinates of the train: X along the train, from the nose of the leading power car towards the tail, Y to the left,
Z upwards from the top of the rails, in meters.
"""

from functools import cached_property

import design3d as d3d
from design3d.core import Assembly
from design3d.primitives3d import Block, Cylinder


class Component:
    """Node of the product tree."""

    def __init__(self, name: str):
        self.name = name

    def to_design3d(self):
        """Design3d object of this component, expressed in its own frame (built once and cached)."""
        return self.design3d_object

    @cached_property
    def design3d_object(self):
        raise NotImplementedError

    @cached_property
    def bounds(self) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
        """
        Bounds of the component in its own frame. A subassembly composes the bounds of its children through their
        placements: the bounds of a component placed several times are computed once.
        """
        raise NotImplementedError

    def tree(self, indent: int = 0) -> str:
        """Text view of the product tree."""
        return "  " * indent + f"{self.name} ({self.__class__.__name__})"


class Part(Component):
    """Leaf of the product tree: a single solid."""

    color = None
    alpha = 1.0

    def geometry(self):
        """Builds the solid of the part in its own frame."""
        raise NotImplementedError

    @cached_property
    def bounds(self):
        box = self.design3d_object.bounding_box
        return (box.xmin, box.ymin, box.zmin), (box.xmax, box.ymax, box.zmax)

    @cached_property
    def design3d_object(self):
        primitive = self.geometry()
        primitive.name = self.name
        if self.color is not None:
            primitive.color = self.color
        primitive.alpha = self.alpha
        return primitive


def transformed_bounds(bounds, placement: d3d.Frame3D):
    """Bounds, in the parent frame, of a box given by its bounds in the frame of a placed component."""
    minimum, maximum = bounds
    points = [
        placement.local_to_global_coordinates(d3d.Point3D(x, y, z))
        for x in (minimum[0], maximum[0])
        for y in (minimum[1], maximum[1])
        for z in (minimum[2], maximum[2])
    ]
    return (
        tuple(min(point[i] for point in points) for i in range(3)),
        tuple(max(point[i] for point in points) for i in range(3)),
    )


class SubAssembly(Component):
    """Node of the product tree: components placed in the frame of the subassembly."""

    def children(self) -> list[tuple[Component, d3d.Frame3D]]:
        """Child components with the frames positioning them in the subassembly frame."""
        raise NotImplementedError

    @cached_property
    def placed_children(self):
        return self.children()

    @cached_property
    def bounds(self):
        placed = [transformed_bounds(child.bounds, placement) for child, placement in self.placed_children]
        return (
            tuple(min(minimum[i] for minimum, _ in placed) for i in range(3)),
            tuple(max(maximum[i] for _, maximum in placed) for i in range(3)),
        )

    @cached_property
    def design3d_object(self):
        components = [child.to_design3d() for child, _ in self.placed_children]
        positions = [frame for _, frame in self.placed_children]
        return Assembly(components, positions, name=self.name)

    def tree(self, indent: int = 0) -> str:
        lines = [super().tree(indent)]
        counts = {}
        for child, _ in self.placed_children:
            counts[id(child)] = counts.get(id(child), 0) + 1
        seen = set()
        for child, _ in self.placed_children:
            if id(child) in seen:
                continue
            seen.add(id(child))
            child_lines = child.tree(indent + 1).split("\n")
            if counts[id(child)] > 1:
                child_lines[0] += f" x{counts[id(child)]}"
            lines.extend(child_lines)
        return "\n".join(lines)


# Placement helpers


def frame(x: float = 0.0, y: float = 0.0, z: float = 0.0, u=d3d.X3D, v=d3d.Y3D, w=d3d.Z3D) -> d3d.Frame3D:
    """Frame at (x, y, z), axes default to the parent ones."""
    return d3d.Frame3D(d3d.Point3D(x, y, z), u, v, w)


def reversed_frame(x: float = 0.0, y: float = 0.0, z: float = 0.0) -> d3d.Frame3D:
    """
    Frame at (x, y, z) turned by a half turn around the vertical axis: places a component backwards, such as the
    trailing power car. The component must be symmetric with respect to its own XZ plane.
    """
    return d3d.Frame3D(d3d.Point3D(x, y, z), -d3d.X3D, -d3d.Y3D, d3d.Z3D)


def compose(parent: d3d.Frame3D, child: d3d.Frame3D) -> d3d.Frame3D:
    """Frame of a component placed by child in a subassembly itself placed by parent."""

    def vector(local):
        return local.x * parent.u + local.y * parent.v + local.z * parent.w

    return d3d.Frame3D(
        parent.local_to_global_coordinates(child.origin), vector(child.u), vector(child.v), vector(child.w)
    )


def frame_along(point1: d3d.Point3D, point2: d3d.Point3D) -> d3d.Frame3D:
    """Frame at point1 whose w axis points towards point2."""
    w = d3d.Vector3D(point2.x - point1.x, point2.y - point1.y, point2.z - point1.z).unit_vector()
    u = w.deterministic_unit_normal_vector()
    return d3d.Frame3D(point1, u, w.cross(u), w)


# Generic parts


class Box(Part):
    """Axis-aligned box between two opposite corners."""

    def __init__(self, corner1: tuple, corner2: tuple, color=None, alpha: float = 1.0, name: str = "Box"):
        super().__init__(name)
        self.corner1 = corner1
        self.corner2 = corner2
        self.color = color
        self.alpha = alpha

    @classmethod
    def centered(cls, size_x: float, size_y: float, size_z: float, color=None, alpha: float = 1.0, name: str = "Box"):
        """Box centered at the origin."""
        half_sizes = (0.5 * size_x, 0.5 * size_y, 0.5 * size_z)
        return cls(tuple(-size for size in half_sizes), half_sizes, color=color, alpha=alpha, name=name)

    @property
    def sizes(self) -> list[float]:
        return [abs(b - a) for a, b in zip(self.corner1, self.corner2)]

    def volume(self) -> float:
        size_x, size_y, size_z = self.sizes
        return size_x * size_y * size_z

    def geometry(self):
        center = d3d.Point3D(*(0.5 * (a + b) for a, b in zip(self.corner1, self.corner2)))
        sizes = self.sizes
        return Block(d3d.Frame3D(center, sizes[0] * d3d.X3D, sizes[1] * d3d.Y3D, sizes[2] * d3d.Z3D), name=self.name)


class Tube(Part):
    """Cylinder whose axis goes from point1 to point2."""

    def __init__(self, point1: tuple, point2: tuple, diameter: float, color=None, name: str = "Tube"):
        super().__init__(name)
        self.point1 = d3d.Point3D(*point1)
        self.point2 = d3d.Point3D(*point2)
        self.diameter = diameter
        self.color = color

    @property
    def length(self):
        return self.point1.point_distance(self.point2)

    def geometry(self):
        axis_frame = frame_along(self.point1, self.point2)
        center_frame = axis_frame.translation(0.5 * self.length * axis_frame.w)
        return Cylinder(center_frame, 0.5 * self.diameter, self.length, name=self.name)
