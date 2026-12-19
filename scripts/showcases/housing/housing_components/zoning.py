"""
Rules of the zones of the local urban plans (PLU) on the plots of the showcase.

The rules are transcribed from the written regulations ("règlement écrit") of the PLU, with the references of their
articles, and from their graphic rules when the PLU publishes them as open data (the graphic heights of the PLU-H of
Lyon, read from the site, see site.py):

- PLUi Vallée Sud Grand Paris (approved on 11/12/2024, modified on 10/12/2025), zone U3a with the indices E2 (emprise
  au sol), T3 (pleine terre), H19 (height) and A1 (setback from the street), in Bourg-la-Reine,
- PLU-H of the Métropole de Lyon (modification n°4, 2024), zones UCe3a (Lyon 3e) and URm1 (Villeurbanne).

Where a rule is ambiguous, the zone takes the strict reading, and says so in its notes. The rules that only depend on
the program (parking, bikes, social housing, typologies) are methods of the zone, used once the program is known.
"""

import math
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Setback:
    """
    Minimum distance of a façade to a limit or to another façade: ratio * façade height + offset, between a minimum
    and a maximum (a fixed distance has no ratio).
    """

    ratio: float = 0.0
    offset: float = 0.0
    minimum: float = 0.0
    maximum: float = math.inf

    def distance(self, facade_height: float) -> float:
        """Minimum distance for a façade of a height."""
        return min(max(self.ratio * facade_height + self.offset, self.minimum), self.maximum)

    def __str__(self):
        if self.ratio == 0.0:
            return f"{max(self.offset, self.minimum):g} m"
        text = f"{self.ratio:.3g} Hf" if self.offset == 0.0 else f"{self.ratio:.3g} Hf {self.offset:+g} m"
        if self.minimum:
            text += f", min {self.minimum:g} m"
        if self.maximum < math.inf:
            text += f", max {self.maximum:g} m"
        return text


@dataclass(frozen=True)
class LimitRule:
    """
    Implantation of the building relative to a separative limit.

    :param on_limit: whether a façade without windows may stand on the limit.
    :param setback: setback of a façade with windows (the habitable façades), when it does not stand on the limit.
    :param reference: article of the regulation.
    """

    on_limit: bool
    setback: Setback
    reference: str = ""

    def distance(self, facade_height: float) -> float:
        """Distance of the envelope to the limit: on it when allowed, else the setback of a façade with windows."""
        return 0.0 if self.on_limit else self.setback.distance(facade_height)


@dataclass(frozen=True)
class TopFloor:
    """
    Crowning of the building over its façade height, the "demi-étage" of the top.

    :param kind: "attic" (a level set back from the street façades, on a flat roof) or "mansard" (a roof whose
        lower slope, the brisis, is steep).
    :param height: height of the crowning over the façade height.
    :param street_setback: setback of an attic from the street façades.
    :param max_area_ratio: maximum area of an attic over the area of the level under it.
    :param slope: angle of the brisis of a mansard roof from the horizontal, in degrees.
    :param equipment: where the technical equipment of the roof (lift overruns, heat pumps, air conditioning units)
        may stand.
    :param reference: article of the regulation.
    """

    kind: str
    height: float
    street_setback: float = 0.0
    max_area_ratio: float = 1.0
    slope: float = 90.0
    equipment: str = ""
    reference: str = ""


@dataclass(frozen=True)
class ParkingRule:
    """
    Car parking spaces required by the PLU: the most of a number per dwelling and a number per floor area.

    :param per_dwelling: spaces per free market dwelling.
    :param per_social_dwelling: spaces per social dwelling.
    :param floor_area_per_space: floor area (surface de plancher) per space, when the PLU gives one.
    :param none_up_to: no space is required when the total is at most this.
    :param underground_from_floor_area_ratio: the spaces must be underground from this ratio of the floor area to
        the plot area (0: always, infinite: never).
    :param reference: article of the regulation.
    """

    per_dwelling: float
    per_social_dwelling: float
    floor_area_per_space: float = math.inf
    none_up_to: int = 0
    underground_from_floor_area_ratio: float = math.inf
    reference: str = ""

    def required_spaces(self, dwellings: int, social_dwellings: int, floor_area: float) -> int:
        """Number of spaces required, rounded half up."""
        per_dwelling = (dwellings - social_dwellings) * self.per_dwelling + social_dwellings * self.per_social_dwelling
        spaces = math.floor(max(per_dwelling, floor_area / self.floor_area_per_space) + 0.5)
        return 0 if spaces <= self.none_up_to else spaces


