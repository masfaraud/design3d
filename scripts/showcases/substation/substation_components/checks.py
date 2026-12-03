"""
Checks of the substation: constraints on values measured on the design.

Same as the checks of the train showcase, with lengths in mm by default.
"""

import math
from dataclasses import dataclass


@dataclass
class Constraint:
    """Value measured on the design, which must lie between its bounds."""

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
