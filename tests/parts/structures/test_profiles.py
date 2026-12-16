import unittest

import design3d
from design3d.parts import DetailLevel, MateSolver, Side, get_material
from design3d.parts.structures import (
    ChannelProfile,
    CircularHollowProfile,
    EqualAngleProfile,
    IProfile,
    SquareHollowProfile,
)

PROFILES = (IProfile, ChannelProfile, EqualAngleProfile, SquareHollowProfile, CircularHollowProfile)

# Areas published by the manufacturers, in cm²: they check the dimensions and the radii together
PUBLISHED_AREAS = {
    IProfile: {"IPE 80": 7.64, "IPE 300": 53.81, "IPE 600": 155.98, "HEA 100": 21.24, "HEA 300": 112.5, "HEA 1000": 346.8,
               "HEB 100": 26.04, "HEB 300": 149.1, "HEB 800": 334.2},
    ChannelProfile: {"UPN 80": 11.0, "UPN 120": 17.0, "UPN 200": 32.2, "UPN 300": 58.8, "UPN 320": 75.8, "UPN 400": 91.5},
    EqualAngleProfile: {"L 50x50x6": 5.69, "L 100x100x10": 19.2, "L 150x150x15": 43.0, "L 200x200x24": 90.6},
    SquareHollowProfile: {"SHS 100x100x5": 18.7, "SHS 200x200x10": 74.9, "SHS 400x400x16": 243.0},
    CircularHollowProfile: {"CHS 114.3x3.6": 12.5, "CHS 219.1x8": 53.1, "CHS 457x16": 222.0},
}  # fmt: skip


class TestSteelProfiles(unittest.TestCase):
    def test_published_areas(self):
        for profile_class, areas in PUBLISHED_AREAS.items():
            for size, area in areas.items():
                with self.subTest(size=size):
                    self.assertAlmostEqual(1e4 * profile_class(size, 1.0).section_area() / area, 1.0, delta=0.004)

    def test_all_sizes(self):
        for profile_class in PROFILES:
            for size in profile_class.DIMENSIONS:
                with self.subTest(size=size):
                    profile = profile_class(size, 2.0)
                    self.assertAlmostEqual(profile.volume() / (2.0 * profile.section_area()), 1.0, 6)
                    # The envelope holds the section, with the same bounding box
                    envelope = profile_class(size, 2.0, detail_level=DetailLevel.ENVELOPE)
                    self.assertGreater(envelope.volume(), profile.volume())
                    self.assertAlmostEqual(envelope.section_area(), profile.section_area())
                    for bound in ("xmin", "xmax", "ymin", "ymax", "zmin", "zmax"):
                        self.assertAlmostEqual(
                            getattr(envelope.bounding_box, bound), getattr(profile.bounding_box, bound), 6
                        )

    def test_mass_and_designation(self):
        beam = IProfile("IPE 300", 6.0, material=get_material("S355J2"))
        self.assertEqual(beam.designation, "EN 10365 - IPE 300 x 6000 - S355J2")
        # EN 10365: 42.2 kg/m
        self.assertAlmostEqual(beam.linear_mass(), 42.2, delta=0.1)
        self.assertAlmostEqual(beam.mass(), 6 * beam.linear_mass(), 3)

    def test_invalid_parameters(self):
        with self.assertRaises(ValueError) as context:
            IProfile("IPE 310", 1.0)
        self.assertIn("IPE 300", str(context.exception))
        with self.assertRaises(ValueError):
            IProfile("IPE 300", 0.0)

    def test_interfaces(self):
        names = {
            IProfile: ["top", "bottom", "web_left", "web_right"],
            ChannelProfile: ["back", "top", "bottom"],
            EqualAngleProfile: ["leg_x", "leg_y"],
            SquareHollowProfile: ["top", "bottom", "left", "right"],
            CircularHollowProfile: ["outside", "bore"],
        }
        for profile_class, sides in names.items():
            profile = profile_class(next(iter(profile_class.DIMENSIONS)), 1.0)
            self.assertEqual(list(profile.interfaces), ["start", "end", *sides])
            if profile_class is CircularHollowProfile:
                continue
            for side in sides:
                with self.subTest(profile=profile.size, side=side):
                    # The frame is direct and on the surface, its normal pointing out of the material
                    frame = profile.interface(side).frame
                    self.assertAlmostEqual(frame.u.cross(frame.v).dot(frame.w), 1.0)
                    self.assertTrue(frame.u.is_close(design3d.Z3D))
                    point = frame.origin + 0.31 * design3d.Z3D
                    self.assertTrue(profile.solid.point_inside(point - 1e-4 * frame.w))
                    self.assertFalse(profile.solid.point_inside(point + 1e-4 * frame.w))

    def test_tube_interfaces(self):
        tube = CircularHollowProfile("CHS 114.3x5", 1.0)
        self.assertEqual([tube.interface(name).side for name in ("outside", "bore")], [Side.EXTERNAL, Side.INTERNAL])
        self.assertAlmostEqual(tube.interface("bore").diameter, 0.1043)

    def test_beam_on_column(self):
        # The bottom flange of a beam laid on the end of a column
        column, beam = IProfile("HEB 200", 3.0), IProfile("IPE 300", 5.0)
        solver = MateSolver()
        solver.fix(column)
        solver.mate(beam, "bottom", column, "end")
        solution = solver.solve()
        self.assertTrue(solution.converged)
        self.assertEqual(solution.free_degrees_of_freedom, 3)
        box = beam.placed(solution.placement(beam)).bounding_box
        self.assertAlmostEqual(box.zmin, 3.0, 6)
        self.assertAlmostEqual(box.zmax, 3.3, 6)


if __name__ == "__main__":
    unittest.main()