@dataclass(frozen=True)
class BikeRule:
    """
    Bike spaces required by the PLU.

    :param small_dwelling_spaces: spaces per dwelling of at most 2 main rooms.
    :param large_dwelling_spaces: spaces per dwelling of 3 main rooms or more.
    :param area_per_space: area of a space, without the circulations.
    :param floor_area_ratio: area of the bike room per floor area, when the PLU gives one.
    :param reference: article of the regulation.
    """

    small_dwelling_spaces: int
    large_dwelling_spaces: int
    area_per_space: float = 1.5
    floor_area_ratio: float = 0.0
    reference: str = ""

    def room_area(self, small_dwellings: int, large_dwellings: int, floor_area: float) -> float:
        """Area of the bike room, without the circulations."""
        spaces = small_dwellings * self.small_dwelling_spaces + large_dwellings * self.large_dwelling_spaces
        return max(spaces * self.area_per_space, floor_area * self.floor_area_ratio)


@dataclass(frozen=True)
class Zone:
    """
    Rules of a zone of a PLU that shape the building.

    :param name: name of the zone.
    :param document: PLU of the zone.
    :param street_setback: minimum setback of the façades from the street.
    :param max_street_setback: maximum setback of the façades from the street (0: on the street line).
    :param street_band_depth: depth of the band along the streets (BCP in Lyon) where the lateral limits rules of the
        band apply, and beyond which the rules of the back of the plot apply.
    :param lateral_in_band: rule of the lateral limits in the band along the streets.
    :param lateral_beyond_band: rule of the lateral limits beyond the band.
    :param rear: rule of the rear limit.
    :param facade_height: maximum façade height (at the gutter or the acrotère), when the regulation writes it; else
        the graphic height of the PLU at the place.
    :param top_floor: crowning over the façade height.
    :param storey_height: floor to floor height of a level, to count the levels under the façade height.
    :param ground_floor_height: minimum floor to floor height of the ground floor on the street, for the buildings
        from a façade height (ground_floor_from_height).
    :param footprint_ratio: maximum footprint (emprise au sol) over the plot area.
    :param footprint_ratio_beyond_band: maximum footprint of the dwellings over the area beyond the band.
    :param open_ground_ratio: minimum ground in open soil (pleine terre, with nothing built under it) over the plot.
    :param parking: car parking spaces.
    :param bikes: bike spaces.
    :param social_housing: (minimum floor area of the program, share of social housing) from which the share applies.
    :param large_dwellings: (minimum floor area of the program, share of dwellings of 4 rooms or more).
    :param ramp_flat_length: length from the street over which the ramp of the car park has a slope of at most 5 %.
    :param ramp_max_slope: maximum slope of the ramp of the car park.
    :param vehicle_accesses: number of vehicle accesses allowed.
    :param clay_risk: exposure of the plot to the shrinking and swelling of the clays (Géorisques), not a rule of the
        PLU, for the foundations: low, medium or strong.
    :param notes: ambiguities, and the reading taken.
    :param references: articles of the regulation, by rule.
    """

    name: str
    document: str
    street_setback: float
    max_street_setback: float
    street_band_depth: float
    lateral_in_band: LimitRule
    lateral_beyond_band: LimitRule
    rear: LimitRule
    facade_height: float | None
    top_floor: TopFloor
    storey_height: float
    ground_floor_height: float = 0.0
    ground_floor_from_height: float = math.inf
    footprint_ratio: float = 1.0
    footprint_ratio_beyond_band: float = 1.0
    open_ground_ratio: float = 0.0
    parking: ParkingRule = None
    bikes: BikeRule = None
    social_housing: tuple[tuple[float, float], ...] = ()
    large_dwellings: tuple[float, float] | None = None
    ramp_flat_length: float = 0.0
    ramp_max_slope: float = 0.18
    vehicle_accesses: int = 1
    clay_risk: str = "low"
    notes: tuple[str, ...] = ()
    references: dict = field(default_factory=dict)

    def levels(self, facade_height: float, on_street: bool = True) -> int:
        """Number of levels under a façade height, the ground floor included."""
        if on_street and facade_height >= self.ground_floor_from_height:
            return 1 + math.floor((facade_height - self.ground_floor_height) / self.storey_height + 1e-9)
        return math.floor(facade_height / self.storey_height + 1e-9)

    def social_housing_ratio(self, floor_area: float) -> float:
        """Share of social housing required for a program of a floor area."""
        ratio = 0.0
        for minimum_floor_area, share in self.social_housing:
            if floor_area >= minimum_floor_area:
                ratio = share
        return ratio


