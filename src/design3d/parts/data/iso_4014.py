"""
Dimensions of the hexagon head bolts, product grades A and B, from ISO 4014:2011.

Values in millimeters. For each size: thread pitch P (coarse thread), width across flats s, nominal head height k,
reference thread length b for the nominal lengths up to 125 mm (b + 6 up to 200 mm, b + 19 above), and the range of
nominal lengths l of the standard.
"""

# Nominal lengths of the standard, in millimeters
NOMINAL_LENGTHS = (
    25, 30, 35, 40, 45, 50, 55, 60, 65, 70, 80, 90, 100, 110, 120, 130, 140, 150, 160, 180, 200, 220, 240, 260, 280,
    300, 320, 340, 360,
)  # fmt: skip

# size: (P, s, k, b, minimum l, maximum l)
DIMENSIONS = {
    "M5": (0.8, 8.0, 3.5, 16, 25, 50),
    "M6": (1.0, 10.0, 4.0, 18, 30, 60),
    "M8": (1.25, 13.0, 5.3, 22, 40, 80),
    "M10": (1.5, 16.0, 6.4, 26, 45, 100),
    "M12": (1.75, 18.0, 7.5, 30, 50, 120),
    "M14": (2.0, 21.0, 8.8, 34, 60, 140),
    "M16": (2.0, 24.0, 10.0, 38, 65, 160),
    "M20": (2.5, 30.0, 12.5, 46, 80, 200),
    "M24": (3.0, 36.0, 15.0, 54, 90, 240),
    "M30": (3.5, 46.0, 18.7, 66, 110, 300),
    "M36": (4.0, 55.0, 22.5, 78, 140, 360),
}
