"""
Unit costs of the building, excluding taxes, in euros of 2026: orders of magnitude of the cost studies of collective
housing in Île-de-France and in Lyon, to compare the options of the design systems rather than to price a project.
"""

# Basement level, per m2: earthworks, retaining walls, slabs, waterproofing, ventilation, fire safety and lighting
BASEMENT_COST = 950.0
# Extra cost of each level under the first one: deeper retaining walls, dewatering
DEEPER_LEVEL_EXTRA = 0.2
# Extra cost of the ramps over the basement, per m2 of their footprint: sloped slabs, side walls, heating at the top
STRAIGHT_RAMP_COST = 350.0
# Curved ramps need curved formwork and walls
CURVED_RAMP_COST = 900.0
# Landings of the ramps with half-level flights, per m2
LANDING_COST = 300.0
# Covered entrance at the ground floor, per m2
ENTRANCE_COST = 600.0
# Cellar in the basement, each: block partitions, door, lighting (its floor is in the basement)
CELLAR_COST = 1_500.0
# Car park gate, and traffic lights of a one way ramp
GATE_COST = 8_000.0
TRAFFIC_LIGHTS_COST = 9_000.0
# Car lift of the through type with its pit and its doors, for two stops, and per extra stop
CAR_LIFT_COST = 85_000.0
CAR_LIFT_STOP_COST = 15_000.0
# Yearly maintenance of a car lift (contract and wear parts), and of a gate
CAR_LIFT_MAINTENANCE = 5_000.0
GATE_MAINTENANCE = 600.0
# Yearly operation of a basement level, per m2: lighting, ventilation, cleaning
BASEMENT_OPERATION = 4.0
# Core (its walls are in the structure), per level: the stair, its flights, landings, steps and handrails; the lighting
# and the signs; the front with its hatch of a duct of the landing; then a fire door, and a m2 of lobby and of landing
# finished (floor, ceiling, paint)
STAIR_LEVEL_COST = 9_000.0
CORE_LIGHTING_LEVEL_COST = 1_500.0
LANDING_DUCT_LEVEL_COST = 1_500.0
FIRE_DOOR_COST = 1_800.0
LOBBY_COST = 450.0
# Smoke vent at the top of a stair, with its control at the ground floor
STAIR_VENT_COST = 6_000.0
# Lift with a cabin for a wheelchair, for two stops, and per extra stop
LIFT_COST = 45_000.0
LIFT_STOP_COST = 4_000.0
# Yearly maintenance of a lift
LIFT_MAINTENANCE = 2_500.0
# Structure: concrete supplied and placed, per m3, and reinforcement, per kg
CONCRETE_COST = 180.0
REINFORCEMENT_COST = 1.6
# Formwork per m2, by element: the walls are cast in large panel forms, the columns and the beams one by one
FORMWORK_COSTS = {
    "slab": 30.0,
    "flat slab": 32.0,
    "wall": 20.0,
    "column": 60.0,
    "transfer beam": 60.0,
    "footing": 25.0,
}
# Usual ratios of reinforcement, in kg per m3 of concrete, by element: the flat slabs need more, against punching
REINFORCEMENT_RATIOS = {
    "slab": 85.0,
    "flat slab": 115.0,
    "wall": 40.0,
    "column": 160.0,
    "transfer beam": 220.0,
    "footing": 60.0,
}
# Transfer beams, per meter on top of their materials: shoring under them until the floors above hold
TRANSFER_BEAM_COST = 900.0
# Smoke control of the corridors of the 3rd family B: extraction fan on the roof and ducts, per core, and the vents
# and the detection of each floor with a corridor; yearly maintenance per core
SMOKE_CONTROL_COST = 35_000.0
SMOKE_CONTROL_LEVEL_COST = 5_000.0
SMOKE_CONTROL_MAINTENANCE = 1_500.0
# Separating walls between the dwellings and along the corridors (acoustic double plasterboard walls), per m2, but
# where a bearing wall of the structure separates them already
SEPARATING_WALL_COST = 70.0
# Interiors of the dwellings: partitions (plasterboard on metal studs, 72 mm), per m2; interior doors and entrance
# doors (fire and burglar resistant), each; windows and French windows (aluminium and wood, double glazing,
# shutters), per m2 of opening
PARTITION_COST = 45.0
INTERIOR_DOOR_COST = 350.0
ENTRANCE_DOOR_COST = 1_200.0
WINDOW_COST = 650.0
# The rest of the works, per m2 of floor, until their own design systems price them: façades, roofing, finishes,
# plumbing but the waste water stacks, electricity, heating and ventilation
OTHER_WORKS_COST = 1_075.0
# Waste water stack, per floor: cast iron or acoustic pipe of 100 mm, its branches, its fire collar and its casing;
# offset in a false ceiling (insulated casing, access panel); pipes hung under the basement slab or in an offset, per m
STACK_FLOOR_COST = 1_000.0
STACK_OFFSET_COST = 1_500.0
COLLECTOR_COST = 180.0
