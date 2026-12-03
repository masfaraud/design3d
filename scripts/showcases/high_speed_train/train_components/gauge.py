"""
Loading gauge and curve negotiation of the carbodies.

On a curve, a carbody is a chord of the track: its middle moves towards the inside of the curve, and its ends beyond
the bogie pivots move towards the outside. The carbody must therefore be narrower than the gauge, all the more as its
pivot distance and its overhangs are long. This is what limits the length of the cars for a given width.

The reductions are simplified from the geometric terms of the UIC 505-1 leaflet: lateral plays and suspension
movements are reduced to a constant, and the gauge outline is a simplified one, not a regulatory profile.
"""

from dataclasses import dataclass, field


@dataclass
class LoadingGauge:
    """
    Simplified loading gauge, symmetric with respect to the track axis.

    :param outline: (half width, height above the rails) points of the outline, from bottom to top.
    :param reference_radius: radius of the reference curve of the reductions.
    :param allowance: overthrow allowed by the gauge without reduction.
    :param lateral_play: constant standing for the lateral plays of the wheelsets and of the suspensions.
    """

    outline: list[tuple[float, float]] = field(
        default_factory=lambda: [
            (1.20, 0.10),
            (1.62, 0.40),
            (1.645, 1.17),
            (1.645, 3.40),
            (1.35, 4.05),
            (1.05, 4.45),
        ]
    )
    reference_radius: float = 250.0
    allowance: float = 0.0375
    lateral_play: float = 0.01

    @property
    def height(self) -> float:
        return self.outline[-1][1]

    def half_width(self, height: float) -> float:
        """Half width of the gauge at a height above the rails (0 out of the outline)."""
        for (width1, height1), (width2, height2) in zip(self.outline, self.outline[1:]):
            if height1 <= height <= height2:
                return width1 + (width2 - width1) * (height - height1) / (height2 - height1)
        return 0.0

    def inner_reduction(self, pivot_distance: float, bogie_wheelbase: float, n: float = None) -> float:
        """
        Reduction of the half width of the carbody between its pivots, at a distance n from the nearest pivot (by
        default at mid distance, where it is maximal).
        """
        if n is None:
            n = 0.5 * pivot_distance
        overthrow = (pivot_distance * n - n**2 + 0.25 * bogie_wheelbase**2) / (2 * self.reference_radius)
        return max(0.0, overthrow - self.allowance) + self.lateral_play

    def outer_reduction(self, pivot_distance: float, bogie_wheelbase: float, overhang: float) -> float:
        """Reduction of the half width of the carbody at its end, at an overhang beyond its pivot."""
        overthrow = (pivot_distance * overhang + overhang**2 - 0.25 * bogie_wheelbase**2) / (2 * self.reference_radius)
        return max(0.0, overthrow - self.allowance) + self.lateral_play

    def reduction(self, pivot_distance: float, bogie_wheelbase: float, overhang: float = 0.0) -> float:
        """Largest reduction along the carbody."""
        return max(
            self.inner_reduction(pivot_distance, bogie_wheelbase),
            self.outer_reduction(pivot_distance, bogie_wheelbase, overhang),
        )

    def margin(self, section: list[tuple[float, float]], reduction: float) -> float:
        """
        Smallest lateral margin between a carbody cross section and the reduced gauge.

        :param section: (half width, height) points of the carbody cross section.
        """
        return min(self.half_width(height) - reduction - half_width for half_width, height in section)

    def max_pivot_distance(
        self, section: list[tuple[float, float]], bogie_wheelbase: float, overhang: float = 0.0, tolerance: float = 0.01
    ) -> float:
        """
        Longest pivot distance (up to 100 m) keeping a carbody cross section inside the reduced gauge, found by
        bisection: the reduction grows with the pivot distance.
        """
        # The margin does not depend on the pivot distance below the allowance: start from the gauge alone
        margin_without_reduction = self.margin(section, 0.0)

        def fits(pivot_distance: float) -> bool:
            reduction = self.reduction(pivot_distance, bogie_wheelbase, overhang)
            return margin_without_reduction - reduction >= 0

        low, high = 0.0, 100.0
        if fits(high):
            return high
        while high - low > tolerance:
            middle = 0.5 * (low + high)
            low, high = (middle, high) if fits(middle) else (low, middle)
        return low
