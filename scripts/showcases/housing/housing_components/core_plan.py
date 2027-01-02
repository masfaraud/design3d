"""
Plan of a core: its stair, its lift, its lobby and its ducts, drawn to their sizes.

The block of 5.00 m x 5.00 m over two slots of the car park holds, from one side to the other: the stair, two flights of
1.20 m in its own walls, which the fire safety wants closed from the lift; then the lift, its cabin for a wheelchair at
the back, opening on a lobby; and the ducts of the landing along the lobby (electricity and telecoms, water, and the
smoke control of the 3rd family B). The lobby opens at one end of the block only, the mouth of the core:

- a core at an end (en bout) has its corridor or its dwelling at its mouth: the smallest, but it serves one direction;
- a core through (traversant) has a landing of 1.40 m before its mouth, across the floor, on which both the stair and
  the lobby open: it serves the corridors and the dwellings on both sides, and the dwellings in front of it.

The mouth faces one of the four directions, the stair on its left or on its right: the layouts of the dwellings choose
(see housing_components/dwellings.py), from the floor area that each one leaves to sell.

In the car park the stair opens on the lobby too, which a door at the mouth closes: it is the airlock, on the aisle.
The stair of the car park and that of the floors are drawn one over the other; the fire safety may ask for their
separation at the ground floor, which is not designed.

Sizes: the stair of the common parts is 1.20 m wide between walls (1.00 m between handrails), with risers of 17 cm at
most and treads of 28 cm at least, and the corridors are 1.20 m wide at least (arrêté du 24 décembre 2015, as
transcribed in the accessibility note of a permit). The shaft of a lift of 630 kg, with a cabin of 1.10 m x 1.40 m and a
door of 0.90 m, is 1.60 m x 1.75 m (data sheets of manufacturers, without machine room). The sizes of the ducts are the
usual ones, not those of their networks, which have no design system yet.
"""

import math
from dataclasses import dataclass
from typing import NamedTuple

import numpy as np

import design3d
import design3d.primitives3d as p3d
import design3d.wires as d3dw
from housing_components import costs
from housing_components.shapes import Rectangle, StreetFrame

WALL = 0.18
# Stair: width of a flight, gap between the two flights, landings, highest riser and least tread
FLIGHT_WIDTH = 1.20
FLIGHT_GAP = 0.10
STAIR_LANDING = 1.20
MAX_RISER = 0.17
TREAD = 0.28
STAIR_SLAB = 0.18
# Shaft of the lift (width along its door, depth), cabin, and door
LIFT_SHAFT = (1.60, 1.75)
LIFT_CABIN = (1.10, 1.40, 2.20)
LIFT_DOOR = (0.90, 2.00)
# Pit under the lowest level, and height of the shaft over the highest floor
LIFT_PIT = 1.00
LIFT_HEADROOM = 3.40
# Landing of a core through, as wide as the corridors
LANDING_WIDTH = 1.40
# Ducts along the lobby: depth, and lengths
DUCT_DEPTH = 0.36
DUCTS = {"electricity": 0.80, "water": 0.50}
SMOKE_DUCTS = {"smoke inlet": 0.65, "smoke outlet": 0.65}
STAIR_DOOR = 0.93
DOOR_HEIGHT = 2.04
SMOKE_VENT = 1.0

WALL_COLOR = (0.75, 0.30, 0.25)
STAIR_COLOR = (0.80, 0.80, 0.78)
LIFT_COLOR = (0.35, 0.45, 0.60)
DUCT_COLORS = {
    "electricity": (0.95, 0.75, 0.15),
    "water": (0.15, 0.50, 0.85),
    "smoke inlet": (0.60, 0.60, 0.60),
    "smoke outlet": (0.35, 0.35, 0.35),
}
WALL_OPACITY = 0.35


class Access(NamedTuple):
    """
    Access to a core from the floors, in the frame (x, y) of a part of a floor, x along its corridors.

    :param low: lowest ordinate of the corridor at the core.
    :param high: highest one.
    :param stair: abscissa of the door of the stair.
    :param lateral: distance from the middle of the corridor to this door.
    :param direction: direction that the core serves (-1 or 1), 0 for both.
    :param outer: side of the landing away from the core (-1 or 1), where dwellings open on it, 0 without landing.
    """

    low: float
    high: float
    stair: float
    lateral: float
    direction: int
    outer: int


def flights(height: float) -> tuple[int, int, float]:
    """Risers of the two flights of a level, and height of a riser."""
    risers = math.ceil(height / MAX_RISER - 1e-6)
    return math.ceil(risers / 2), risers // 2, height / risers


