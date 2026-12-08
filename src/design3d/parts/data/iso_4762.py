"""
Dimensions of the hexagon socket head cap screws, from ISO 4762:2004.

Values in millimeters. For each size: thread pitch P (coarse thread), maximum head diameter dk of plain heads, maximum
head height k, nominal socket size s (across flats), minimum socket depth t, reference thread length b (for the
nominal lengths up to 125 mm), and the range of nominal lengths l of the standard.
"""

# Nominal lengths of the standard, in millimeters
NOMINAL_LENGTHS = (
    2.5, 3, 4, 5, 6, 8, 10, 12, 16, 20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 70, 80, 90, 100, 110, 120, 130, 140, 150,
    160, 180, 200,
)  # fmt: skip

# size: (P, dk, k, s, t, b, minimum l, maximum l)
DIMENSIONS = {
    "M1.6": (0.35, 3.0, 1.6, 1.5, 0.7, 15, 2.5, 16),
    "M2": (0.4, 3.8, 2.0, 1.5, 1.0, 16, 3, 20),
    "M2.5": (0.45, 4.5, 2.5, 2.0, 1.1, 17, 4, 25),
    "M3": (0.5, 5.5, 3.0, 2.5, 1.3, 18, 5, 30),
    "M4": (0.7, 7.0, 4.0, 3.0, 2.0, 20, 6, 40),
    "M5": (0.8, 8.5, 5.0, 4.0, 2.5, 22, 8, 50),
    "M6": (1.0, 10.0, 6.0, 5.0, 3.0, 24, 10, 60),
    "M8": (1.25, 13.0, 8.0, 6.0, 4.0, 28, 12, 80),
    "M10": (1.5, 16.0, 10.0, 8.0, 5.0, 32, 16, 100),
    "M12": (1.75, 18.0, 12.0, 10.0, 6.0, 36, 20, 120),
    "M14": (2.0, 21.0, 14.0, 12.0, 7.0, 40, 25, 140),
    "M16": (2.0, 24.0, 16.0, 14.0, 8.0, 44, 25, 160),
    "M20": (2.5, 30.0, 20.0, 17.0, 10.0, 52, 30, 200),
    "M24": (3.0, 36.0, 24.0, 19.0, 12.0, 60, 40, 200),
    "M30": (3.5, 45.0, 30.0, 22.0, 15.5, 72, 45, 200),
    "M36": (4.0, 54.0, 36.0, 27.0, 19.0, 84, 55, 200),
}
