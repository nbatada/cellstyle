"""Put the reader's eye on the message: series named on the data, and a headline that states the finding."""
import numpy as np
from matplotlib import patheffects
from matplotlib.collections import PathCollection
from matplotlib.lines import Line2D


def direct_labels(ax, max_series=6):
    """Replace the legend with each series' name on the data: at a line's last point, at a point group's median.

    Works when the legend names lines or scatter groups one to one; otherwise the legend is kept.
    """
    legend = ax.get_legend()
    handles, labels = ax.get_legend_handles_labels()
    if legend is None or not 0 < len(handles) <= max_series or \
            [text.get_text() for text in legend.get_texts()] != labels or \
            not all(isinstance(handle, (Line2D, PathCollection)) for handle in handles):
        return ax
    ax.get_xlim(), ax.get_ylim()
    x0, y0, x1, y1 = ax.bbox.extents

    def visible(points, transform):
        # Anchor only on data inside the axes, so a zoomed view never names a series off the canvas.
        pixels = transform.transform(points)
        return points[(pixels[:, 0] >= x0 - .5) & (pixels[:, 0] <= x1 + .5) & (pixels[:, 1] >= y0 - .5) & (pixels[:, 1] <= y1 + .5)]

    placed = []
    for handle, label in zip(handles, labels):
        if isinstance(handle, Line2D):
            transform = handle.get_transform()
            points = np.column_stack([handle.get_xdata(orig=False), handle.get_ydata(orig=False)]).astype(float)
            points = visible(points[np.isfinite(points).all(axis=1)], transform)
            if not len(points):
                return ax
            anchor, color, align = tuple(points[-1]), handle.get_color(), "left"
            clearance = handle.get_markersize() / 2 + handle.get_linewidth() + 2
        else:
            transform = handle.get_offset_transform()
            offsets = np.asarray(handle.get_offsets(), float)
            offsets = visible(offsets[np.isfinite(offsets).all(axis=1)], transform)
            colors = handle.get_facecolor() if len(handle.get_facecolor()) else handle.get_edgecolor()
            if not len(offsets) or not len(colors):
                return ax
            anchor, color, align, clearance = tuple(np.median(offsets, axis=0)), colors[0], "center", 0
        # Lines such as axhline use axes fractions on one axis: place every anchor in the artist's own coordinates.
        placed.append([transform.transform(anchor)[1], anchor, color, align, label, clearance, transform])
    size = legend.get_texts()[0].get_fontsize()
    family = legend.get_texts()[0].get_fontfamily()
    legend.remove()
    # Keep line-end labels at least one text line apart, in their vertical order.
    placed.sort(key=lambda item: item[0])
    gap = ax.figure.dpi * size / 72 * 1.15
    for previous, current in zip(placed, placed[1:]):
        if current[3] == "left" and previous[3] == "left":
            current[0] = max(current[0], previous[0] + gap)
    for pixel_y, anchor, color, align, label, clearance, transform in placed:
        shift = (pixel_y - transform.transform(anchor)[1]) * 72 / ax.figure.dpi
        text = ax.annotate(label, anchor, xycoords=transform, xytext=(clearance, shift), textcoords="offset points",
                           ha=align, va="center", color=color, fontsize=size, family=family,
                           fontweight="bold", annotation_clip=False)
        if align == "center":
            text.set_path_effects([patheffects.withStroke(linewidth=2, foreground="white")])
    return ax


def headline(fig, text, note=None):
    """State the finding as a left-aligned headline; note (n, source, test) goes small and grey underneath."""
    from .figure import _spec
    roles = getattr(fig, "_cellstyle_roles", _spec((90, 60), None)[2])
    fig.suptitle(text, x=.01, ha="left", fontsize=roles["axes.titlesize"] * 1.15, fontweight="bold")
    if note is not None:
        fig.supxlabel(note, x=.01, ha="left", fontsize=roles["legend.fontsize"], color="#606060")
    return fig
