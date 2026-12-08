"""
Interfaces of the parts: the surfaces where a part mates with another one, and the rules telling which ones can mate.

An interface has a type giving its geometry, and a frame given in the local frame of its part:

- :class:`Interface`: a plain frame. Two of them mate by making their frames coincide, a rigid joint.
- :class:`PlaneInterface`: a plane contact face, the w axis of its frame being the normal pointing out of the material.
  Two of them mate face to face, their normals being opposite: a planar joint.
- :class:`CylinderInterface`: a shaft (external) or a bore (internal), the w axis of its frame being the axis of the
  cylinder, the cylinder going from the origin of the frame along w. An external cylinder mates with an internal one
  of a diameter at least as large, on the same axis: a cylindrical joint.
- :class:`ThreadInterface`: an external or internal thread, along its axis as the cylinders. An external thread mates
  with an internal thread of the same diameter, pitch and hand: a helical joint.

:func:`check_compatibility` tells whether two interfaces can mate, and gives the joint they make. The joints are
solved for the placement of the parts by :class:`design3d.parts.assembly.PartsAssembly`.
"""

from dataclasses import dataclass, field
from enum import Enum

import design3d


class Side(Enum):
    """
    Side of the material of a cylinder or a thread: around it for a bore (internal), inside it for a shaft (external).
    """

    EXTERNAL = "external"
    INTERNAL = "internal"


class JointType(Enum):
    """
    Joint made by two mating interfaces, with the number of degrees of freedom it leaves between the parts.
    """

    RIGID = 0
    # Helical joint: one degree of freedom, the rotation being coupled to the translation by the pitch
    HELICAL = 1
    CYLINDRICAL = 2
    PLANAR = 3

    @property
    def degrees_of_freedom(self) -> int:
        """
        Number of degrees of freedom left between the two parts by the joint.
        """
        return self.value


def axial_frame(z: float, reverse: bool = False) -> design3d.Frame3D:
    """
    Gives a frame on the z axis of a local frame, for the interfaces of the parts of revolution around this axis.

    :param z: The coordinate of the origin of the frame on the z axis, in m.
    :param reverse: If True, the w axis of the frame is -z instead of z, the frame staying direct.
    :return: The frame, of origin (0, 0, z).
    """
    origin = design3d.Point3D(0.0, 0.0, z)
    if reverse:
        return design3d.Frame3D(origin, design3d.X3D, -design3d.Y3D, -design3d.Z3D)
    return design3d.Frame3D(origin, design3d.X3D, design3d.Y3D, design3d.Z3D)


@dataclass(frozen=True)
class Interface:
    """
    Named frame of a part, where another part or a feature mates with it.

    Two frame interfaces mate by making their frames coincide.

    :param name: The name of the interface, unique in its part, for instance "head_bearing".
    :param frame: The frame of the interface, given in the local frame of the part.
    :param description: What the interface is, and the orientation of its frame.
    """

    name: str
    frame: design3d.Frame3D
    description: str = ""


@dataclass(frozen=True, kw_only=True)
class PlaneInterface(Interface):
    """
    Plane contact face of a part, the w axis of its frame being the normal pointing out of the material.
    """


@dataclass(frozen=True, kw_only=True)
class CylinderInterface(Interface):
    """
    Cylindrical face of a part, from the origin of its frame along its w axis.

    :param diameter: The diameter of the cylinder, in m.
    :param length: The length of the cylinder along its axis, in m.
    :param side: EXTERNAL for a shaft, INTERNAL for a bore.
    """

    diameter: float
    length: float
    side: Side


@dataclass(frozen=True, kw_only=True)
class ThreadInterface(Interface):
    """
    Metric thread of a part, from the origin of its frame along its w axis.

    :param size: The size of the thread, for instance "M8".
    :param diameter: The nominal diameter of the thread, in m.
    :param pitch: The pitch of the thread, in m.
    :param length: The length of the thread along its axis, in m.
    :param side: EXTERNAL for a screw, INTERNAL for a nut or a tapped hole.
    :param right_hand: True for a right hand thread, False for a left hand one.
    """

    size: str
    diameter: float
    pitch: float
    length: float
    side: Side
    right_hand: bool = True


