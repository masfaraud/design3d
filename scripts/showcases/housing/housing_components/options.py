"""
Design options: each design system proposes several designs, with their costs and their performances, instead of a
single one. A global optimizer then makes the synthesis of the performances and the costs of the building, trading
for instance the spaces and the comfort of the car park for the dwellings of its ground floor.

A system keeps its options that no other one beats on all its objectives (the Pareto front).
"""

from dataclasses import dataclass, field

from housing_components.issues import DesignIssue

# Years of operation counted in the cost of an option: the yearly costs over 30 years, discounted at 3 %
LIFECYCLE_YEARS = 20.0


@dataclass
class DesignOption:
    """
    Design proposed by a design system.

    :param system: system proposing the design.
    :param name: what the design is.
    :param construction_cost: cost of construction, excluding taxes, in euros.
    :param yearly_cost: cost of operation and maintenance per year, in euros.
    :param performances: performances of the design, by name.
    :param design: the design itself.
    :param issues: issues of the design that do not make it infeasible.
    """

    system: str
    name: str
    construction_cost: float
    yearly_cost: float
    performances: dict[str, float]
    design: object = None
    issues: list[DesignIssue] = field(default_factory=list)

    @property
    def lifecycle_cost(self) -> float:
        """Cost of construction and of operation over the years counted."""
        return self.construction_cost + LIFECYCLE_YEARS * self.yearly_cost


def dominates(first: tuple, second: tuple) -> bool:
    """Whether objectives (all to minimize) are at least as good as others on all, and better on one."""
    return all(a <= b for a, b in zip(first, second)) and any(a < b for a, b in zip(first, second))


def pareto_front(items: list, objectives) -> list:
    """Items that no other item dominates, objectives giving the tuple of an item to minimize."""
    values = [objectives(item) for item in items]
    return [
        item
        for item, value in zip(items, values)
        if not any(dominates(other, value) for other in values if other is not value)
    ]
