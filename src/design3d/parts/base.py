"""
Contract shared by the parts: designation, detail level, material, interfaces and solids.

A part is built in its own frame, its local frame. Its interfaces, defined in :mod:`design3d.parts.interfaces`, are
the typed surfaces given in this local frame where other parts mate with it: the bearing face under a screw head, the
thread of a nut, the bore of a washer. The parts are placed from their interfaces by solving the joints of an assembly
with :class:`design3d.parts.assembly.PartsAssembly`, or one part at a time with :meth:`Part.placement`.

The standard parts are subclasses of :class:`StandardPart`. The parts designed by the user are :class:`CustomPart`,
built from their solids and their interfaces.
"""

from abc import ABC, abstractmethod
from enum import IntEnum
from functools import cached_property
from typing import ClassVar

import design3d
from design3d.core import Assembly
from design3d.parts.interfaces import Interface
from design3d.parts.materials import Material, get_material
from design3d.shells import ClosedShell3D


class DetailLevel(IntEnum):
    """
    Detail levels of a standard part, each one refining the previous one.

    The level is chosen from the use of the model: a large assembly or a clearance check needs envelopes, a view of a
    machine needs simplified parts, a drawing of the part itself needs the details.
    """

    # Smallest set of simple solids holding the part, with the functional dimensions (diameter, length)
    ENVELOPE = 0
    # Main shape of the part, with its chamfers, enough to recognize it in a view
    SIMPLIFIED = 1
    # Functional features of the part, such as the socket of a screw head. Threads are not modeled
    DETAILED = 2


# Default material of the parts
DEFAULT_MATERIAL = get_material("S235JR")


class Part(ABC):
    """
    Abstract part, with a designation, a detail level, a material, interfaces and solids.

    A subclass gives its designation, its interfaces and its solids at each detail level. The solids are computed
    once, on first use: the parameters of a part must not be changed after its creation, a new part is created
    instead.

    :param detail_level: The detail level of the solids of the part.
    :param material: The material of the part, giving its mass and its color, from
        :mod:`design3d.parts.materials`. Defaults to S235JR.
    :param name: The name of the part in the models. Defaults to the designation of the part.
    """

    def __init__(
        self,
        detail_level: DetailLevel = DetailLevel.SIMPLIFIED,
        material: Material = DEFAULT_MATERIAL,
        name: str = "",
    ):
        self.detail_level = DetailLevel(detail_level)
        self.material = material
        self._name = name

    def __repr__(self):
        return f"{self.__class__.__name__}({self.designation!r}, detail_level={self.detail_level.name})"

    @property
    @abstractmethod
    def designation(self) -> str:
        """
        Designation of the part, as written on a bill of materials, for instance "ISO 4762 - M8 x 30 - 12.9".
        """

    @property
    def name(self) -> str:
        """
        Name of the part in the models: the name given at creation, or else the designation.
        """
        return self._name or self.designation

    @abstractmethod
    def _interfaces(self) -> list[Interface]:
        """
        Computes the interfaces of the part, in its local frame.
        """

    @abstractmethod
    def _solids(self) -> list[ClosedShell3D]:
        """
        Computes the solids of the part at its detail level, in its local frame.
        """

    @cached_property
    def interfaces(self) -> dict[str, Interface]:
        """
        Interfaces of the part by name, their frames being given in the local frame of the part.
        """
        return {interface.name: interface for interface in self._interfaces()}

    def interface(self, name: str) -> Interface:
        """
        Gets an interface of the part by its name.

        :param name: The name of the interface.
        :return: The interface, its frame being given in the local frame of the part.
        :raises KeyError: If the part has no interface of this name. The message lists the available names.
        """
        try:
            return self.interfaces[name]
        except KeyError:
            raise KeyError(
                f"{self.__class__.__name__} has no interface {name!r}, available: {', '.join(self.interfaces)}"
            ) from None

    def interface_frame(self, name: str, placement: design3d.Frame3D = design3d.OXYZ) -> design3d.Frame3D:
        """
        Gives the frame of an interface in the global frame, the part being placed at a given frame.

        :param name: The name of the interface.
        :param placement: The frame where the local frame of the part is placed.
        :return: The frame of the interface in the global frame.
        """
        return placement + self.interface(name).frame

    def placement(self, interface_name: str, target_frame: design3d.Frame3D) -> design3d.Frame3D:
        """
        Gives the placement of the part that makes one of its interfaces coincide with a target frame.

        The frames are made to coincide whatever the types of the interfaces: this places a part on a known frame,
        for instance a screw on the frame at the entry of a hole. To place parts from the joints of their
        interfaces, use :class:`design3d.parts.assembly.PartsAssembly`.

        :param interface_name: The name of the interface of the part to place on the target frame.
        :param target_frame: The frame, in the global frame, on which the interface is placed.
        :return: The frame where the local frame of the part is placed, to pass to :meth:`assembly`.
        """
        return target_frame + (-self.interface(interface_name).frame)

    @cached_property
    def solids(self) -> list[ClosedShell3D]:
        """
        Solids of the part at its detail level, in its local frame, colored by its material.
        """
        solids = self._solids()
        for solid in solids:
            solid.color = self.material.color
            for face in solid.faces:
                face.color = self.material.color
            solid.name = self.name
        return solids

    def volume(self) -> float:
        """
        Volume of the solids of the part at its detail level, in m³.
        """
        return sum(solid.volume() for solid in self.solids)

    def mass(self) -> float:
        """
        Mass of the part at its detail level, in kg, from the volume of its solids and the density of its material.
        """
        return self.volume() * self.material.density

    def assembly(self, placement: design3d.Frame3D = design3d.OXYZ) -> Assembly:
        """
        Gives the part as an assembly of its solids, placed at a given frame, to add to a model or to export.

        :param placement: The frame where the local frame of the part is placed, for instance given by
            :meth:`placement`.
        :return: The assembly of the solids of the part, named after the part.
        """
        return Assembly(self.solids, [placement] * len(self.solids), name=self.name)


class StandardPart(Part):
    """
    Abstract standard part, built from the dimension tables of its standard.
    """

    #: Reference of the standard defining the part, for instance "ISO 4762"
    standard: ClassVar[str] = ""


class CustomPart(Part):
    """
    Part designed by the user, given by its solids and its interfaces, to be assembled with the standard parts.

    For instance, a plate with a clearance hole gives its faces as :class:`design3d.parts.interfaces.PlaneInterface`
    and its hole as an internal :class:`design3d.parts.interfaces.CylinderInterface`, to mate with a screw, washers
    and a nut.

    :param name: The name of the part, also its designation.
    :param solids: The solids of the part, in its local frame. They get the color of the material.
    :param interfaces: The interfaces of the part, in its local frame.
    :param material: The material of the part, giving its mass and its color.
    """

    def __init__(
        self,
        name: str,
        solids: list[ClosedShell3D],
        interfaces: list[Interface],
        material: Material = DEFAULT_MATERIAL,
    ):
        Part.__init__(self, material=material, name=name)
        self._custom_solids = list(solids)
        self._custom_interfaces = list(interfaces)

    @property
    def designation(self) -> str:
        """
        Designation of the part: its name.
        """
        return self._name

    def _interfaces(self) -> list[Interface]:
        """
        Gives the interfaces of the part.
        """
        return self._custom_interfaces

    def _solids(self) -> list[ClosedShell3D]:
        """
        Gives the solids of the part.
        """
        return self._custom_solids
