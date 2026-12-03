"""
Electrical model of the parts of the substation, for the checks of the clearances in air.

Each part is reduced to a capsule: a 3D line segment and a radius (a conductor, an insulator cap, a support post...),
at the potential of a phase or of the earth. The distance between two parts is the distance between their segments,
measured by design3d, minus their radii. This model is coarse but robust and fast: the bay has a few hundred parts,
and checking all the pairs takes some tenths of a second, which allows designing the bay by iterations.

The checks are those of IEC 61936-1:

- between live parts of different phases: at least the phase-to-phase clearance,
- between live parts and earthed parts: at least the phase-to-earth clearance N,
- live parts over the ground: at least the height H over the walkways.

The insulators are not modelled: they are designed for an arcing distance between their flanges at least N, the live
part on their top flange and the earthed part under their bottom flange being further apart.
"""

import math
from dataclasses import dataclass

import design3d as d3d
import design3d.edges as d3de
import design3d.primitives3d as p3d

EARTH = "earth"


@dataclass
class Capsule:
    """
    Part of the substation reduced to a segment and a radius.

    :param start: first end of the segment.
    :param end: second end of the segment, distinct from the first one.
    :param radius: radius around the segment.
    :param potential: name of the phase of a live part, or EARTH.
    :param owner: name of the system the part belongs to (equipment, conductor, structure...).
    :param kind: kind of the system, used to resolve the violated clearances.
    """

    start: d3d.Point3D
    end: d3d.Point3D
    radius: float
    potential: str
    owner: str
    kind: str

    def __post_init__(self):
        if self.start.is_close(self.end):
            # A sphere: a short vertical segment keeps the distance computations on segments
            self.end = self.start + d3d.Vector3D(0.0, 0.0, 1e-4)
        self.segment = d3de.LineSegment3D(self.start, self.end)
        self.box = (
            [min(self.start[i], self.end[i]) - self.radius for i in range(3)],
            [max(self.start[i], self.end[i]) + self.radius for i in range(3)],
        )

    @property
    def is_live(self) -> bool:
        return self.potential != EARTH

    @property
    def lowest_point(self) -> float:
        """
        Height of the lowest point of the cylinder of the capsule, with flat ends: the hemispherical ends of the
        capsule would put the caps of the vertical apparatuses a radius lower than they are.
        """
        direction = (self.end - self.start).unit_vector()
        return min(self.start.z, self.end.z) - self.radius * math.sqrt(max(1.0 - direction.z**2, 0.0))

    def box_distance(self, other: "Capsule") -> float:
        """Distance between the bounding boxes, a lower bound of the distance between the capsules."""
        gaps = [max(other.box[0][i] - self.box[1][i], self.box[0][i] - other.box[1][i], 0.0) for i in range(3)]
        return math.sqrt(sum(gap**2 for gap in gaps))

    def distance(self, other: "Capsule") -> float:
        """Clearance between the surfaces of the capsules, negative when they overlap."""
        return self.segment.minimum_distance(other.segment) - self.radius - other.radius


def segment_capsules(points: list[d3d.Point3D], radius: float, potential: str, owner: str, kind: str):
    """Capsules along a polyline."""
    return [Capsule(start, end, radius, potential, owner, kind) for start, end in zip(points[:-1], points[1:])]


@dataclass
class ClearanceViolation:
    """Two parts closer than their clearance, or a live part lower than the height over the walkways."""

    part1: Capsule
    part2: Capsule | None
    distance: float
    required: float

    def __str__(self):
        if self.part2 is None:
            return (
                f"{self.part1.owner} ({self.part1.potential}) at {self.distance * 1e3:.0f} mm over the ground "
                f"< {self.required * 1e3:.0f} mm"
            )
        return (
            f"{self.part1.owner} ({self.part1.potential}) - {self.part2.owner} ({self.part2.potential}): "
            f"{self.distance * 1e3:.0f} mm < {self.required * 1e3:.0f} mm"
        )


def check_clearances(
    parts: list[Capsule], phase_to_phase: float, phase_to_earth: float, walkway_height: float
) -> list[ClearanceViolation]:
    """
    Violated clearances between the parts, each pair of systems being reported once with its smallest distance.

    :param parts: live and earthed parts.
    :param phase_to_phase: minimum clearance between live parts of different phases.
    :param phase_to_earth: minimum clearance between live parts and earthed parts.
    :param walkway_height: minimum height of the live parts over the ground.
    """
    violations = {}
    live_parts = [part for part in parts if part.is_live]
    for part in live_parts:
        if part.lowest_point < walkway_height - 1e-9:
            key = (part.owner, None)
            if key not in violations or part.lowest_point < violations[key].distance:
                violations[key] = ClearanceViolation(part, None, part.lowest_point, walkway_height)
    for index, part1 in enumerate(live_parts):
        for part2 in [*live_parts[index + 1 :], *(part for part in parts if not part.is_live)]:
            if part2.potential == part1.potential:
                continue
            required = phase_to_earth if part2.potential == EARTH else phase_to_phase
            if part1.box_distance(part2) >= required:
                continue
            distance = part1.distance(part2)
            if distance < required - 1e-9:
                key = (part1.owner, part2.owner)
                if key not in violations or distance < violations[key].distance:
                    violations[key] = ClearanceViolation(part1, part2, distance, required)
    return list(violations.values())


def clearance_volumes(parts: list[Capsule], clearance: float, color=(1.0, 0.3, 0.2), alpha=0.15):
    """
    Volumes of the live parts inflated by a clearance, which no earthed part may enter: cylinders around their
    segments (the spherical ends of the capsules are left out of the view).
    """
    volumes = []
    for part in parts:
        if not part.is_live:
            continue
        radius = part.radius + clearance
        if part.segment.length() > 1e-3:
            volumes.append(
                p3d.Cylinder.from_end_points(
                    part.start, part.end, radius, color=color, alpha=alpha, name=f"{part.owner} clearance"
                )
            )
    return volumes
