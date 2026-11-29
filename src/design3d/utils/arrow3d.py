"""
3D arrow drawn with matplotlib.

It is in its own module, so that importing design3d does not import matplotlib.
"""

import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch
from mpl_toolkits.mplot3d import proj3d


class Arrow3D(FancyArrowPatch):
    """Arrow in a 3D matplotlib axes, from a starting point along a vector (x, y, z)."""

    def __init__(self, x, y, z, starting_point=None, *args, **kwargs):
        FancyArrowPatch.__init__(self, (0, 0), (0, 0), *args, **kwargs)
        if starting_point is None:
            starting_point = (0.0, 0.0, 0.0)

        self.starting_point = starting_point
        self._xyz = x, y, z

    def do_3d_projection(self, renderer=None):
        """
        Project the arrow in the 2D view of the axes. Called by Matplotlib on 3D artists, do not rename this method!

        :return: The minimal depth of the arrow, used by Matplotlib to sort the artists.
        """
        x1, y1, z1 = self.starting_point
        dx, dy, dz = self._xyz
        x2, y2, z2 = (dx + x1, dy + y1, dz + z1)
        xn, yn, zn = proj3d.proj_transform((x1, x2), (y1, y2), (z1, z2), self.axes.M)
        self.set_positions((xn[0], yn[0]), (xn[1], yn[1]))
        return min(zn)

    def draw(self, renderer):
        """
        Draw the arrow by overloading a Matplotlib method. Do not rename this method!

        """
        self.do_3d_projection(renderer)
        FancyArrowPatch.draw(self, renderer)

    def plot(self, ax=None, color="b"):
        if ax is None:
            fig = plt.figure()
            ax = fig.add_subplot(111, projection="3d")

        points = [self.start, self.end]
        x = [p.x for p in points]
        y = [p.y for p in points]
        z = [p.z for p in points]
        ax.plot(x, y, z, "o-k")
        return ax
