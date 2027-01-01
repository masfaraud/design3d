"""
Economics of the building: the prices of its dwellings as sold to the buyers, and the balance of the developer.

The prices of the new dwellings come from the market of each place, in euros including VAT per m2 of living area
(prix du neuf), as the estimates of 2026 publish them (Efficity for the new dwellings of Bourg-la-Reine and of
Villeurbanne; for Lyon 3e, the price of the old dwellings of PAP raised by the ratio of the new to the old prices of
Bourg-la-Reine). Each dwelling sells at that price, raised or lowered by its type (the small dwellings sell dearer
per m2), its floor (higher is dearer, the ground floor less), the terrace of the top floor and the two façades of
a dwelling through the floor. The social dwellings, the cheapest per m2, sell to a social landlord (VEFA), at a
price per m2 excluding taxes; the parking spaces and the cellars sell with the dwellings.

The balance of the developer (compte à rebours) gives what the developer can pay for the plot: the sales excluding
taxes, less the works, the fees, the marketing, the financial costs and the margin of the developer. The works
counted so far are the car park, the cores, the structure and the separating walls, the rest of the works at a cost
per m2 of floor until their own design systems price them.
"""

from dataclasses import dataclass, field

from housing_components import costs

VAT = 0.20
# Price of each dwelling type relative to the price of the place
TYPE_PRICES = {"T1": 1.12, "T2": 1.05, "T3": 1.0, "T4": 0.97, "T5": 0.95}
# Price of a floor relative to the first floor: per level above it, the ground floor, a top floor with its terrace
FLOOR_PREMIUM = 0.01
GROUND_FLOOR_DISCOUNT = 0.06
TOP_FLOOR_PREMIUM = 0.08
# Dwelling through the floor, on two façades
THROUGH_PREMIUM = 0.04
# Fees of the studies and of the control, insurance (dommages-ouvrage), taxes and connections, on the works
FEES_RATIO = 0.12
INSURANCE_RATIO = 0.015
TAXES_RATIO = 0.03
# Marketing and financial costs, and margin of the developer, on the sales excluding taxes
MARKETING_RATIO = 0.05
FINANCIAL_RATIO = 0.025
MARGIN_RATIO = 0.09


@dataclass
class Market:
    """
    Real estate market of a place.

    :param price: price of the new dwellings, including VAT, per m2 of living area.
    :param social_price: price of the social dwellings sold to a social landlord, excluding taxes, per m2.
    :param space_price: price of a parking space, including VAT.
    :param cellar_price: price of a cellar, including VAT.
    :param source: where the price of the dwellings comes from.
    """

    price: float
    social_price: float
    space_price: float
    cellar_price: float
    source: str = ""


def dwelling_price(market: Market, dwelling) -> float:
    """Price of a free market dwelling, including VAT: its area sells for the share of it that is useful."""
    factor = TYPE_PRICES[dwelling.kind]
    if dwelling.level == 0:
        factor *= 1.0 - GROUND_FLOOR_DISCOUNT
    else:
        factor *= 1.0 + FLOOR_PREMIUM * (dwelling.level - 1)
    if dwelling.top:
        factor *= 1.0 + TOP_FLOOR_PREMIUM
    if dwelling.through:
        factor *= 1.0 + THROUGH_PREMIUM
    return market.price * factor * dwelling.living_area * dwelling.quality


def price_dwellings(market: Market, dwellings: list, social_ratio: float):
    """
    Prices of the dwellings: the free market price of each one, then the social share of the dwellings, the cheapest
    per m2, sold to a social landlord.
    """
    for dwelling in dwellings:
        dwelling.social = False
        dwelling.price = dwelling_price(market, dwelling)
    social = round(social_ratio * len(dwellings))
    for dwelling in sorted(dwellings, key=lambda dwelling: dwelling.price / dwelling.living_area)[:social]:
        dwelling.social = True
        dwelling.price = market.social_price * dwelling.living_area


def separating_walls(layout, structure) -> tuple[float, float]:
    """
    Length of the walls between the dwellings and along the corridors, and the part of it that the bearing walls of
    the structure make already.
    """
    total = on_structure = 0.0
    for level, walls in layout.separating_walls.items():
        bearing = structure.walls.get(level, []) if structure is not None else []
        for start, end in walls:
            length = ((end[0] - start[0]) ** 2 + (end[1] - start[1]) ** 2) ** 0.5
            total += length
            on_structure += min(length, sum(_overlap(start, end, wall) for wall in bearing))
    return total, on_structure


def _overlap(start, end, wall, tolerance: float = 0.3) -> float:
    """Length of a segment along a wall, both parallel to an axis and on the same line."""
    (a0, b0), (a1, b1) = start, end
    (c0, d0), (c1, d1) = wall
    for along in (0, 1):
        across = 1 - along
        if (
            abs((a0, b0)[across] - (a1, b1)[across]) < 1e-6
            and abs((c0, d0)[across] - (c1, d1)[across]) < 1e-3
            and abs((a0, b0)[across] - (c0, d0)[across]) < tolerance
        ):
            low = max(min((a0, b0)[along], (a1, b1)[along]), min((c0, d0)[along], (c1, d1)[along]))
            high = min(max((a0, b0)[along], (a1, b1)[along]), max((c0, d0)[along], (c1, d1)[along]))
            return max(high - low, 0.0)
    return 0.0


