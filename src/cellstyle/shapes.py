"""Native box and violin summaries with an observation layer."""
from contextlib import nullcontext
import math

import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
import numpy as np
import pandas as pd
import seaborn as sns

from .colors import editorial_vivid
from .plots import _category_order
from .provenance import _validate_recipe
from .styling import _destination, _save_figure, style_plot
from .theme import theme_context
from .project import keeps_palette


def _readable_linear_ticks(values):
    """Return three-ish readable ticks inside the measured linear range."""
    values = np.asarray(values, dtype=float)
    lo, hi = values.min(), values.max()
    if lo == hi:
        padding = max(abs(lo), 1) * .05
        lo, hi = lo - padding, hi + padding
    target = (hi - lo) / 2
    unit = 10 ** math.floor(math.log10(target))
    step = max(candidate * unit for candidate in (1, 2, 2.5, 5, 10)
               if candidate * unit <= target)
    first = math.ceil(lo / step - 1e-9) * step
    last = math.floor(hi / step + 1e-9) * step
    return np.arange(first, last + step * .1, step)


def _observed_distribution(kind, data, x, y, hue, palette, ax, output, recipe, order=None, horizontal=False):
    _validate_recipe(recipe, verify=False)
    destination = _destination(output)
    keys = [x] if hue is None else [x, hue]
    if len(set([*keys, y])) != len(keys) + 1:
        raise ValueError("Use distinct columns for groups, subgroups, and measurements")
    if data.empty or data[keys].isna().any().any():
        raise ValueError("Supply observations with identified groups")
    if not pd.api.types.is_numeric_dtype(data[y]) or not np.isfinite(data[y].to_numpy(dtype=float, na_value=np.nan)).all():
        raise ValueError("Supply a finite numeric measurement for each observation")

    color_by = x if hue is None else hue
    groups = _category_order(data, x, order)
    identities = _category_order(data, color_by, None)
    if palette is None:
        palette = dict(zip(identities, editorial_vivid(len(identities))))
    if any(key not in palette for key in identities):
        raise ValueError("palette must supply a color for every displayed identity")
    palette = dict(palette)
    owned = ax is None
    with theme_context("manuscript") if owned else nullcontext():
        if owned:
            _, ax = plt.subplots(layout="constrained")
        # Long or many group names read better down the y axis than squeezed along x.
        grouping = dict(data=data, x=y if horizontal else x, y=x if horizontal else y, order=groups, hue=color_by,
                        hue_order=identities, palette=palette, dodge=hue is not None, ax=ax,
                        orient="y" if horizontal else "x")
        # Swarm dodging uses a categorical width of 0.8. Keep summary centers aligned.
        if kind == "box":
            # Keep Seaborn's .8 dodge centers while matching R's .65/n boxes.
            first = len(ax.patches)
            sns.boxplot(**grouping, width=.8 if hue is not None else .6,
                        gap=1 - .65 / .8 if hue is not None else 0,
                        saturation=1, linewidth=.4, showfliers=False,
                        legend=False)
            for patch in ax.patches[first:]:
                face = patch.get_facecolor()
                edge = patch.get_edgecolor()
                patch.set_facecolor((*face[:3], .25))
                patch.set_edgecolor((*edge[:3], 1))
        else:
            first = len(ax.collections)
            sns.violinplot(**grouping, width=.8 if hue is not None else .6,
                           gap=1 - .65 / .8 if hue is not None else 0, cut=0, inner=None,
                           density_norm="width", saturation=1, linewidth=.4, legend=False)
            for body in ax.collections[first:]:
                face = body.get_facecolor()[0]
                edge = body.get_edgecolor()[0]
                body.set_facecolor((*face[:3], .25))
                body.set_edgecolor((*edge[:3], 1))
        if data.groupby(keys, observed=True).size().max() <= 200:
            sns.swarmplot(**grouping, size=4.25, edgecolor="none", linewidth=0,
                          zorder=4, legend=hue is not None)
        else:
            # A beeswarm cannot place hundreds of points per group; jitter small marks instead.
            sns.stripplot(**grouping, size=1.5, alpha=.35, jitter=.25, edgecolor="none", linewidth=0,
                          zorder=4, legend=hue is not None)
        if owned and hue is not None:
            ax.legend(title=hue, frameon=False, handlelength=1, handletextpad=.35,
                      loc="upper left", bbox_to_anchor=(1.02, 1), borderaxespad=0)
        if owned:
            (ax.set_xticks if horizontal else ax.set_yticks)(_readable_linear_ticks(data[y]))
            style_plot(ax, size_mm=(90, max(45, 15 + 7 * len(groups))) if horizontal else (90 if hue is not None else 25 + 12 * len(groups), 60),
                       output=destination, recipe=recipe)
        elif destination is not None:
            _save_figure(ax.figure, destination, recipe=recipe)
    return ax


