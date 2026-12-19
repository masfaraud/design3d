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