@dataclass
class Compatibility:
    """
    Result of the check of two interfaces meant to mate.

    :param joint: The joint made by the two interfaces, None if they cannot mate.
    :param messages: The reasons why they cannot mate, or remarks on the joint, such as the clearance of a shaft in a
        bore.
    """

    joint: JointType | None
    messages: list[str] = field(default_factory=list)

    @property
    def compatible(self) -> bool:
        """
        Whether the two interfaces can mate.
        """
        return self.joint is not None


def _describe(interface: Interface) -> str:
    """Short description of an interface for the messages."""
    return f"{interface.__class__.__name__} {interface.name!r}"


def _check_sides(interface1, interface2, messages: list[str]):
    """Checks that one of two cylinders or threads is external and the other one internal."""
    if interface1.side == interface2.side:
        messages.append(f"{_describe(interface1)} and {_describe(interface2)} are both {interface1.side.value}")


def _ordered_by_side(interface1, interface2):
    """Gives two cylinders or threads, the external one first."""
    if interface1.side == Side.INTERNAL:
        return interface2, interface1
    return interface1, interface2


def _check_cylinders(interface1, interface2) -> Compatibility:
    """Checks a shaft in a bore, a thread being taken as a cylinder of its nominal diameter."""
    messages = []
    _check_sides(interface1, interface2, messages)
    if messages:
        return Compatibility(None, messages)
    external, internal = _ordered_by_side(interface1, interface2)
    clearance = internal.diameter - external.diameter
    if clearance < -1e-9:
        return Compatibility(
            None,
            [
                f"{_describe(external)} of diameter {1e3 * external.diameter:g} mm is larger than "
                f"{_describe(internal)} of diameter {1e3 * internal.diameter:g} mm"
            ],
        )
    return Compatibility(JointType.CYLINDRICAL, [f"Diametral clearance {1e3 * clearance:g} mm"])


def _check_threads(interface1: ThreadInterface, interface2: ThreadInterface) -> Compatibility:
    """Checks an external thread in an internal thread."""
    messages = []
    _check_sides(interface1, interface2, messages)
    if abs(interface1.diameter - interface2.diameter) > 1e-9:
        messages.append(f"Different thread sizes: {interface1.size} and {interface2.size}")
    if abs(interface1.pitch - interface2.pitch) > 1e-9:
        messages.append(f"Different pitches: {1e3 * interface1.pitch:g} mm and {1e3 * interface2.pitch:g} mm")
    if interface1.right_hand != interface2.right_hand:
        messages.append("Different thread hands: one right hand, the other left hand")
    if messages:
        return Compatibility(None, messages)
    return Compatibility(JointType.HELICAL)


def check_compatibility(interface1: Interface, interface2: Interface) -> Compatibility:
    """
    Checks whether two interfaces can mate, and gives the joint they make.

    The rules are:

    - two frames make a rigid joint;
    - two planes make a planar joint;
    - an external cylinder in an internal one of a diameter at least as large makes a cylindrical joint, a thread with
      a cylinder being taken as a cylinder of its nominal diameter, for instance a screw in a clearance hole;
    - an external thread in an internal one of the same diameter, pitch and hand makes a helical joint.

    The tolerances of the diameters are not taken into account yet.

    :param interface1: The first interface.
    :param interface2: The second interface.
    :return: The compatibility, giving the joint, or the reasons why the interfaces cannot mate.
    """
    cylinders = (CylinderInterface, ThreadInterface)
    if isinstance(interface1, ThreadInterface) and isinstance(interface2, ThreadInterface):
        return _check_threads(interface1, interface2)
    if isinstance(interface1, cylinders) and isinstance(interface2, cylinders):
        return _check_cylinders(interface1, interface2)
    if isinstance(interface1, PlaneInterface) and isinstance(interface2, PlaneInterface):
        return Compatibility(JointType.PLANAR)
    if type(interface1) is Interface and type(interface2) is Interface:
        return Compatibility(JointType.RIGID)
    return Compatibility(None, [f"{_describe(interface1)} cannot mate with {_describe(interface2)}"])
