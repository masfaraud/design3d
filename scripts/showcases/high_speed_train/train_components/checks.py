"""
Checks of the train: constraints on measured values, and comparisons with the reference train.

Copied from the car showcase, with a unit on the constraints (lengths in mm, masses in t).
"""

import math
from dataclasses import dataclass


@dataclass
class Constraint:
    """Value measured on the train, which must lie between its bounds."""

    name: str
    value: float
    minimum: float = -math.inf
    maximum: float = math.inf
    unit: str = "mm"
    scale: float = 1000.0
    decimals: int = 0
    # Absolute tolerance on the bounds, for the values computed by sums of rounded values
    tolerance: float = 1e-9

    @property
    def is_satisfied(self) -> bool:
        return self.minimum - self.tolerance <= self.value <= self.maximum + self.tolerance

    def __str__(self):
        bounds = []
        if self.minimum > -math.inf:
            bounds.append(f">= {self.minimum * self.scale:.{self.decimals}f}")
        if self.maximum < math.inf:
            bounds.append(f"<= {self.maximum * self.scale:.{self.decimals}f}")
        status = "OK" if self.is_satisfied else "VIOLATED"
        value = f"{self.value * self.scale:.{self.decimals}f}"
        return f"{self.name}: {value} {self.unit} ({' and '.join(bounds)} {self.unit}) {status}"


def check_constraints(constraints: list[Constraint]):
    """Raises an error listing the violated constraints, if any."""
    violated = [constraint for constraint in constraints if not constraint.is_satisfied]
    if violated:
        raise ValueError("Constraints violated:\n" + "\n".join(f"  {c}" for c in violated))


@dataclass
class ReferenceCheck:
    """Value measured on the model compared with the value of the reference train, within a relative tolerance."""

    name: str
    value: float
    reference: float
    tolerance: float = 0.01
    unit: str = "mm"
    scale: float = 1000.0
    decimals: int = 0

    @property
    def deviation(self) -> float:
        return (self.value - self.reference) / self.reference

    @property
    def is_satisfied(self) -> bool:
        return abs(self.deviation) <= self.tolerance

    def __str__(self):
        status = "OK" if self.is_satisfied else "DEVIATION"
        return (
            f"{self.name}: {self.value * self.scale:.{self.decimals}f} {self.unit},"
            f" reference {self.reference * self.scale:.{self.decimals}f}"
            f" {self.unit} ({self.deviation:+.1%}, tolerance {self.tolerance:.0%}) {status}"
        )
