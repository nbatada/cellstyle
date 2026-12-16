"""Put the reader's eye on the message: series named on the data, and a headline that states the finding."""
from functools import partial

import warnings
import numpy as np
from matplotlib import patheffects
from matplotlib.collections import PathCollection
from matplotlib.container import BarContainer
from matplotlib.lines import Line2D
from matplotlib.transforms import Affine2D

LEADER = "#777777"


def _spread(values, gap):
    """Values moved apart to at least gap, in their order, each as little as possible (crowded runs centre on their
    own positions); and the run each value ended up in."""
    order = np.argsort(values)
    runs = []
    start = lambda run: np.mean(np.array(run) - gap * np.arange(len(run)))
    for value in np.asarray(values, float)[order]:
        runs.append([value])
        while len(runs) > 1 and start(runs[-2]) + gap * len(runs[-2]) > start(runs[-1]):
            runs[-2:] = [runs[-2] + runs[-1]]
    placed = np.concatenate([start(r) + gap * np.arange(len(r)) for r in runs])
    result, run = np.empty(len(placed)), np.empty(len(placed), int)
    result[order], run[order] = placed, np.repeat(np.arange(len(runs)), [len(r) for r in runs])
    return result, run


class _Beside:
    """Names beside the ends of lines and stacked bars, set at draw time: each at its anchor, moved up or down only as
    far as needed to clear its neighbours, and joined to its anchor by a leader when moved."""

    def __init__(self, items):
        self.items, self.texts = items, []

    def at(self, i):
        # A bound method, not a closure, so a deep copy of the figure (cs.export) places its own copy.
        return partial(self._at, i)

    def _at(self, i, renderer):
        pixel = renderer.points_to_pixels(1)
        anchors = np.array([t.transform(point) for point, t, *_ in self.items])
        gap = 1.25 * max(text.get_fontsize() for text in self.texts) * pixel
        ys, runs = _spread(anchors[:, 1], gap)
        # A run of names that had to move apart sits a little further out, every name on a leader.
        moved = (abs(ys - anchors[:, 1])[runs == runs[i]] > .3 * gap).any()
        # A stack's level missing from the last bar is named in the column beside it, on a leader to where it is drawn.
        point, transform, clearance, column = self.items[i]
        start = anchors[i, 0] if column is None else transform.transform((column, point[1]))[0]
        self.texts[i].arrow_patch.set_visible(moved or start - anchors[i, 0] > 1)
        return Affine2D().translate(start + (clearance + (6 if moved else 0)) * pixel, ys[i])


def _anchor(ax, handle):
    """(point, its transform, (clearance in points, x of the name column or None), colour, where) naming one legend
    entry on the data, or None."""
    x0, y0, x1, y1 = ax.bbox.extents

    def visible(points, transform):
        # Anchor only on data inside the axes, so a zoomed view never names a series off the canvas.
        points = points[np.isfinite(points).all(axis=1)]
        pixels = transform.transform(points) if len(points) else points
        return points[(pixels[:, 0] >= x0 - .5) & (pixels[:, 0] <= x1 + .5) & (pixels[:, 1] >= y0 - .5) & (pixels[:, 1] <= y1 + .5)] if len(points) else points

    if isinstance(handle, Line2D):
        points = visible(np.column_stack([handle.get_xdata(orig=False), handle.get_ydata(orig=False)]).astype(float), handle.get_transform())
        return None if not len(points) else (tuple(points[-1]), handle.get_transform(),
                                              (handle.get_markersize() / 2 + handle.get_linewidth() + 2, None), handle.get_color(), "beside")
    if isinstance(handle, PathCollection):
        points = visible(np.asarray(handle.get_offsets(), float), handle.get_offset_transform())
        colours = handle.get_facecolor() if len(handle.get_facecolor()) else handle.get_edgecolor()
        return None if not len(points) or not len(colours) else (tuple(np.median(points, axis=0)), handle.get_offset_transform(), (0, None), colours[0], "on")
    if isinstance(handle, BarContainer) and handle.orientation == "vertical" and len(handle):
        # A level is named beside the last bar, level with its segment in the last bar that has it.
        low, high = sorted(ax.get_xlim())
        shown = [p for p in handle if np.isfinite([p.get_x(), p.get_width()]).all() and low <= p.get_x() + p.get_width() / 2 <= high]
        bottom, top = sorted(ax.get_ylim())
        # The visible part of each segment (a y-zoomed axis can hide some or all of it).
        span = lambda p: (max(min(p.get_y(), p.get_y() + p.get_height()), bottom), min(max(p.get_y(), p.get_y() + p.get_height()), top))
        bars = [p for p in shown if np.isfinite([p.get_y(), p.get_height()]).all() and p.get_height() and span(p)[0] < span(p)[1]]
        if not bars:
            return None
        bar, end = max(bars, key=lambda p: p.get_x()), max(p.get_x() + p.get_width() for p in shown)
        right = bar.get_x() + bar.get_width()
        return ((right, sum(span(bar)) / 2), ax.transData, (2, None if right == end else end), bar.get_facecolor(), "beside")
    return None


