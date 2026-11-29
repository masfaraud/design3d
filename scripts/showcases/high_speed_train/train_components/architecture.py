"""
Architecture framework: space allocation, interfaces, design issues and design iterations.

The design of the train goes in two steps:

1. The architecture allocates to each system an envelope (a volume it must stay in) and interfaces (the frames and
   values it shares with the other systems), and a mass budget.
2. Each system is designed in its envelope, at a given detail level, and reports design issues when it cannot respect
   its envelope or its interfaces. The architecture resolves the issues by changing its own parameters, and allocates
   again, until no issue is left or until a maximum number of iterations.

The detail levels are nested like Russian dolls: each level refines the previous one inside the same envelope, so that
a system can be refined later without changing the architecture.
"""

import math
from dataclasses import dataclass, field
from enum import IntEnum

import design3d as d3d

from .base import Box


class DetailLevel(IntEnum):
    """Detail levels of the system designs, each one refining the previous one."""

    # Sizing computations only: the system is shown as the box it requires
    FUNCTIONAL = 0
    # Main parts with simple shapes, enough to check the integration in the train
    COARSE = 1
    # Parts shaped from their manufacturing process
    DETAILED = 2


@dataclass
class Envelope:
    """Volume allocated to a system, as an axis-aligned box in the frame of its car."""

    name: str
    corner1: tuple[float, float, float]
    corner2: tuple[float, float, float]

    @property
    def minimum(self) -> tuple[float, float, float]:
        return tuple(min(a, b) for a, b in zip(self.corner1, self.corner2))

    @property
    def maximum(self) -> tuple[float, float, float]:
        return tuple(max(a, b) for a, b in zip(self.corner1, self.corner2))

    @property
    def sizes(self) -> tuple[float, float, float]:
        return tuple(b - a for a, b in zip(self.minimum, self.maximum))

    def overlap_volume(self, other: "Envelope") -> float:
        """Volume shared with another envelope."""
        volume = 1.0
        for min1, max1, min2, max2 in zip(self.minimum, self.maximum, other.minimum, other.maximum):
            volume *= max(0.0, min(max1, max2) - max(min1, min2))
        return volume

    def overflows(self, minimum: tuple, maximum: tuple, tolerance: float = 1e-6) -> list[tuple[str, float, float]]:
        """
        Sides of a box (in the same frame) that go out of the envelope.

        :return: (side, required, allocated) for each side out of the envelope, for instance ("zmax", 1.21, 1.15).
        """
        sides = []
        for axis, value_min, value_max, allocated_min, allocated_max in zip(
            "xyz", minimum, maximum, self.minimum, self.maximum
        ):
            if value_min < allocated_min - tolerance:
                sides.append((f"{axis}min", value_min, allocated_min))
            if value_max > allocated_max + tolerance:
                sides.append((f"{axis}max", value_max, allocated_max))
        return sides

    def part(self, color=(0.6, 0.6, 0.6), alpha: float = 0.15) -> Box:
        """Transparent box showing the envelope."""
        return Box(self.corner1, self.corner2, color=color, alpha=alpha, name=f"Envelope {self.name}")


@dataclass
class Interface:
    """
    Design interface between two systems: a point in the car frame and named values, such as a height or a span.
    """

    name: str
    systems: tuple[str, str]
    point: tuple[float, float, float]
    values: dict[str, float] = field(default_factory=dict)


@dataclass
class SystemAllocation:
    """What the architecture gives to a system: its envelope, its interfaces, its mass budget and its placement."""

    envelope: Envelope
    interfaces: dict[str, Interface] = field(default_factory=dict)
    mass_budget: float = math.inf
    # Frame placing the system in its car frame
    placement: d3d.Frame3D = d3d.OXYZ