@dataclass
class Balance:
    """
    Balance of the developer for a design of the building.

    :param name: design balanced.
    :param sales: sales including VAT (free dwellings, parking spaces and cellars) and social dwellings excluding
        taxes, by item.
    :param works: works, excluding taxes, by item.
    :param plot_area: area of the plot.
    :param floor_area: floor area of the building (surface de plancher), for the land charge per m2.
    """

    name: str
    sales: dict[str, float]
    works: dict[str, float]
    plot_area: float
    floor_area: float
    lines: dict[str, float] = field(default_factory=dict)

    def __post_init__(self):
        revenue = (
            self.sales["free dwellings"] / (1.0 + VAT)
            + self.sales["social dwellings"]
            + (self.sales["parking spaces"] + self.sales["cellars"]) / (1.0 + VAT)
        )
        works = sum(self.works.values())
        self.lines = {
            "sales excluding taxes": revenue,
            "works": works,
            "fees, insurance and taxes": works * (FEES_RATIO + INSURANCE_RATIO + TAXES_RATIO),
            "marketing and financial costs": revenue * (MARKETING_RATIO + FINANCIAL_RATIO),
            "margin of the developer": revenue * MARGIN_RATIO,
        }
        self.lines["land charge"] = revenue - sum(
            value for key, value in self.lines.items() if key != "sales excluding taxes"
        )

    @property
    def land_charge(self) -> float:
        """What the developer can pay for the plot (charge foncière admissible)."""
        return self.lines["land charge"]

    def report(self) -> list[str]:
        """Report of the balance."""
        lines = [
            f"balance of {self.name}: sales "
            + ", ".join(f"{key} {value / 1e6:.2f} M€" for key, value in self.sales.items() if value),
            "  works " + ", ".join(f"{key} {value / 1e6:.2f} M€" for key, value in self.works.items() if value),
        ]
        lines.append(
            "  "
            + ", ".join(f"{key} {value / 1e6:.2f} M€" for key, value in self.lines.items())
            + f": {self.land_charge / self.plot_area:.0f} € per m2 of plot, "
            f"{self.land_charge / self.floor_area:.0f} € per m2 of floor"
        )
        return lines


def balance(name: str, market: Market, layout, car_park, structure, floor_area: float, plot_area: float) -> Balance:
    """Balance of the developer for the dwellings of a layout, over a car park and a structure."""
    free = sum(dwelling.price for dwelling in layout.dwellings if not dwelling.social)
    social = sum(dwelling.price for dwelling in layout.dwellings if dwelling.social)
    spaces = car_park.capacity if car_park is not None else 0
    cellars = car_park.cellars if car_park is not None else 0
    sales = {
        "free dwellings": free,
        "social dwellings": social,
        "parking spaces": spaces * market.space_price,
        "cellars": min(cellars, len(layout.dwellings)) * market.cellar_price,
    }
    walls, on_structure = separating_walls(layout, structure)
    smoke, _ = layout.smoke_control()
    works = {
        "car park": car_park.costs()[0] if car_park is not None else 0.0,
        "cores": layout.cores.costs()[0] + smoke,
        "structure": structure.costs()[0] if structure is not None else 0.0,
        "separating walls": (walls - on_structure) * layout.floor_height * costs.SEPARATING_WALL_COST,
        "partitions": sum(dwelling.partitions for dwelling in layout.dwellings)
        * layout.floor_height
        * costs.PARTITION_COST,
        "doors": sum(
            (len(dwelling.doors) - 1) * costs.INTERIOR_DOOR_COST + costs.ENTRANCE_DOOR_COST
            for dwelling in layout.dwellings
        ),
        "drainage": layout.drainage.cost() if layout.drainage is not None else 0.0,
        "windows": sum(dwelling.glazing for dwelling in layout.dwellings) * costs.WINDOW_COST,
        "rest of the works": floor_area * costs.OTHER_WORKS_COST,
    }
    return Balance(name, sales, works, plot_area, floor_area)


def price_list(layout) -> list[str]:
    """Prices of the dwellings by type, as sold to the buyers."""
    lines = []
    for kind in ("T1", "T2", "T3", "T4", "T5"):
        dwellings = [dwelling for dwelling in layout.dwellings if dwelling.kind == kind and not dwelling.social]
        if not dwellings:
            continue
        prices = [dwelling.price for dwelling in dwellings]
        areas = [dwelling.living_area for dwelling in dwellings]
        lines.append(
            f"{kind}: {len(dwellings)} free, {min(areas):.0f} to {max(areas):.0f} m2, "
            f"{min(prices) / 1000:.0f} to {max(prices) / 1000:.0f} k€ including VAT, "
            f"{sum(prices) / sum(areas):.0f} €/m2 on average"
        )
    social = [dwelling for dwelling in layout.dwellings if dwelling.social]
    if social:
        lines.append(
            f"social: {len(social)} dwellings sold to a social landlord, "
            f"{sum(dwelling.living_area for dwelling in social):.0f} m2, "
            f"{sum(dwelling.price for dwelling in social) / 1e6:.2f} M€ excluding taxes"
        )
    return lines
