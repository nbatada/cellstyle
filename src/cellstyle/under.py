"""What NEJM sets under an axis: the names of groups of ticks under a line spanning them (cs.group_axis) and
counts lined up under the ticks (cs.counts_under: N per group, number at risk). Positions are found when the figure
is drawn, so they follow a later cs.restyle, resize or change of text size."""
from functools import partial

import numpy as np
import pandas as pd
from matplotlib.artist import Artist
from matplotlib.colors import to_rgba_array
from matplotlib.container import BarContainer
from matplotlib.lines import Line2D
from matplotlib.transforms import Affine2D, blended_transform_factory

from .project import _names


class _Under:
    def __init__(self, ax):
        self.ax, self.groups, self.counts = ax, {"x": [], "y": []}, []
        self.pad = {"x": ax.xaxis.labelpad, "y": ax.yaxis.labelpad}
        self.numbers = []

    def _axis(self, name):
        return self.ax.xaxis if name == "x" else self.ax.yaxis

    def _depth(self, name, levels=None):
        """Points taken by the first `levels` group levels under the tick labels: a gap, the line, the names."""
        return sum(3 + 1.2 * level[0].get_fontsize() for level in self.groups[name][:levels])

    def _edge(self, name, renderer):
        """Pixel edge of the tick labels on the outer side (bottom for x, left for y)."""
        ax, axis = self.ax, self._axis(name)
        boxes = [t.label1.get_window_extent(renderer) for t in axis._update_ticks() if t.label1.get_visible() and t.label1.get_text()]
        if name == "x":
            return min([b.y0 for b in boxes], default=ax.bbox.y0)
        return min([b.x0 for b in boxes], default=ax.bbox.x0)

    def _sync(self):
        # An axis title moves out past the group names.
        for name in ("x", "y"):
            if self.groups[name]:
                self._axis(name).labelpad = self.pad[name] + self._depth(name)

    def at(self, name, level, points):
        """Coordinates for group level `level`: positions along the axis in data units, and 0 across it at `points`
        beyond the levels before it."""
        # Bound methods, not closures, so a deep copy of the figure (cs.export) places its own copy.
        return partial(self._at, name, level, points)

    def _at(self, name, level, points, renderer):
        ax = self.ax
        self._sync()
        edge = self._edge(name, renderer) - renderer.points_to_pixels(self._depth(name, level) + points)
        shift = Affine2D().translate(0, edge) if name == "x" else Affine2D().translate(edge, 0)
        return blended_transform_factory(ax.transData, shift) if name == "x" else blended_transform_factory(shift, ax.transData)

    def below(self, row, across):
        """Coordinates for row `row` of the count tables: x in `across` units (None: left of the counts), 0 at the top of the row, below
        everything else under the x axis (tick labels, group names, axis title)."""
        return partial(self._below, row, across)

    def _below(self, row, across, renderer):
        ax = self.ax
        points = 3 + 1.25 * self.counts[0].get_fontsize() * row
        self._sync()
        box = ax.xaxis.get_tightbbox(renderer)
        edge = min(box.y0 if box is not None else ax.bbox.y0, self._edge("x", renderer) - renderer.points_to_pixels(self._depth("x")))
        y = Affine2D().translate(0, edge - renderer.points_to_pixels(points))
        if across is not None:
            return blended_transform_factory(across, y)
        name = self.counts[row]
        if getattr(name, "_cellstyle_series", None) is not None:
            name.set_color(_colour(name._cellstyle_series))
        # Row names end left of every count and of the y tick labels.
        boxes = [t.get_window_extent(renderer) for t in self.numbers if t.get_text()]
        boxes += [t.label1.get_window_extent(renderer) for t in ax.yaxis._update_ticks() if t.label1.get_visible() and t.label1.get_text()]
        left = min([b.x0 for b in boxes], default=ax.bbox.x0) - renderer.points_to_pixels(4)
        return blended_transform_factory(Affine2D().translate(left, 0), y)


class _Pad(Artist):
    """Drawn before the axis, so its title is already moved past the group names (no layout engine draws first)."""

    def __init__(self, under):
        super().__init__()
        self.under, self.zorder = under, -1e9
        self.set_in_layout(False)

    def draw(self, renderer):
        self.under._sync()


def _under(ax):
    if not hasattr(ax, "_cellstyle_under"):
        ax._cellstyle_under = _Under(ax)
        ax.add_artist(_Pad(ax._cellstyle_under))
    return ax._cellstyle_under


def _positions(axis, keys):
    """Positions of keys on an axis: tick names on an axis of groups, else the keys are values on the axis."""
    names = dict(_names(axis))
    if names:
        missing = [k for k in keys if str(k) not in names]
        if missing:
            raise ValueError(f"not on the axis: {', '.join(map(str, missing))}; ticks are {', '.join(names)}")
        return [names[str(k)] for k in keys]
    return [float(k) for k in keys]


