import dataclasses
import unittest

from design3d.parts.materials import MATERIALS, Material, MaterialFamily, get_material, materials_of_family


class TestMaterialsCatalog(unittest.TestCase):
    def test_get_by_name_and_number(self):
        self.assertIs(get_material("S355J2"), get_material("1.0577"))
        self.assertIs(get_material(" x5crni18-10 "), get_material("1.4301"))
        self.assertIs(get_material("EN AW-6082"), get_material("EN AW-6082 T6"))
        self.assertIs(get_material("cw614n"), MATERIALS["CuZn39Pb3"])

    def test_unknown_material(self):
        with self.assertRaises(KeyError) as context:
            get_material("S999")
        self.assertIn("S235JR", str(context.exception))

    def test_units(self):
        steel = get_material("S235JR")
        self.assertEqual(steel.density, 7850.0)
        self.assertAlmostEqual(steel.young_modulus, 210e9)
        self.assertAlmostEqual(steel.yield_strength, 235e6)
        self.assertAlmostEqual(steel.tensile_strength, 360e6)
        self.assertIsNone(get_material("16MnCr5").yield_strength)
        self.assertIsNone(get_material("EN-GJL-250").yield_strength)
        self.assertAlmostEqual(get_material("EN-GJL-250").tensile_strength, 250e6)

    def test_frozen(self):
        with self.assertRaises(dataclasses.FrozenInstanceError):
            get_material("C45").density = 1.0

    def test_families(self):
        stainless_steels = materials_of_family(MaterialFamily.STAINLESS_STEEL)
        self.assertIn(get_material("1.4404"), stainless_steels)
        self.assertTrue(all(material.family == MaterialFamily.STAINLESS_STEEL for material in stainless_steels))
        # Every family but OTHER has materials, and every material of the catalog is in one of them
        families = [family for family in MaterialFamily if family != MaterialFamily.OTHER]
        self.assertTrue(all(materials_of_family(family) for family in families))
        self.assertEqual(sum(len(materials_of_family(family)) for family in families), len(MATERIALS))

    def test_consistency(self):
        # The concretes and the timbers have no number in their standards, and other ranges of properties
        others = (MaterialFamily.CONCRETE, MaterialFamily.TIMBER)
        metals = [material for material in MATERIALS.values() if material.family not in others]
        numbers = [material.number for material in metals]
        self.assertEqual(len(numbers), len(set(numbers)))
        for material in metals:
            with self.subTest(material=material.name):
                self.assertTrue(1000.0 < material.density < 10000.0)
                self.assertTrue(all(0.0 <= component <= 1.0 for component in material.color))
                self.assertTrue(50e9 < material.young_modulus < 250e9)
                self.assertTrue(0.25 <= material.poisson_ratio <= 0.35)
                self.assertTrue(material.standard and material.number and material.condition)
                if material.yield_strength is not None:
                    self.assertLess(material.yield_strength, material.tensile_strength)

    def test_concretes_and_timbers(self):
        concrete, timber = get_material("C30/37"), get_material("GL24h")
        self.assertAlmostEqual(concrete.compressive_strength, 30e6)
        self.assertAlmostEqual(concrete.young_modulus, 33e9)
        self.assertIsNone(concrete.tensile_strength)
        self.assertAlmostEqual(timber.compressive_strength, 24e6)
        self.assertAlmostEqual(timber.tensile_strength, 19.2e6)
        for family in (MaterialFamily.CONCRETE, MaterialFamily.TIMBER):
            for material in materials_of_family(family):
                with self.subTest(material=material.name):
                    self.assertTrue(400.0 < material.density < 2600.0)
                    self.assertTrue(10e9 < material.young_modulus < 40e9)
                    self.assertTrue(10e6 < material.compressive_strength < 60e6)
                    self.assertTrue(material.standard and material.condition)

    def test_custom_material(self):
        material = Material("PA6", 1140.0, (0.9, 0.9, 0.85))
        self.assertEqual(material.family, MaterialFamily.OTHER)
        self.assertIsNone(material.young_modulus)


if __name__ == "__main__":
    unittest.main()
