"""
Design issues: what a design system reports when it cannot meet its requirements, for the others to resolve.
"""

from dataclasses import dataclass


@dataclass
class DesignIssue:
    """
    Issue of a design system.

    :param system: system reporting the issue (car park, ramp, program...).
    :param message: what is wrong, with its values.
    :param blocking: whether the design is not feasible with the issue (else it is only worse).
    """

    system: str
    message: str
    blocking: bool = True

    def __str__(self):
        return f"[{self.system}] {self.message}"