@dataclass(frozen=True)
class CorePlan:
    """
    Arrangement of a core in its rectangle.

    :param axis: axis that its mouth faces, 0 for u and 1 for v.
    :param sign: direction of the mouth along this axis, -1 or 1.
    :param mirrored: whether the stair is towards the high end of the other axis.
    :param through: whether a landing before the mouth serves both directions.
    """

    axis: int
    sign: int
    mirrored: bool
    through: bool

    @property
    def corridor_axis(self) -> int:
        """Axis of the corridors that the core serves."""
        return 1 - self.axis if self.through else self.axis

    @property
    def name(self) -> str:
        """Name of the arrangement."""
        return "through, with its landing" if self.through else "at an end, without landing"

    def sizes(self, rectangle: Rectangle) -> tuple[float, float]:
        """Width of the block along its mouth, and its depth from the mouth to the back."""
        u, v = rectangle.u_max - rectangle.u_min, rectangle.v_max - rectangle.v_min
        return (v, u) if self.axis == 0 else (u, v)

    def place(self, rectangle: Rectangle, s: float, t: float) -> tuple[float, float]:
        """Point (u, v) from a point of the plan, s from the stair to the ducts, t from the back to the mouth."""
        low = (rectangle.u_min, rectangle.v_min)
        high = (rectangle.u_max, rectangle.v_max)
        along = low[self.axis] + t if self.sign > 0 else high[self.axis] - t
        across = high[1 - self.axis] - s if self.mirrored else low[1 - self.axis] + s
        return (along, across) if self.axis == 0 else (across, along)

    def box(self, rectangle: Rectangle, s0: float, s1: float, t0: float, t1: float) -> Rectangle:
        """Rectangle (u, v) of a box of the plan."""
        (ua, va), (ub, vb) = self.place(rectangle, s0, t0), self.place(rectangle, s1, t1)
        return Rectangle(min(ua, ub), max(ua, ub), min(va, vb), max(va, vb))

    def landing(self, rectangle: Rectangle) -> Rectangle | None:
        """Landing before the mouth of a core through."""
        if not self.through:
            return None
        width, depth = self.sizes(rectangle)
        return self.box(rectangle, 0.0, width, depth, depth + LANDING_WIDTH)

    def footprint(self, rectangle: Rectangle) -> Rectangle:
        """Floor taken by the core with its landing."""
        width, depth = self.sizes(rectangle)
        return self.box(rectangle, 0.0, width, 0.0, depth + (LANDING_WIDTH if self.through else 0.0))

    def approach(self, rectangle: Rectangle) -> Rectangle:
        """Floor before the mouth, which leads to the lobby."""
        depth = self.sizes(rectangle)[1]
        low, high = self.parts(rectangle)["lobby"][:2]
        return self.box(rectangle, low, high, depth, depth + LANDING_WIDTH)

    def parts(self, rectangle: Rectangle, smoke_control: bool = False) -> dict[str, tuple]:
        """Parts of the plan, name -> box (s0, s1, t0, t1)."""
        width, depth = self.sizes(rectangle)
        stair = WALL + 2.0 * FLIGHT_WIDTH + FLIGHT_GAP
        inner = stair + WALL
        duct = width - WALL - DUCT_DEPTH
        shaft = WALL + LIFT_SHAFT[1]
        result = {
            "stair": (WALL, stair, WALL, depth - WALL),
            "lift": (inner, inner + LIFT_SHAFT[0], WALL, shaft),
            "lobby": (inner, duct, shaft + WALL, depth),
        }
        t = shaft + WALL
        for name, length in {**DUCTS, **(SMOKE_DUCTS if smoke_control else {})}.items():
            result[name] = (duct, width - WALL, t, t + length)
            t += length
        return result

    def doors(self, rectangle: Rectangle, basement: bool = False) -> dict[str, tuple]:
        """
        Doors of the plan, name -> segment ((s, t), (s, t)): the stair opens on the landing, else on the lobby. In the
        car park it always opens on the lobby, closed by a door at the mouth: the airlock.
        """
        depth = self.sizes(rectangle)[1]
        stair = WALL + 2.0 * FLIGHT_WIDTH + FLIGHT_GAP
        middle = stair + WALL + 0.5 * LIFT_SHAFT[0]
        lift = WALL + LIFT_SHAFT[1] + WALL
        if self.through and not basement:
            door = ((stair - 0.1 - STAIR_DOOR, depth), (stair - 0.1, depth))
        else:
            door = ((stair + WALL, depth - WALL - 0.1 - STAIR_DOOR), (stair + WALL, depth - WALL - 0.1))
        result = {
            "stair": door,
            "lift": ((middle - 0.5 * LIFT_DOOR[0], lift), (middle + 0.5 * LIFT_DOOR[0], lift)),
        }
        if basement:
            result["airlock"] = ((middle - 0.5 * STAIR_DOOR, depth), (middle + 0.5 * STAIR_DOOR, depth))
        return result

    def access(self, rectangle: Rectangle) -> Access:
        """Access from the floors, in their frame (x, y) along the corridors."""
        depth = self.sizes(rectangle)[1]
        (s0, t0), (s1, t1) = self.doors(rectangle)["stair"]
        point = self.place(rectangle, 0.5 * (s0 + s1), 0.5 * (t0 + t1))
        x = self.corridor_axis
        if self.through:
            landing = self.landing(rectangle)
            low, high = (landing.v_min, landing.v_max) if x == 0 else (landing.u_min, landing.u_max)
            return Access(low, high, point[x], 0.5 * LANDING_WIDTH, 0, self.sign)
        _, s_duct, _, _ = self.parts(rectangle)["lobby"]
        s_low = s0
        ends = sorted((self.place(rectangle, s_low, depth)[1 - x], self.place(rectangle, s_duct, depth)[1 - x]))
        return Access(ends[0], ends[1], point[x], 0.5 * (s_duct - s_low), self.sign, 0)

    def walls(self, rectangle: Rectangle, basement: bool = False) -> list[tuple]:
        """Walls of the block, boxes (s0, s1, t0, t1) between their doors."""
        width, depth = self.sizes(rectangle)
        parts, doors = self.parts(rectangle), self.doors(rectangle, basement)
        stair, lift = parts["stair"], parts["lift"]
        (da, ta), (db, tb) = doors["stair"]
        (la, _), (lb, _) = doors["lift"]
        boxes = [
            (0.0, width, 0.0, WALL),
            (0.0, WALL, WALL, depth),
            (width - WALL, width, WALL, depth),
            (lift[0], la, lift[3], lift[3] + WALL),
            (lb, width - WALL, lift[3], lift[3] + WALL),
        ]
        if basement:
            (ma, _), (mb, _) = doors["airlock"]
            boxes += [(lift[0], ma, depth - WALL, depth), (mb, width - WALL, depth - WALL, depth)]
        if self.through and not basement:
            boxes += [(stair[1], stair[1] + WALL, WALL, depth)]
            boxes += [(WALL, da, depth - WALL, depth), (db, stair[1], depth - WALL, depth)]
        else:
            boxes += [(stair[1], stair[1] + WALL, WALL, ta), (stair[1], stair[1] + WALL, tb, depth)]
            boxes += [(WALL, stair[1], depth - WALL, depth)]
        return [box for box in boxes if box[1] - box[0] > 1e-6 and box[3] - box[2] > 1e-6]

    def wall_length(self, rectangle: Rectangle) -> float:
        """Length of the walls of the block, its inner walls counted."""
        width, depth = self.sizes(rectangle)
        return 2.0 * (width + depth) + (depth - 2.0 * WALL) + (width - self.parts(rectangle)["lift"][0] - WALL)

    def level_cost(self, rectangle: Rectangle, basement: bool) -> float:
        """Cost of construction of a level of the core, its walls and its lift left out."""
        s0, s1, t0, t1 = self.parts(rectangle)["lobby"]
        finished = (s1 - s0) * (t1 - t0)
        if self.through and not basement:
            finished += self.landing(rectangle).area
        return (
            costs.STAIR_LEVEL_COST
            + costs.CORE_LIGHTING_LEVEL_COST
            + costs.LANDING_DUCT_LEVEL_COST * len(DUCTS)
            + costs.FIRE_DOOR_COST * (2 if basement else 1)
            + costs.LOBBY_COST * finished
        )

    def issues(self, rectangle: Rectangle, height: float) -> list[str]:
        """What does not fit in the block."""
        width, depth = self.sizes(rectangle)
        parts = self.parts(rectangle, True)
        lobby = parts["lobby"]
        result = []
        if parts["lift"][1] > width - WALL + 1e-6 or lobby[1] - lobby[0] < 1.5 - 1e-6:
            result.append(f"{width:.2f} m too narrow for the stair, the lift and the lobby")
        if parts["smoke outlet"][3] > depth + 1e-6:
            result.append(f"{depth:.2f} m too short for the lift and the ducts")
        if TREAD * (flights(height)[0] - 1) + 2.0 * (STAIR_LANDING + WALL) > depth + 1e-6:
            result.append(f"{depth:.2f} m too short for the flights of a level of {height:.2f} m")
        return result

    def steps(self, rectangle: Rectangle, height: float) -> list[tuple[tuple, tuple]]:
        """Edges of the steps of a level, segments ((s, t), (s, t)), for the plans."""
        depth = self.sizes(rectangle)[1]
        start = depth - WALL - STAIR_LANDING
        lines = []
        for index, risers in enumerate(flights(height)[:2]):
            s0 = WALL + index * (FLIGHT_WIDTH + FLIGHT_GAP)
            lines += [((s0, start - k * TREAD), (s0 + FLIGHT_WIDTH, start - k * TREAD)) for k in range(risers)]
        return lines

    # Solids

    def _solid(self, frame: StreetFrame, rectangle: Rectangle, box: tuple, bottom: float, height: float, **style):
        """Box of the plan from an altitude."""
        return p3d.ExtrudedProfile(frame.frame3d(bottom), self.box(rectangle, *box).polygon(), [], height, **style)

    def _flight(self, frame: StreetFrame, rectangle: Rectangle, s0: float, start: float, back: bool, *rise):
        """
        Flight of steps from a place t, towards the back of the block or towards its mouth, its risers and their
        height, and the altitude of its foot.
        """
        risers, riser, altitude = rise
        direction = -1.0 if back else 1.0
        profile = [(0.0, 0.0)]
        for k in range(risers):
            profile += [(k * TREAD, (k + 1) * riser), ((k + 1) * TREAD, (k + 1) * riser)]
        # The last riser reaches the landing
        profile = profile[:-1]
        run = (risers - 1) * TREAD
        slope = riser / TREAD
        under = STAIR_SLAB * math.hypot(1.0, slope)
        profile += [(run, risers * riser - under - riser), (under / slope, 0.0)]
        origin = frame.to_site(design3d.Point2D(*self.place(rectangle, s0, start)))
        other = self.place(rectangle, s0, start + direction)
        first = self.place(rectangle, s0, start)
        along = frame.vector3d(other[0] - first[0], other[1] - first[1])
        across = along.cross(design3d.Z3D)
        side = self.place(rectangle, s0 + 1.0, start)
        towards = frame.vector3d(side[0] - first[0], side[1] - first[1])
        if across.dot(towards) < 0.0:
            origin = frame.to_site(design3d.Point2D(*self.place(rectangle, s0 + FLIGHT_WIDTH, start)))
        return p3d.ExtrudedProfile(
            design3d.Frame3D(design3d.Point3D(origin.x, origin.y, altitude), along, design3d.Z3D, across),
            d3dw.ClosedPolygon2D([design3d.Point2D(x, z) for x, z in profile]),
            [],
            FLIGHT_WIDTH,
            color=STAIR_COLOR,
            name="Flight",
        )

    def level_solids(
        self, frame: StreetFrame, rectangle: Rectangle, altitude: float, height: float, last: bool, smoke_control: bool
    ) -> list:
        """Solids of a level, in the car park under the ground: walls, flights to the next level, lift door, ducts."""
        depth = self.sizes(rectangle)[1]
        parts = self.parts(rectangle, smoke_control)
        style = {"color": WALL_COLOR, "alpha": WALL_OPACITY}
        solids = [
            self._solid(frame, rectangle, box, altitude, height, name="Core wall", **style)
            for box in self.walls(rectangle, altitude < -1e-6)
        ]
        stair = parts["stair"]
        landings = [(stair[0], stair[1], depth - WALL - STAIR_LANDING, depth - WALL, altitude)]
        if not last:
            up, down, riser = flights(height)
            start = depth - WALL - STAIR_LANDING
            turn = start - (up - 1) * TREAD
            second = WALL + FLIGHT_WIDTH + FLIGHT_GAP
            middle = altitude + up * riser
            landings.append((stair[0], stair[1], turn - STAIR_LANDING, turn, middle))
            solids.append(self._flight(frame, rectangle, WALL, start, True, up, riser, altitude))
            # The second flight ends at the landing of the next level
            solids.append(
                self._flight(frame, rectangle, second, start - (down - 1) * TREAD, False, down, riser, middle)
            )
            if up - 1 > down - 1:
                # The middle landing is longer under the shorter flight
                landings.append((second, stair[1], turn, turn + (up - down) * TREAD, middle))
        for s0, s1, t0, t1, level in landings:
            solids.append(
                self._solid(
                    frame,
                    rectangle,
                    (s0, s1, t0, t1),
                    level - STAIR_SLAB,
                    STAIR_SLAB,
                    color=STAIR_COLOR,
                    name="Landing",
                )
            )
        (la, t_lift), (lb, _) = self.doors(rectangle)["lift"]
        solids.append(
            self._solid(
                frame,
                rectangle,
                (la, lb, t_lift - 0.06, t_lift),
                altitude,
                LIFT_DOOR[1],
                color=LIFT_COLOR,
                name="Lift door",
            )
        )
        for name in (*DUCTS, *(SMOKE_DUCTS if smoke_control else ())):
            solids.append(
                self._solid(
                    frame,
                    rectangle,
                    parts[name],
                    altitude,
                    height,
                    color=DUCT_COLORS[name],
                    alpha=0.8,
                    name=f"Duct, {name}",
                )
            )
        return solids

    def end_solids(self, frame: StreetFrame, rectangle: Rectangle, lowest: float, ground: float, top: tuple) -> list:
        """Cabin at the ground floor, pit of the lift, its shaft over the roof and the smoke vent of the stair."""
        parts = self.parts(rectangle)
        lift, stair = parts["lift"], parts["stair"]
        floor, roof = top
        s, t = 0.5 * (lift[0] + lift[1]), lift[3] - 0.5 * LIFT_CABIN[1] - 0.12
        shaft = (lift[0] - WALL, lift[1] + WALL, lift[2] - WALL, lift[3] + WALL)
        middle = 0.5 * (stair[0] + stair[1])
        cabin = (
            s - 0.5 * LIFT_CABIN[0],
            s + 0.5 * LIFT_CABIN[0],
            t - 0.5 * LIFT_CABIN[1],
            t + 0.5 * LIFT_CABIN[1],
        )
        vent = (middle - 0.5 * SMOKE_VENT, middle + 0.5 * SMOKE_VENT, stair[3] - SMOKE_VENT, stair[3])
        solids = [
            self._solid(frame, rectangle, cabin, ground, LIFT_CABIN[2], color=LIFT_COLOR, name="Cabin of the lift"),
            self._solid(
                frame, rectangle, shaft, lowest - LIFT_PIT, LIFT_PIT, color=WALL_COLOR, alpha=0.6, name="Lift pit"
            ),
            self._solid(frame, rectangle, vent, roof, 0.3, color=LIFT_COLOR, name="Smoke vent of the stair"),
        ]
        over = floor + LIFT_HEADROOM + WALL - roof
        if over > 0.05:
            solids.append(
                self._solid(frame, rectangle, shaft, roof, over, color=WALL_COLOR, alpha=0.6, name="Lift overrun")
            )
        return solids

    def plot(self, rectangle: Rectangle, height: float, smoke_control: bool, draw, line, basement: bool = False):
        """
        Plan of the core: its walls, its steps, its lift crossed, its ducts.

        :param draw: function drawing a polygon (u, v), with its style.
        :param line: function drawing a segment (u, v), with its style.
        :param basement: whether the level is in the car park, the lobby closed as an airlock.
        """

        def outline(box: tuple) -> np.ndarray:
            return np.array([(p.x, p.y) for p in self.box(rectangle, *box).outline()])

        width, depth = self.sizes(rectangle)
        draw(outline((0.0, width, 0.0, depth)), facecolor="white", edgecolor="none", zorder=6)
        for box in self.walls(rectangle, basement):
            draw(outline(box), facecolor="tab:red", edgecolor="none", zorder=6.2)
        for start, end in self.steps(rectangle, height):
            line(self.place(rectangle, *start), self.place(rectangle, *end), color="0.4", lw=0.4, zorder=6.3)
        parts = self.parts(rectangle, smoke_control)
        s0, s1, t0, t1 = parts["lift"]
        draw(outline(parts["lift"]), facecolor=(0.85, 0.89, 0.95), edgecolor="0.3", lw=0.5, zorder=6.3)
        for start, end in (((s0, t0), (s1, t1)), ((s0, t1), (s1, t0))):
            line(self.place(rectangle, *start), self.place(rectangle, *end), color="0.3", lw=0.5, zorder=6.4)
        for name in (*DUCTS, *(SMOKE_DUCTS if smoke_control else ())):
            draw(outline(parts[name]), facecolor=DUCT_COLORS[name], edgecolor="0.3", lw=0.3, zorder=6.3)


def core_plans(corridor_axis: int) -> list[CorePlan]:
    """Arrangements of a core serving corridors along an axis."""
    plans = [CorePlan(1 - corridor_axis, sign, mirrored, True) for sign in (1, -1) for mirrored in (False, True)]
    return plans + [CorePlan(corridor_axis, sign, mirrored, False) for sign in (1, -1) for mirrored in (False, True)]