@keeps_palette
def boxplot(data, x, y, *, hue=None, palette=None, order=None, horizontal=False, ax=None, output=None, recipe=None):
    """Draw median, quartiles and 1.5-IQR whiskers with every observation once.

    Supply one row per observation. Optional hue dodges subgroups at each x level.
    A named palette can extend the eight default colors.
    """
    return _observed_distribution("box", data, x, y, hue, palette, ax, output, recipe, order, horizontal)


@keeps_palette
def violin(data, x, y, *, hue=None, palette=None, order=None, horizontal=False, ax=None, output=None, recipe=None):
    """Draw equal-width KDEs bounded to each observed range and raw points.

    Width describes distribution shape within a group. Constant or singleton
    groups retain their observations where a density cannot be estimated.
    """
    return _observed_distribution("violin", data, x, y, hue, palette, ax, output, recipe, order, horizontal)


def _shade(colour, amount):
    """colour mixed toward white (amount > 0) or black (amount < 0)."""
    rgb = np.array(mpl.colors.to_rgb(colour))
    return tuple(rgb + (1 - rgb) * amount if amount > 0 else rgb * (1 + amount))


@keeps_palette
def box(data, x, y, *, hue=None, unit=None, order=None, hue_order=None, palette=None, points=False, ax=None, output=None):
    """Grouped box plots in the look of a finished figure: tinted boxes with darker outlines and medians, whiskers to
    1.5 IQR, no outlier marks, faint value gridlines, and a one-row legend above with n per subgroup.

    hue dodges subgroups (cohorts, arms) inside each x group; a subgroup missing from a group leaves its slot empty so
    every subgroup keeps one position. unit: the column naming the subject (patient, donor), so the legend's n counts
    subjects, not rows of long-format data. points=True adds each observation as a small dark dot.
    """
    from .figure import _palette, figure
    destination = _destination(output)
    keys = [x] if hue is None else [x, hue]
    if data[[*keys, y]].isna().any().any():
        raise ValueError(f"Missing values are not silently dropped: {[*keys, y]}")
    groups = _category_order(data, x, order)
    levels = [None] if hue is None else _category_order(data, hue, hue_order)
    colours = _palette(groups if hue is None else levels, None, palette)
    owned = ax is None
    if owned:
        _, ax = figure((max(40, 22 + (10 + 7 * len(levels)) * len(groups)), 60))
    width = .8 / len(levels)
    for j, level in enumerate(levels):
        for i, group in enumerate(groups):
            values = data.loc[(data[x] == group) & ((data[hue] == level) if hue is not None else True), y].to_numpy(dtype=float)
            if not len(values):
                continue
            colour = colours[group if hue is None else level]
            edge = _shade(colour, -.35)
            line = dict(color=edge, linewidth=.8)
            ax.boxplot(values, positions=[i - .4 + width * (j + .5)], widths=width * .72, patch_artist=True, showfliers=False,
                       boxprops=dict(facecolor=_shade(colour, .55), edgecolor=edge, linewidth=.8),
                       medianprops=dict(color=edge, linewidth=1.4), whiskerprops=line, capprops=line, capwidths=width * .36,
                       manage_ticks=False)
            if points:
                spread = np.random.default_rng(0).uniform(-width * .18, width * .18, len(values))
                ax.scatter(i - .4 + width * (j + .5) + spread, values, s=3, color=edge, linewidths=0, zorder=3)
    ax.set_xticks(range(len(groups)), [str(group) for group in groups])
    ax.set(xlim=(-.6, len(groups) - .4), ylabel=y)
    ax.tick_params(axis="x", length=0)
    ax.yaxis.grid(True, color="#E3E3E3", linewidth=.4)
    ax.yaxis._cellstyle_grid = True
    ax.set_axisbelow(True)
    if hue is not None:
        # Repeated measures (every group holds the same subjects) give one n; groups that split the subjects add up.
        boxes = data.groupby([hue, x], observed=True).size()
        counts = {level: data.loc[data[hue] == level, unit].nunique() if unit is not None else
                  boxes[level].iloc[0] if boxes[level].nunique() == 1 and len(boxes[level]) > 1 else boxes[level].sum()
                  for level in levels}
        handles = [Patch(facecolor=_shade(colours[level], .55), edgecolor=_shade(colours[level], -.35), linewidth=.8,
                         label=f"{level} (n={counts[level]})") for level in levels]
        ax.legend(handles=handles, loc="lower left", bbox_to_anchor=(0, 1.01), ncols=len(levels), frameon=False,
                  borderaxespad=0, handlelength=1, handleheight=1, handletextpad=.4, columnspacing=1.2)
    if owned:
        style_plot(ax.figure, output=destination)
    elif destination is not None:
        _save_figure(ax.figure, destination)
    return ax