def direct_labels(ax, max_series=6):
    """Replace the legend with each series' name on the data, as NEJM does: beside a line's last point or beside the
    last bar of a stack (level with its segment), moved apart where names would collide and then joined to their data
    by a leader; at the middle of a group of points, kept clear of the other names.

    Works when the legend names lines, point groups or stacked bars one to one; otherwise the legend is kept.
    """
    legend = ax.get_legend()
    handles, labels = ax.get_legend_handles_labels()
    # Names go right of the data: a reversed x axis keeps its legend.
    why = ("there is no legend" if legend is None else "the x axis is reversed" if ax.xaxis_inverted()
           else f"{len(handles)} series, more than max_series={max_series}" if len(handles) > max_series
           else "the legend does not name the plotted series one to one"
           if not handles or [text.get_text() for text in legend.get_texts()] != labels else None)
    ax.get_xlim(), ax.get_ylim()
    anchors = [] if why else [_anchor(ax, handle) for handle in handles]
    if why is None and any(anchor is None for anchor in anchors):
        why = "some series are not a line, a point group or stacked bars"
    if why:
        warnings.warn(f"cs.direct_labels kept the legend: {why}.", UserWarning, stacklevel=2)
        return ax
    size, family = legend.get_texts()[0].get_fontsize(), legend.get_texts()[0].get_fontfamily()
    legend.remove()
    beside = _Beside([(point, transform, *clearance) for point, transform, clearance, _, where in anchors if where == "beside"])
    groups = []
    for (point, transform, _, colour, where), label in zip(anchors, labels):
        style = dict(color=colour, fontsize=size, family=family, fontweight="bold", va="center", annotation_clip=False)
        if where == "beside":
            text = ax.annotate(label, point, xycoords=transform, xytext=(0, 0), textcoords=beside.at(len(beside.texts)), ha="left",
                               arrowprops=dict(arrowstyle="-", color=LEADER, lw=.5, shrinkA=1, shrinkB=1), **style)
            beside.texts.append(text)
        else:
            text = ax.annotate(label, point, xycoords=transform, ha="center", **style)
            text.set_path_effects([patheffects.withStroke(linewidth=2, foreground="white")])
            groups.append(text)
        text._cellstyle_role = "legend.fontsize"
    if len(groups) > 1:
        from .labels import repel_labels
        repel_labels(groups, ax, leader_color=LEADER, leader_width=.5, leader_alpha=1)
    return ax


def headline(fig, text, note=None):
    """State the finding as a left-aligned headline; note (n, source, test) goes small and grey underneath."""
    from .figure import _spec
    roles = getattr(fig, "_cellstyle_roles", _spec((90, 60), None)[2])
    fig.suptitle(text, x=.01, ha="left", fontsize=roles["axes.titlesize"] * 1.15, fontweight="bold")
    if note is not None:
        fig.supxlabel(note, x=.01, ha="left", fontsize=roles["legend.fontsize"], color="#606060")
    return fig