U3A_BOURG_LA_REINE = Zone(
    name="U3a E2 T3 H19 A1 (Bourg-la-Reine)",
    document="PLUi Vallée Sud Grand Paris",
    street_setback=2.0,
    max_street_setback=math.inf,
    # The lateral limits may be built on within 30 m of the street
    street_band_depth=30.0,
    lateral_in_band=LimitRule(True, Setback(offset=8.0), "4.4.2.2.2, p.232"),
    lateral_beyond_band=LimitRule(False, Setback(offset=8.0), "4.4.2.2.2, p.232"),
    rear=LimitRule(False, Setback(offset=8.0), "4.4.2.2.2, p.233"),
    facade_height=11.0,
    top_floor=TopFloor(
        "mansard",
        height=2.0,
        slope=70.0,
        equipment="on the roof terrace, at least 3 m back from the façades seen from the street; no air conditioning "
        "unit on these façades",
        reference="H19 4.4.2.5.1 p.247; roofs 3.5.3.4.1 p.95; superstructures 3.5.3.4.4 p.97",
    ),
    # No minimum in the PLU: a usual floor to floor height
    storey_height=2.9,
    footprint_ratio=0.5,
    open_ground_ratio=0.35,
    parking=ParkingRule(1.0, 0.5, reference="3.3.5.1, p.47"),
    bikes=BikeRule(1, 2, 1.5, reference="3.3.5.3, p.51"),
    social_housing=((800.0, 0.30),),
    ramp_flat_length=4.0,
    ramp_max_slope=0.18,
    vehicle_accesses=1,
    clay_risk="strong",
    notes=(
        "Height: 11 m at the gutter or the acrotère and 13 m at the ridge; strict reading, the 2 m over 11 m only "
        "serve a pitched or mansard roof (brisis at most 70°), not a flat roof attic.",
        "Social housing: 30 % from 800 m2 of floor area, read from the label '30 800' of the plan 6.13, not checked.",
        "Rue de Fontenay is the D 74: one vehicle access for the 37 m frontage.",
    ),
    references={
        "street setback": "A1, 4.4.2.1.1, p.227",
        "footprint": "E2, 4.4.2.4.1, p.242",
        "height": "H19, 4.4.2.5.1, p.247",
        "open ground": "T3, 4.4.3.1.1, p.252",
        "ramp": "3.3.5.2, p.50",
    },
)