@dataclass
class DesignIssue:
    """
    Problem found while designing a system, reported to the architecture: a quantity of a subject (an envelope, an
    interface or a budget) requires a value that differs from the allocated one.
    """

    system: str
    subject: str
    quantity: str
    required: float
    allocated: float
    unit: str = "mm"
    scale: float = 1000.0

    def __str__(self):
        return (
            f"{self.system}: {self.quantity} of {self.subject} requires {self.required * self.scale:.0f} {self.unit},"
            f" {self.allocated * self.scale:.0f} {self.unit} allocated"
        )


def placed_bounds(minimum: tuple, maximum: tuple, placement: d3d.Frame3D) -> tuple[tuple, tuple]:
    """Bounds, in the parent frame, of a box given by its bounds in the frame of a placed component."""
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


class SystemDesign:
    """
    Mixin of the components designed by a system team: they know their allocation and their detail level, and report
    their design issues.

    The subclasses implement design_issues (interfaces, budgets) and occupied_bounds, the bounds of the volume they
    occupy in their own frame: at the functional level, the sizing computations give them without any geometry.
    """

    system_name = "System"

    def __init__(self, allocation: SystemAllocation, level: DetailLevel):
        self.allocation = allocation
        self.level = level

    def occupied_bounds(self) -> tuple[tuple, tuple]:
        """Bounds of the volume occupied by the system, in its own frame."""
        raise NotImplementedError

    def mass(self) -> float:
        """Estimated mass of the system, in kg."""
        raise NotImplementedError

    def design_issues(self) -> list[DesignIssue]:
        """Issues specific to the system, such as an interface it cannot respect."""
        return []

    def envelope_issues(self) -> list[DesignIssue]:
        """Sides of the occupied volume that go out of the allocated envelope."""
        placed_minimum, placed_maximum = placed_bounds(*self.occupied_bounds(), self.allocation.placement)
        envelope = self.allocation.envelope
        return [
            DesignIssue(self.system_name, f"envelope {envelope.name}", side, required, allocated)
            for side, required, allocated in envelope.overflows(placed_minimum, placed_maximum)
        ]

    def mass_issues(self) -> list[DesignIssue]:
        mass = self.mass()
        if mass > self.allocation.mass_budget:
            return [DesignIssue(self.system_name, "mass budget", "mass", mass, self.allocation.mass_budget, "kg", 1.0)]
        return []

    def issues(self) -> list[DesignIssue]:
        return self.envelope_issues() + self.design_issues() + self.mass_issues()


@dataclass
class IterationRecord:
    """Issues found at an iteration, and the architecture changes made to resolve them."""

    iteration: int
    issues: list[DesignIssue]
    changes: list[str] = field(default_factory=list)

    def __str__(self):
        lines = [f"Iteration {self.iteration}: {len(self.issues)} issue(s)"]
        lines.extend(f"  issue: {issue}" for issue in self.issues)
        lines.extend(f"  change: {change}" for change in self.changes)
        return "\n".join(lines)


class DesignNotConverged(Exception):
    """The design iterations did not lead to a design without issues."""


def iterate_design(architecture, design_systems, max_iterations: int = 5):
    """
    Allocates, designs the systems, and resolves the design issues at the architecture level until no issue is left.

    :param architecture: object with an allocate() method returning the allocations, and a resolve(issues) method
        changing the architecture parameters and returning the list of changes made (empty if it cannot resolve).
    :param design_systems: function designing the systems from the allocations, returning the designs by name.
    :return: the allocations, the designs and the iteration records.
    """
    records = []
    for iteration in range(1, max_iterations + 1):
        allocations = architecture.allocate()
        designs = design_systems(allocations)
        issues = [issue for design in designs.values() for issue in design.issues()]
        record = IterationRecord(iteration, issues)
        records.append(record)
        if not issues:
            return allocations, designs, records
        record.changes = architecture.resolve(issues)
        if not record.changes:
            break
    history = "\n".join(str(record) for record in records)
    raise DesignNotConverged(f"The design did not converge:\n{history}")
