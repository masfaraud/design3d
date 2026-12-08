"""
Assemblies of parts placed by solving the joints of their interfaces.

The mates of an assembly are collected, each one checked by :func:`design3d.parts.interfaces.check_compatibility`,
and all of them are solved at once for the placements of the parts, by a least squares on the six degrees of freedom of
each part that is not fixed:

>>> assembly = PartsAssembly()
>>> assembly.fix(plate)
>>> assembly.mate(screw, "shank", plate, "hole")
>>> assembly.mate(screw, "head_bearing", plate, "top")
>>> solution = assembly.solve()
>>> model = VolumeModel([solution.assembly()])

The equations of the joints:

- rigid: the frames coincide;
- planar: the normals are opposite, and the origin of each plane is on the other plane;
- cylindrical: the axes are on the same line, whatever their directions;
- helical: as cylindrical. The coupling of the rotation and the translation by the pitch is not enforced, the phase
  of the threads being unknown.

Prototype shortcuts:

- The degrees of freedom left by the joints, such as the rotation of a nut around its axis, take silently the value
  of the initial guess: the solver keeps the parts as close as it can to it. The initial guess is computed by
  propagating the placements from the fixed parts along the mates, the planar and rigid mates first because they set
  the orientation.
- The tolerances are not taken into account: a shaft is centered in its bore, whatever the clearance.
- After the solution, the threads are checked for their engaged length. The interferences between the solids are not
  checked.
"""

from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation

import design3d
from design3d.core import Assembly
from design3d.parts.base import Part
from design3d.parts.interfaces import (
    Compatibility,
    CylinderInterface,
    Interface,
    JointType,
    Side,
    ThreadInterface,
    check_compatibility,
)

# Maximum residual of a satisfied mate, relative to the size of the assembly
RESIDUAL_TOLERANCE = 1e-7
# Relative tolerance on the singular values of the jacobian, to count the free degrees of freedom
RANK_TOLERANCE = 1e-6
# Priority of the joints for the propagation of the initial guess: those setting the orientation first
_PROPAGATION_PRIORITY = {JointType.RIGID: 0, JointType.PLANAR: 1, JointType.CYLINDRICAL: 2, JointType.HELICAL: 3}


@dataclass
class Mate:
    """
    Mate of two interfaces of two parts of an assembly.

    :param part1: The first part.
    :param interface1: The interface of the first part.
    :param part2: The second part.
    :param interface2: The interface of the second part.
    :param compatibility: The compatibility of the two interfaces, giving the joint they make.
    """

    part1: Part
    interface1: Interface
    part2: Part
    interface2: Interface
    compatibility: Compatibility

    @property
    def joint(self) -> JointType:
        """
        Joint made by the mate.
        """
        return self.compatibility.joint

    def __str__(self):
        return (
            f"{self.joint.name.lower()} mate {self.part1.name} {self.interface1.name!r} / "
            f"{self.part2.name} {self.interface2.name!r}"
        )