def _colour(artist):
    """The colour a series is drawn in: a line's, a point group's first face (else edge: hollow points), a bar stack's."""
    if isinstance(artist, Line2D):
        return artist.get_color()
    if isinstance(artist, BarContainer):
        return artist.patches[0].get_facecolor()
    faces = [*to_rgba_array(artist.get_facecolor()), *to_rgba_array(artist.get_edgecolor())]
    return faces[0] if faces else None


def _size(ax):
    roles = getattr(ax.figure, "_cellstyle_roles", None)
    return roles["xtick.labelsize"] if roles else ax.xaxis.get_ticklabels()[0].get_fontsize() if ax.xaxis.get_ticklabels() else 7


def group_axis(ax, groups, *, axis="x"):
    """Name groups of ticks under the tick labels, each over a line spanning its ticks (NEJM's bracketed category
    axis: lineage under cell types, condition under donors). Call again for an outer level.

    groups: {tick name: group}, or one group per tick in axis order. Ticks of a group that are not next to each
    other get one line each."""
    under, along = _under(ax), ax.xaxis if axis == "x" else ax.yaxis
    ticks = sorted(_names(along), key=lambda t: t[1])
    if not ticks:
        raise ValueError(f"group_axis needs named ticks on the {axis} axis")
    parents = [groups.get(name) for name, _ in ticks] if isinstance(groups, dict) else list(groups)
    if len(parents) != len(ticks):
        raise ValueError(f"{len(parents)} groups for {len(ticks)} ticks")
    positions = np.array([p for _, p in ticks], float)
    half = .5 * (np.diff(positions).min() if len(positions) > 1 else 1)
    size, level, k = _size(ax), [], len(under.groups[axis])
    runs = [(parent, positions[i], positions[j - 1]) for parent, i, j in
            ((parents[i], i, next((j for j in range(i + 1, len(parents)) if parents[j] != parents[i]), len(parents)))
             for i in range(len(parents)) if i == 0 or parents[i] != parents[i - 1]) if parent is not None]
    line = under.at(axis, k, 2)
    for parent, first, last in runs:
        low, high = first - .8 * half, last + .8 * half
        ends = ((low, 0), (high, 0)) if axis == "x" else ((0, low), (0, high))
        rule = ax.annotate("", ends[0], xycoords=line, xytext=ends[1], textcoords=line, annotation_clip=False,
                           arrowprops=dict(arrowstyle="-", color="#000000", lw=.8, shrinkA=0, shrinkB=0))
        middle = (first + last) / 2
        text = ax.annotate(str(parent), (middle, 0) if axis == "x" else (0, middle), xycoords=under.at(axis, k, 3.5),
                           ha="center", va="top" if axis == "x" else "bottom", rotation=0 if axis == "x" else 90,
                           rotation_mode="anchor" if axis == "y" else "default", fontsize=size, color="#000000", annotation_clip=False)
        rule._cellstyle_final = True
        level.append(text)
    under.groups[axis].append(level or [ax.text(0, 0, "", visible=False)])
    under._sync()
    return ax


def counts_under(ax, counts, *, title=None, colours=None):
    """Counts lined up under the x ticks, below the axis title (NEJM's N per group and number at risk).

    counts: {group or x value: count} for one row, or a DataFrame with one row per series (named on the left, in
    the series' colour) and one column per group or x value. Keys are tick names on an axis of groups, else values
    on the axis. title: a first line, such as "No. at risk"; for one row it names the row instead."""
    under, size = _under(ax), _size(ax)
    table = pd.DataFrame([counts]) if isinstance(counts, (dict, pd.Series)) else pd.DataFrame(counts)
    if isinstance(counts, (dict, pd.Series)):
        table.index = [title or "N"]
        title = None
    positions = _positions(ax.xaxis, list(table.columns))
    # A row named like a series (a line, point group or bar stack) is written in its colour, read when drawn so it
    # follows a later cs.restyle; explicit colours stay.
    series = {a.get_label(): a for a in [*ax.lines, *ax.collections]}
    series |= {c.get_label(): c for c in ax.containers if isinstance(c, BarContainer) and len(c)}
    series = {name: a for name, a in series.items() if _colour(a) is not None and name not in (colours or {})}
    rows = ([(title, None)] if title else []) + list(table.iterrows())
    for name, values in rows:
        offset = len(under.counts)
        if values is not None:
            for x, value in zip(positions, values):
                text = "" if pd.isna(value) else f"{value:,.0f}" if float(value).is_integer() else f"{value:,}"
                under.numbers.append(ax.annotate(text, (x, 0), xycoords=under.below(offset, ax.transData), ha="center", va="top", fontsize=size, color="#000000", annotation_clip=False))
        text = ax.annotate(str(name), (0, 0), xycoords=under.below(offset, None), ha="right", va="top", fontsize=size, annotation_clip=False,
                           color=(colours or {}).get(name, "#000000") if values is not None else "#000000")
        if values is not None and name in series:
            text._cellstyle_series = series[name]
        under.counts.append(text)
    return ax
