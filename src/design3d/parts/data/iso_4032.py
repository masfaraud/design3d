"""
Dimensions of the hexagon regular nuts (style 1), from ISO 4032:2012.

Values in millimeters. For each size: thread pitch P (coarse thread), nominal width across flats s, and maximum nut
height m.
"""

# size: (P, s, m)
DIMENSIONS = {
    "M1.6": (0.35, 3.2, 1.3),
    "M2": (0.4, 4.0, 1.6),
    "M2.5": (0.45, 5.0, 2.0),
    "M3": (0.5, 5.5, 2.4),
    "M4": (0.7, 7.0, 3.2),
    "M5": (0.8, 8.0, 4.7),
    "M6": (1.0, 10.0, 5.2),
    "M8": (1.25, 13.0, 6.8),
    "M10": (1.5, 16.0, 8.4),
    "M12": (1.75, 18.0, 10.8),
    "M14": (2.0, 21.0, 12.8),
    "M16": (2.0, 24.0, 14.8),
    "M20": (2.5, 30.0, 18.0),
    "M24": (3.0, 36.0, 21.5),
    "M30": (3.5, 46.0, 25.6),
    "M36": (4.0, 55.0, 31.0),
}
