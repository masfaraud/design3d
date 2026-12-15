"""
Contract shared by the parts: designation, detail level, material, interfaces and solid.

A part is one physical body: one solid, in one material. A product made of several bodies, such as a bearing, is an
assembly of parts. The parts are components of :class:`design3d.core.Assembly`, as the shells are.

A part is built in its own frame, its local frame. Its interfaces, defined in :mod:`design3d.parts.interfaces`, are
the typed surfaces given in this local frame where other parts mate with it: the bearing face under a screw head, the
thread of a nut, the bore of a washer. The parts are placed from their interfaces by solving their mates
with :class:`design3d.parts.mating.MateSolver`, or one part at a time with :meth:`Part.placement`.

The parts designed by the user are subclasses of :class:`Part`, that compute their solid and their interfaces from
their parameters and give them to its constructor. A solid that exists already, read from a STEP file for instance, is
given to :class:`Part` itself. The standard parts are subclasses of :class:`StandardPart`.
"""

from abc import ABC, abstractmethod
from collections.abc import Iterable
from copy import copy
from dataclasses import replace
from enum import IntEnum
from typing import ClassVar

import design3d
from design3d.core import BoundingBox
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


class Part:
    """
    Part: one physical body, with a designation, a material, interfaces and a solid.

    It is used as is for a solid that exists already, or subclassed for a parametric part. The subclass sets its
    parameters, computes its solid and its interfaces from them, and calls the constructor of `Part` last::

        class Spacer(Part):
            def __init__(self, diameter, length, name=""):
                self.diameter = diameter
                self.length = length
                solid = Cylinder(axial_frame(0.5 * length), 0.5 * diameter, length)
                interfaces = [PlaneInterface("top", axial_frame(length))]
                super().__init__(solid, interfaces, name=name)

            @property
            def designation(self):
                return f"Spacer {1e3 * self.diameter:g} x {1e3 * self.length:g}"

    The parameters of a part must not be changed after its creation, as its solid would not follow: a new part is
    created instead.

    :param solid: The solid of the part, in its local frame. It gets the color of the material and the name of the
        part.
    :param interfaces: The interfaces of the part, in its local frame. Defaults to none.
    :param material: The material of the part, giving its mass and its color, from
        :mod:`design3d.parts.materials`. Defaults to S235JR.
    :param name: The name of the part in the models. Defaults to the designation of the part.
    """

    def __init__(
        self,
        solid: ClosedShell3D,
        interfaces: Iterable[Interface] = (),
        material: Material = DEFAULT_MATERIAL,
        name: str = "",
    ):
        self.material = material
        self._name = name
        self.solid = self._dressed(solid)
        self.interfaces = {interface.name: interface for interface in interfaces}

    def __repr__(self):
        return f"{self.__class__.__name__}({self.designation!r})"

    @property
    def designation(self) -> str:
        """
        Designation of the part, as written on a bill of materials: its name, or else the name of its class.

        A parametric part should override it with its dimensions: a bill of materials counts together the parts of
        same designation, material and mass.
        """
        return self._name or self.__class__.__name__

    @property
    def name(self) -> str:
        """
        Name of the part in the models: the name given at creation, or else the designation.
        """
        return self._name or self.designation

    @name.setter
    def name(self, name: str):
        self._name = name
        self.solid.name = self.name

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
        interfaces, use :class:`design3d.parts.mating.MateSolver`.

        :param interface_name: The name of the interface of the part to place on the target frame.
        :param target_frame: The frame, in the global frame, on which the interface is placed.
        :return: The frame where the local frame of the part is placed, to pass to :meth:`placed` or to an
            assembly.
        """
        return target_frame + (-self.interface(interface_name).frame)

    def _dressed(self, solid: ClosedShell3D) -> ClosedShell3D:
        """
        Gives a solid the color of the material and the name of the part.
        """
        solid.color = self.material.color
        for face in solid.faces:
            face.color = self.material.color
        solid.name = self.name
        return solid

    def volume(self) -> float:
        """
        Volume of the solid of the part, in m³.
        """
        return self.solid.volume()

    def mass(self) -> float:
        """
        Mass of the part, in kg, from the volume of its solid and the density of its material.
        """
        return self.volume() * self.material.density

    def frame_mapping(self, frame: design3d.Frame3D, side: str) -> "Part":
        """
        Gives the part moved by a frame mapping, its solid and its interfaces being moved together.

        :param frame: The frame of the mapping.
        :param side: "old" to place in the global frame the part given in the frame, "new" for the inverse.
        :return: A new part, with the same designation, material and dimensions.
        """
        part = copy(self)
        part.solid = self._dressed(self.solid.frame_mapping(frame, side))
        part.interfaces = {
            name: replace(interface, frame=interface.frame.frame_mapping(frame, side))
            for name, interface in self.interfaces.items()
        }
        return part

    def placed(self, placement: design3d.Frame3D) -> "Part":
        """
        Gives the part placed at a given frame, to add to a model. In an assembly, the part itself is given with its
        position: `Assembly([part], [placement])`.

        :param placement: The frame where the local frame of the part is placed, for instance given by
            :meth:`placement`.
        :return: A new part, its solid and its interfaces being given in the global frame.
        """
        return self.frame_mapping(placement, "old")

    @property
    def bounding_box(self) -> BoundingBox:
        """
        Bounding box of the solid of the part.
        """
        return self.solid.bounding_box

    def babylon_meshes(self, merge_meshes: bool = True) -> list[dict]:
        """
        Gives the babylonjs meshes of the solid of the part.
        """
        return self.solid.babylon_meshes(merge_meshes=merge_meshes)

    def to_step_product(self, current_id: int):
        """
        Writes the part as a STEP product, named after the part.
        """
        return self.solid.to_step_product(current_id)

    def plot(self, ax=None, **kwargs):
        """
        Plots the solid of the part with matplotlib.
        """
        return self.solid.plot(ax, **kwargs)


class StandardPart(Part, ABC):
    """
    Abstract standard part, built from the dimension tables of its standard at a detail level.

    :param solid: The solid of the part at its detail level, in its local frame.
    :param interfaces: The interfaces of the part, in its local frame.
    :param detail_level: The detail level of the solid of the part.
    :param material: The material of the part, giving its mass and its color.
    :param name: The name of the part in the models. Defaults to the designation of the part.
    """

    #: Reference of the standard defining the part, for instance "ISO 4762"
    standard: ClassVar[str] = ""

    def __init__(
        self,
        solid: ClosedShell3D,
        interfaces: Iterable[Interface],
        detail_level: DetailLevel = DetailLevel.SIMPLIFIED,
        material: Material = DEFAULT_MATERIAL,
        name: str = "",
    ):
        self.detail_level = DetailLevel(detail_level)
        Part.__init__(self, solid, interfaces, material=material, name=name)

    def __repr__(self):
        return f"{self.__class__.__name__}({self.designation!r}, detail_level={self.detail_level.name})"

    @property
    @abstractmethod
    def designation(self) -> str:
        """
        Designation of the part in its standard, for instance "ISO 4762 - M8 x 30 - 12.9".
        """
