import unittest

import design3d
from design3d.core import Assembly, VolumeModel
from design3d.parts import CustomPart, bill_of_materials
from design3d.parts.fasteners import HexagonNut, PlainWasher
from design3d.primitives3d import Block


def block(side: float) -> Block:
    return Block(design3d.Frame3D(design3d.O3D, side * design3d.X3D, side * design3d.Y3D, side * design3d.Z3D))


class TestBillOfMaterials(unittest.TestCase):
    def test_assembly(self):
        nut, washer = HexagonNut("M8"), PlainWasher("M8")
        shell = block(0.01)
        shell.name = "Cover"
        stack = Assembly([washer, nut], [design3d.OXYZ] * 2, name="Stack")
        model = VolumeModel([Assembly([stack, PlainWasher("M8"), shell], [design3d.OXYZ] * 3)])
        bill = bill_of_materials(model)
        self.assertEqual(
            [(line.designation, line.quantity) for line in bill.lines],
            [("ISO 7089 - 8 - 200 HV", 2), ("ISO 4032 - M8 - 8", 1)],
        )
        self.assertAlmostEqual(bill.mass, 2 * washer.mass() + nut.mass())
        self.assertEqual(bill.without_material, ["Cover"])
        self.assertIn("2 x ISO 7089 - 8 - 200 HV (S235JR)", str(bill))
        self.assertIn("not in the total: Cover", str(bill))

    def test_same_name_different_parts(self):
        small, large = CustomPart("Spacer", block(0.01), []), CustomPart("Spacer", block(0.02), [])
        bill = bill_of_materials(Assembly([small, large], [design3d.OXYZ] * 2))
        self.assertEqual([line.quantity for line in bill.lines], [1, 1])
        self.assertAlmostEqual(bill.mass, 7850.0 * 9e-6)

    def test_part(self):
        self.assertAlmostEqual(bill_of_materials(HexagonNut("M8")).mass, HexagonNut("M8").mass())
        self.assertNotIn("not in the total", str(bill_of_materials(HexagonNut("M8"))))


if __name__ == "__main__":
    unittest.main()