@dataclass
class _Pose:
    """Placement of a part as a rotation matrix and a translation, x_global = rotation @ x_local + translation."""

    rotation: np.ndarray
    translation: np.ndarray

    @classmethod
    def from_frame(cls, frame: design3d.Frame3D) -> "_Pose":
        """Pose of a placement frame."""
        rotation = np.array([[*frame.u], [*frame.v], [*frame.w]]).T
        return cls(rotation, np.array([*frame.origin]))

    def to_frame(self) -> design3d.Frame3D:
        """Placement frame of the pose."""
        u, v, w = (design3d.Vector3D(*self.rotation[:, i]) for i in range(3))
        return design3d.Frame3D(design3d.Point3D(*self.translation), u, v, w)

    def perturbed(self, parameters: np.ndarray) -> "_Pose":
        """Pose rotated by a rotation vector and translated by a vector, the six parameters."""
        rotation = Rotation.from_rotvec(parameters[:3]).as_matrix() @ self.rotation
        return _Pose(rotation, self.translation + parameters[3:])

    def interface(self, interface: Interface) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Origin, u axis and w axis of an interface of the part, in the global frame."""
        frame = interface.frame
        origin = self.rotation @ np.array([*frame.origin]) + self.translation
        return origin, self.rotation @ np.array([*frame.u]), self.rotation @ np.array([*frame.w])


def _mate_residuals(mate: Mate, pose1: _Pose, pose2: _Pose, length_scale: float) -> np.ndarray:
    """
    Residuals of the equations of a mate, zero when the mate is satisfied.

    The distances are divided by the size of the assembly, to weigh them as the unit vectors.
    """
    origin1, u1, w1 = pose1.interface(mate.interface1)
    origin2, u2, w2 = pose2.interface(mate.interface2)
    offset = (origin2 - origin1) / length_scale
    if mate.joint == JointType.RIGID:
        return np.concatenate([offset, u2 - u1, w2 - w1])
    if mate.joint == JointType.PLANAR:
        return np.concatenate([w1 + w2, [offset @ w1]])
    # Cylindrical and helical: axes on the same line
    return np.concatenate([np.cross(w1, w2), np.cross(offset, w1)])


def _thread_engagement(mate: Mate, pose1: _Pose, pose2: _Pose) -> tuple[float, float]:
    """
    Engaged length of two threads, overlap of their extents along the axis, and length of the internal thread.
    """
    origin1, _, w1 = pose1.interface(mate.interface1)
    origin2, _, w2 = pose2.interface(mate.interface2)
    extents = []
    for origin, axis, interface in ((origin1, w1, mate.interface1), (origin2, w2, mate.interface2)):
        start = origin @ w1
        end = start + interface.length * (axis @ w1)
        extents.append(sorted((start, end)))
    engaged_length = max(0.0, min(extents[0][1], extents[1][1]) - max(extents[0][0], extents[1][0]))
    internal = mate.interface1 if mate.interface1.side == Side.INTERNAL else mate.interface2
    return engaged_length, internal.length


@dataclass
class AssemblySolution:
    """
    Placements of the parts of an assembly, solution of its mates.

    :param parts: The parts of the assembly.
    :param placements: The placement of each part, in the order of the parts.
    :param converged: Whether all the mates are satisfied.
    :param free_degrees_of_freedom: The number of degrees of freedom left by the mates, that took the value of the
        initial guess, for instance the rotation of a screw around its axis.
    :param issues: The unsatisfied mates and the failed checks, such as a thread not fully engaged.
    """

    parts: list[Part]
    placements: list[design3d.Frame3D]
    converged: bool
    free_degrees_of_freedom: int
    issues: list[str] = field(default_factory=list)

    def placement(self, part: Part) -> design3d.Frame3D:
        """
        Gives the placement of a part of the assembly.

        :param part: The part.
        :return: The frame where the local frame of the part is placed.
        """
        for assembly_part, placement in zip(self.parts, self.placements):
            if assembly_part is part:
                return placement
        raise KeyError(f"{part.name} is not a part of the assembly")

    def interface_frame(self, part: Part, interface_name: str) -> design3d.Frame3D:
        """
        Gives the frame of an interface of a placed part, in the global frame.

        :param part: The part.
        :param interface_name: The name of the interface of the part.
        :return: The frame of the interface in the global frame.
        """
        return part.interface_frame(interface_name, self.placement(part))

    def assembly(self, name: str = "") -> Assembly:
        """
        Gives the placed parts as an assembly, to add to a model or to export.

        :param name: The name of the assembly.
        :return: The assembly of the placed parts, each one being an assembly of its solids.
        """
        components = [part.assembly(placement) for part, placement in zip(self.parts, self.placements)]
        return Assembly(components, [design3d.OXYZ] * len(components), name=name)


class PartsAssembly:
    """
    Assembly of parts, placed by solving the mates of their interfaces.

    :param name: The name of the assembly.
    """

    def __init__(self, name: str = ""):
        self.name = name
        self.parts: list[Part] = []
        self.mates: list[Mate] = []
        self._fixed: dict[int, design3d.Frame3D] = {}

    def _index(self, part: Part) -> int:
        """Index of a part, added to the assembly if it is not yet in it."""
        for index, assembly_part in enumerate(self.parts):
            if assembly_part is part:
                return index
        self.parts.append(part)
        return len(self.parts) - 1

    def add(self, part: Part) -> Part:
        """
        Adds a part to the assembly. The parts of the mates are added by :meth:`mate`.

        :param part: The part.
        :return: The part.
        """
        self._index(part)
        return part

    def fix(self, part: Part, placement: design3d.Frame3D = design3d.OXYZ) -> Part:
        """
        Fixes a part of the assembly at a placement, the other parts being placed from it.

        :param part: The part.
        :param placement: The frame where the local frame of the part is placed.
        :return: The part.
        """
        self._fixed[self._index(part)] = placement
        return part

    def mate(self, part1: Part, interface1: str, part2: Part, interface2: str) -> Mate:
        """
        Mates two interfaces of two parts, the parts being added to the assembly.

        :param part1: The first part.
        :param interface1: The name of the interface of the first part.
        :param part2: The second part.
        :param interface2: The name of the interface of the second part.
        :return: The mate, giving the joint made by the interfaces.
        :raises ValueError: If the two interfaces cannot mate. The message gives the reasons.
        """
        if part1 is part2:
            raise ValueError(f"Cannot mate {part1.name} with itself")
        first, second = part1.interface(interface1), part2.interface(interface2)
        compatibility = check_compatibility(first, second)
        if not compatibility.compatible:
            raise ValueError(
                f"Cannot mate {part1.name} {interface1!r} with {part2.name} {interface2!r}: "
                + "; ".join(compatibility.messages)
            )
        self._index(part1)
        self._index(part2)
        mate = Mate(part1, first, part2, second, compatibility)
        self.mates.append(mate)
        return mate

    def _length_scale(self) -> float:
        """Size of the assembly, from the positions of the interfaces in their parts and the diameters."""
        lengths = [1e-3]
        for part in self.parts:
            for interface in part.interfaces.values():
                lengths.append(interface.frame.origin.norm())
                if isinstance(interface, (CylinderInterface, ThreadInterface)):
                    lengths.append(interface.diameter)
        return max(lengths)

    def _initial_poses(self, issues: list[str]) -> list[_Pose]:
        """
        Computes the initial guess, propagating the placements from the fixed parts along the mates.

        A part is placed from a mate with a placed part by making the frames of the interfaces coincide, the frame of
        a plane being turned over to make the normals opposite.
        """
        fixed = dict(self._fixed) or {0: design3d.OXYZ}
        placements = dict(fixed)
        while True:
            candidates = [mate for mate in self.mates if self._is_propagation_candidate(mate, placements)]
            if not candidates:
                break
            mate = min(candidates, key=lambda candidate: _PROPAGATION_PRIORITY[candidate.joint])
            index1, index2 = self._index(mate.part1), self._index(mate.part2)
            if index1 in placements:
                placed, placed_interface, part, interface = index1, mate.interface1, mate.part2, mate.interface2
            else:
                placed, placed_interface, part, interface = index2, mate.interface2, mate.part1, mate.interface1
            target = placements[placed] + placed_interface.frame
            if mate.joint == JointType.PLANAR:
                # Turned over around its u axis, the frame stays direct
                target = design3d.Frame3D(target.origin, target.u, -target.v, -target.w)
            placements[self._index(part)] = target + (-interface.frame)
        for index, part in enumerate(self.parts):
            if index not in placements:
                issues.append(f"{part.name} is not connected to a fixed part by mates: left at the origin")
                placements[index] = design3d.OXYZ
        return [_Pose.from_frame(placements[index]) for index in range(len(self.parts))]

    def _is_propagation_candidate(self, mate: Mate, placements: dict) -> bool:
        """Whether a mate connects a placed part to a part not yet placed."""
        placed1 = self._index(mate.part1) in placements
        placed2 = self._index(mate.part2) in placements
        return placed1 != placed2

    def solve(self) -> AssemblySolution:
        """
        Solves the mates of the assembly for the placements of its parts.

        If no part is fixed, the first part of the assembly stays at the origin.

        :return: The solution, giving the placements, the free degrees of freedom and the issues.
        """
        issues: list[str] = []
        initial_poses = self._initial_poses(issues)
        fixed = set(self._fixed) or {0}
        free_parts = [index for index in range(len(self.parts)) if index not in fixed]
        parameter_index = {part_index: 6 * i for i, part_index in enumerate(free_parts)}
        length_scale = self._length_scale()

        def poses(parameters: np.ndarray) -> list[_Pose]:
            return [
                pose.perturbed(parameters[parameter_index[index] : parameter_index[index] + 6])
                if index in parameter_index
                else pose
                for index, pose in enumerate(initial_poses)
            ]

        def residuals(parameters: np.ndarray) -> np.ndarray:
            current = poses(parameters)
            values = [
                _mate_residuals(mate, current[self._index(mate.part1)], current[self._index(mate.part2)], length_scale)
                for mate in self.mates
            ]
            return np.concatenate(values) if values else np.zeros(0)

        number_parameters = 6 * len(free_parts)
        parameters = np.zeros(number_parameters)
        free_degrees_of_freedom = number_parameters
        if number_parameters and self.mates:
            # Gauss-Newton steps of minimal norm: the degrees of freedom left by the mates keep their initial values
            result = least_squares(residuals, parameters, method="trf", xtol=1e-15, ftol=1e-15, gtol=1e-15)
            parameters = result.x
            singular_values = np.linalg.svd(result.jac, compute_uv=False)
            rank = int(np.sum(singular_values > RANK_TOLERANCE * max(singular_values.max(initial=0.0), 1.0)))
            free_degrees_of_freedom = number_parameters - rank

        solved_poses = poses(parameters)
        converged = True
        for mate in self.mates:
            pose1, pose2 = solved_poses[self._index(mate.part1)], solved_poses[self._index(mate.part2)]
            residual = float(np.linalg.norm(_mate_residuals(mate, pose1, pose2, length_scale)))
            if residual > RESIDUAL_TOLERANCE:
                converged = False
                issues.append(f"Unsatisfied {mate}: residual {residual:.3g}")
            if mate.joint == JointType.HELICAL:
                engaged_length, internal_length = _thread_engagement(mate, pose1, pose2)
                if engaged_length < internal_length - 1e-9:
                    issues.append(
                        f"Thread not fully engaged in {mate}: {1e3 * engaged_length:.3g} mm engaged out of "
                        f"{1e3 * internal_length:.3g} mm"
                    )
        return AssemblySolution(
            parts=list(self.parts),
            placements=[pose.to_frame() for pose in solved_poses],
            converged=converged,
            free_degrees_of_freedom=free_degrees_of_freedom,
            issues=issues,
        )