UCE3A_LYON = Zone(
    name="UCe3a (Lyon 3e)",
    document="PLU-H Métropole de Lyon",
    street_setback=0.0,
    max_street_setback=0.0,
    street_band_depth=20.0,
    # Continuous street front from limit to limit in the band
    lateral_in_band=LimitRule(True, Setback(ratio=1.0, offset=-4.0, minimum=4.0), "UCe3 2.2, L7754"),
    # Beyond the band: on the limit, or Hf - 4 m (façades longer than 15 m), at least 4 m
    lateral_beyond_band=LimitRule(True, Setback(ratio=1.0, offset=-4.0, minimum=4.0), "UCe3 2.2, L7758-7766"),
    rear=LimitRule(True, Setback(ratio=1.0, offset=-4.0, minimum=4.0), "UCe3 2.2, L7758-7766"),
    facade_height=None,
    top_floor=TopFloor(
        "attic",
        height=4.0,
        street_setback=2.5,
        max_area_ratio=0.6,
        equipment="inside the attic volume (heat pumps, technical rooms, lift overruns)",
        reference="VETC intermédiaire, L8049; attic L3427-3465; equipment L3394-3423",
    ),
    storey_height=2.75,
    ground_floor_height=3.5,
    ground_floor_from_height=16.0,
    footprint_ratio_beyond_band=0.5,
    open_ground_ratio=0.15,
    parking=ParkingRule(0.1, 0.1, 690.0, none_up_to=3, underground_from_floor_area_ratio=0.0, reference="sector Aa"),
    bikes=BikeRule(1, 2, 1.5, floor_area_ratio=3.0 / 60.0, reference="L4483-4528"),
    social_housing=((800.0, 0.30), (1500.0, 0.35), (5000.0, 0.45)),
    ramp_flat_length=5.0,
    ramp_max_slope=0.18,
    vehicle_accesses=1,
    notes=(
        "Heights: graphic, 16 m in the band along the street and 7 m beyond (PLU-H open data).",
        "Heritage perimeter A2 'Paul Bert / Lacassagne' on the plot: its rules (part III) are not transcribed.",
        "Ramp: no maximum slope in the PLU-H, 18 % taken from NF P 91-120; ramp built into the façade.",
    ),
    references={
        "band": "BCP 20 m, L7639",
        "footprint beyond band": "L7902-7906",
        "height": "graphic, L7984-7988",
        "open ground": "CPT 15 %, L8196",
        "parking": "sector Aa, L4274-4318; underground L8701",
        "ramp": "5 m at 5 %, L4078-4080; in the façade, L8525",
    },
)

URM1_VILLEURBANNE = Zone(
    name="URm1 (Villeurbanne)",
    document="PLU-H Métropole de Lyon",
    street_setback=0.0,
    max_street_setback=5.0,
    street_band_depth=20.0,
    # Frontages longer than 18 m: setback from both lateral limits
    lateral_in_band=LimitRule(False, Setback(ratio=1.0 / 3.0, minimum=4.0, maximum=12.0), "URm1 3.2, L14358-14368"),
    lateral_beyond_band=LimitRule(False, Setback(ratio=0.5, minimum=4.0, maximum=12.0), "URm1 3.2, L14424-14433"),
    rear=LimitRule(False, Setback(ratio=0.5, minimum=4.0, maximum=12.0), "URm1 3.2, L14369-14376"),
    facade_height=None,
    top_floor=TopFloor(
        "attic",
        height=5.0,
        street_setback=2.5,
        max_area_ratio=0.6,
        equipment="inside the attic volume (heat pumps, technical rooms, lift overruns)",
        reference="VETC haut, L14655-14660; attic L3427-3465; equipment L3394-3423",
    ),
    storey_height=2.75,
    ground_floor_height=3.5,
    ground_floor_from_height=16.0,
    open_ground_ratio=0.25,
    parking=ParkingRule(0.6, 0.4, 135.0, none_up_to=3, underground_from_floor_area_ratio=1.5, reference="sector B"),
    bikes=BikeRule(1, 2, 1.5, floor_area_ratio=3.0 / 60.0, reference="L4483-4528"),
    social_housing=((1000.0, 0.30), (2000.0, 0.35), (5000.0, 0.40)),
    large_dwellings=(1000.0, 0.20),
    ramp_flat_length=5.0,
    ramp_max_slope=0.18,
    vehicle_accesses=1,
    notes=(
        "Heights: graphic, 19 m along rue Bonnet, 16 m along rue Marguerite, 13 m beyond 20 m from both streets.",
        "Corner plot: the attic is set back from both street façades (safe reading).",
        "At least 15 % of the street façades left void (césure, créneau, porche): checked on the building.",
        "Reserved location n°17 for the widening of rue Bonnet: no building on it.",
    ),
    references={
        "street setback": "Rl <= 5 m, L14262-14266",
        "band": "BCP 20 m, L14196",
        "height": "graphic, L14605-14612",
        "open ground": "CPT 25 %, L14796",
        "parking": "sector B, L4274-4318; underground L15420-15423",
        "voids": "15 % of the street façades, L15030-15156",
        "large dwellings": "STML 69266_2, 20 % T4+",
    },
)

ZONES = {"U3aE2T3H19A1": U3A_BOURG_LA_REINE, "UCe3a": UCE3A_LYON, "URm1": URM1_VILLEURBANNE}
