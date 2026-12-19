"""
Program of the building: its dwellings by type, its social housing, and the parking spaces and bike room it needs.

The developer sets a mix of dwelling types (T1, a studio, to T5, four bedrooms) by their shares, which the living area
of the building turns into numbers of dwellings. The parking spaces are the most of the minimum of the PLU and of a
market target by dwelling type: the PLU of the center of Lyon asks almost nothing, but the dwellings sell with a space,
the large ones more than the small ones. Some spaces are adapted to the disabled (2 %, at least one).

Changing the mix towards larger dwellings is how the program answers a car park that cannot hold the spaces: fewer
dwellings in the same area, so fewer spaces.
"""

import math
from dataclasses import dataclass, field

from housing_components.zoning import Zone

DWELLING_TYPES = ("T1", "T2", "T3", "T4", "T5")
# Mean living area of each dwelling type (surface habitable), in m2
LIVING_AREAS = {"T1": 30.0, "T2": 45.0, "T3": 65.0, "T4": 82.0, "T5": 100.0}
# Main rooms of each dwelling type (living room and bedrooms), which set the bike spaces
MAIN_ROOMS = {"T1": 1, "T2": 2, "T3": 3, "T4": 4, "T5": 5}
# Share of the spaces adapted to the disabled
ADAPTED_SPACES_RATIO = 0.02


def largest_remainder(total: int, shares: dict[str, float]) -> dict[str, int]:
    """Integer numbers summing to a total, proportional to shares (largest remainder method)."""
    weight = sum(shares.values())
    exact = {key: total * share / weight for key, share in shares.items()}
    counts = {key: math.floor(value) for key, value in exact.items()}
    for key in sorted(exact, key=lambda key: exact[key] - counts[key], reverse=True)[: total - sum(counts.values())]:
        counts[key] += 1
    return counts


@dataclass
class Program:
    """
    Dwellings of the building.

    :param mix: share of each dwelling type, in number of dwellings.
    :param market_spaces: parking spaces per dwelling of each type that the market expects.
    :param living_area: living area of the building, to share between the dwellings.
    :param social_ratio: share of social dwellings.
    """

    mix: dict[str, float]
    market_spaces: dict[str, float]
    living_area: float
    social_ratio: float = 0.0
    counts: dict[str, int] = field(init=False)

    def __post_init__(self):
        mean_area = sum(share * LIVING_AREAS[kind] for kind, share in self.mix.items()) / sum(self.mix.values())
        self.counts = largest_remainder(round(self.living_area / mean_area), self.mix)

    @property
    def dwellings(self) -> int:
        """Number of dwellings."""
        return sum(self.counts.values())

    @property
    def cellars(self) -> int:
        """Cellars wished: one per dwelling of two main rooms or more, the studios having none."""
        return sum(count for kind, count in self.counts.items() if MAIN_ROOMS[kind] >= 2)

    @property
    def social_dwellings(self) -> int:
        """Number of social dwellings."""
        return round(self.social_ratio * self.dwellings)

    @property
    def large_dwellings_share(self) -> float:
        """Share of dwellings of 4 rooms or more."""
        return sum(count for kind, count in self.counts.items() if MAIN_ROOMS[kind] >= 4) / max(self.dwellings, 1)

    def parking_spaces(self, zone: Zone, floor_area: float) -> tuple[int, int, int]:
        """Parking spaces of the program: (required by the PLU, expected by the market, adapted to the disabled)."""
        required = zone.parking.required_spaces(self.dwellings, self.social_dwellings, floor_area)
        market = math.ceil(sum(count * self.market_spaces[kind] for kind, count in self.counts.items()) - 1e-9)
        spaces = max(required, market)
        adapted = max(1, math.ceil(ADAPTED_SPACES_RATIO * spaces)) if spaces else 0
        return required, market, adapted

    def bike_room_area(self, zone: Zone, floor_area: float) -> float:
        """Area of the bike room, without the circulations."""
        small = sum(count for kind, count in self.counts.items() if MAIN_ROOMS[kind] <= 2)
        return zone.bikes.room_area(small, self.dwellings - small, floor_area)

    def larger(self) -> "Program":
        """Program with a larger mix: a tenth of the share of the smallest type moved to the next type."""
        mix = dict(self.mix)
        smallest = next(kind for kind in DWELLING_TYPES if mix.get(kind, 0.0) > 0.0)
        following = DWELLING_TYPES[DWELLING_TYPES.index(smallest) + 1]
        moved = min(mix[smallest], 0.1 * sum(mix.values()))
        mix[smallest] -= moved
        mix[following] = mix.get(following, 0.0) + moved
        return Program(
            {kind: share for kind, share in mix.items() if share > 1e-9},
            self.market_spaces,
            self.living_area,
            self.social_ratio,
        )

    def __str__(self):
        mix = ", ".join(f"{count} {kind}" for kind, count in self.counts.items() if count)
        return f"{self.dwellings} dwellings ({mix}), {self.social_dwellings} social"
