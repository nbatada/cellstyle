"""Native Matplotlib annotated heatmap.

These functions only render supplied summaries.  They do not aggregate AnnData,
select markers, infer identity, or choose an expression transformation.
"""
from __future__ import annotations

from contextlib import nullcontext
from collections.abc import Sequence
import warnings

import matplotlib.pyplot as plt
from matplotlib.colors import Colormap, LinearSegmentedColormap, to_hex
from matplotlib.patches import Patch
from matplotlib.transforms import Affine2D, Bbox, ScaledTranslation, blended_transform_factory
import numpy as np
import pandas as pd

from .colors import EDITORIAL_VIVID, marker_heatmap_cmap, positive_cmap
from .figure import colorbar
from .provenance import _validate_recipe
from .styling import _destination, _readable, _save_figure, style_plot
from .project import project
from .theme import BASE_SIZE, roles, theme_context


# Blue-white-red as ComplexHeatmap's colorRamp2(c(-1, 0, 1), c("#3A73B5", "#F7F7F7", "#C8413C")) draws it (LAB steps):
# the ends stay saturated without turning near-black.
DIVERGING = LinearSegmentedColormap.from_list("cellstyle_diverging", [
    "#3A73B5", "#688CC2", "#8EA5D0", "#B1C0DD", "#D4DBEA", "#F7F7F7", "#F4D3CF", "#EEB0A8", "#E48D82", "#D7695E", "#C8413C"])


def _table(value, name):
    if not isinstance(value, pd.DataFrame) or value.empty:
        raise TypeError(f"{name} must be a non-empty pandas DataFrame")
    if not value.index.is_unique or not value.columns.is_unique:
        raise ValueError(f"{name} index and columns must be unique")
    for axis_name, labels in (("index", value.index), ("columns", value.columns)):
        visible = []
        for label in labels:
            if pd.isna(label):
                raise ValueError(f"{name} {axis_name} labels must be non-missing and visibly unique")
            display = str(label)
            if not display.strip():
                raise ValueError(f"{name} {axis_name} labels must be non-missing and visibly unique")
            visible.append(display)
        if len(set(visible)) != len(visible):
            raise ValueError(f"{name} {axis_name} labels must remain visibly unique")
    if not all(pd.api.types.is_numeric_dtype(dtype) for dtype in value.dtypes):
        raise TypeError(f"{name} values must be numeric")
    return value


def _ordered(table, rows, columns):
    rows = list(table.index if rows is None else rows)
    columns = list(table.columns if columns is None else columns)
    if set(rows) != set(table.index) or len(rows) != len(table.index):
        raise ValueError("row_order must contain every table index exactly once")
    if set(columns) != set(table.columns) or len(columns) != len(table.columns):
        raise ValueError("column_order must contain every table column exactly once")
    return table.loc[rows, columns]


def _limits(values, vmin, vmax):
    if np.isinf(values).any():
        raise ValueError("matrix values must be finite or missing (NaN), not infinite")
    finite = values[np.isfinite(values)]
    if not len(finite):
        raise ValueError("matrix must contain at least one finite value")
    low = float(finite.min()) if vmin is None else float(vmin)
    high = float(finite.max()) if vmax is None else float(vmax)
    if not np.isfinite(low) or not np.isfinite(high) or high < low:
        raise ValueError("vmin and vmax must be finite with vmax >= vmin")
    if high == low:
        high = 1.0 if high == 0 else high + abs(high) * .05
    return low, high


def _label(value, name):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")
    return _readable(value)


def _reject_hidden_clipping(values, low, high, allow_clipping):
    outside = np.isfinite(values) & ((values < low) | (values > high))
    if outside.any() and not allow_clipping:
        warnings.warn("the colour limits clip finite values; the colorbar's pointed end marks them "
                      "(allow_clipping=True silences this)", UserWarning, stacklevel=3)


def _extend(values, low, high):
    finite = values[np.isfinite(values)]
    return {(False, False): "neither", (True, False): "min", (False, True): "max", (True, True): "both"}[
        (bool((finite < low).any()), bool((finite > high).any()))]


def _clean_matrix_axis(ax, table, x=None, y=None):
    x = np.arange(len(table.columns)) if x is None else x
    y = np.arange(len(table.index)) if y is None else y
    ax.set(xticks=x, xticklabels=[str(label) for label in table.columns],
           yticks=y, yticklabels=[str(label) for label in table.index],
           xlim=(x[0] - .6, x[-1] + .6), ylim=(y[-1] + .5, y[0] - .5))
    ax._cellstyle_label_share = .33
    ax.tick_params(length=2, pad=2)
    plt.setp(ax.get_xticklabels(), rotation=45, ha="right", rotation_mode="anchor")
    ax.spines[["top", "right"]].set_visible(False)


def _blocks(groups, outer=None):
    """Cell centres with a gap between consecutive groups (wider between outer groups), and each group's (name, centre)."""
    if groups is None:
        return None, []
    groups = np.asarray(groups, dtype=object)
    step = groups[1:] != groups[:-1]
    if outer is not None:
        outer = np.asarray(outer, dtype=object)
        # Inner groups of one column each form one block: only the outer groups are set apart.
        single = len(set(zip(outer, groups))) == len(groups)
        step = (0 if single else .35) * step + .65 * (outer[1:] != outer[:-1])
    centres = np.arange(len(groups)) + .35 * np.r_[0, np.cumsum(step)] if outer is None else np.arange(len(groups)) + np.r_[0, np.cumsum(step)]
    keys = groups if outer is None else np.array([f"{a}\x00{b}" for a, b in zip(outer, groups)], dtype=object)
    return centres, [(str(key).split("\x00")[-1], centres[keys == key].mean()) for key in dict.fromkeys(keys)]


def _left_edge(ax):
    """The left edge of the row names and left tracks, measured when drawn, for brackets placed beyond them."""
    def edge(renderer):
        boxes = [ax.bbox, ax.yaxis.get_tightbbox(renderer)] + [child.get_window_extent(renderer) for child in ax.child_axes
                                                               if child.get_window_extent(renderer).x1 <= ax.bbox.x0 + 1]
        boxes += [text.get_window_extent(renderer) for text in ax.texts if getattr(text, "_cellstyle_row_label", False)]
        box = Bbox.union([box for box in boxes if box is not None])
        return Bbox.from_extents(box.x0 - 2 * ax.figure.dpi / 72, box.y0, box.x1, box.y1)
    return edge


def _bracket(ax, start, end, coords, arm):
    """A square bracket from start to end (both in coords) with arms of arm points."""
    ax.annotate("", start, xycoords=coords, xytext=end, textcoords=coords, annotation_clip=False,
                arrowprops=dict(arrowstyle="-", lw=.6, color="#000000", shrinkA=0, shrinkB=0,
                                connectionstyle=f"bar,armA={arm},armB={arm},fraction=0"))


def _arranged(values, groups, cluster):
    """Row order: grouped by split level (categorical order kept), hierarchically clustered within each group."""
    order = np.arange(len(values))
    if groups is not None:
        levels = groups.cat.categories if isinstance(groups.dtype, pd.CategoricalDtype) else pd.unique(groups)
        order = np.concatenate([np.flatnonzero((groups == level).to_numpy()) for level in levels])
    if cluster:
        from scipy.cluster.hierarchy import leaves_list, linkage
        keys = np.zeros(len(order), dtype=int) if groups is None else pd.factorize(groups.to_numpy()[order])[0]
        parts = []
        for key in pd.unique(keys):
            member = order[keys == key]
            parts.append(member[leaves_list(linkage(np.nan_to_num(values[member]), "average"))] if len(member) > 2 else member)
        order = np.concatenate(parts)
    return order


def _millimetres(ax, x, y):
    """A transform in millimetres from the point (x, y) given in axes fractions."""
    return Affine2D().scale(1 / 25.4) + ax.figure.dpi_scale_trans + ScaledTranslation(x, y, ax.transAxes)


def _tracks(ax, annotation, centres, side, colours, palette, size):
    """Draw annotation tracks beside the matrix; returns legend sections for the tracks that need one.

    Colour is rationed: yes/no tracks are black marks, numbers are grey bars, ordered categories one grey ramp;
    only unordered categories take hues, drawn from one palette shared by every track.
    """
    sections = []
    for index, name in enumerate(annotation.columns):
        values = annotation[name]
        offset = 1 + 2.5 * index
        if side == "top":
            track = ax.inset_axes([0, offset, 1, 2], transform=blended_transform_factory(ax.transAxes, _millimetres(ax, 0, 1)))
            track.set(xlim=ax.get_xlim(), ylim=(0, 1))
            # Named at the left end, in the same column as the row names.
            track.annotate(_readable(str(name)), (0, .5), xycoords="axes fraction", xytext=(-3, 0), textcoords="offset points",
                           ha="right", va="center", fontsize=size, annotation_clip=False)
        else:
            track = ax.inset_axes([-offset - 2, 0, 2, 1], transform=blended_transform_factory(_millimetres(ax, 0, 0), ax.transAxes))
            track.set(ylim=ax.get_ylim(), xlim=(0, 1))
            track.annotate(_readable(str(name)), (.5, 0), xycoords="axes fraction", xytext=(0, -3), textcoords="offset points",
                           ha="right", va="top", rotation=45, rotation_mode="anchor", fontsize=size, annotation_clip=False)
        track.axis("off")
        present = values.notna().to_numpy()
        if pd.api.types.is_bool_dtype(values):
            fill, heights = np.where(values.fillna(False).to_numpy(dtype=bool), "#000000", "none"), np.ones(len(values))
        elif pd.api.types.is_numeric_dtype(values):
            low, high = values.min(), values.max()
            heights = .15 + .85 * np.nan_to_num((values.to_numpy(dtype=float) - low) / ((high - low) or 1))
            fill = np.full(len(values), "#606060")
            track.texts[0].set_text(f"{_readable(str(name))} ({low:g}–{high:g})")
        else:
            ordered = isinstance(values.dtype, pd.CategoricalDtype) and values.cat.ordered
            levels = list(values.cat.categories) if isinstance(values.dtype, pd.CategoricalDtype) else sorted(pd.unique(values.dropna()), key=str)
            if ordered:
                shades = dict(zip(levels, plt.get_cmap("Greys")(np.linspace(.25, .9, len(levels)))))
            else:
                shades = {level: (palette or {}).get(level) or project().get("colors", {}).get(str(level)) or next(colours, None)
                          for level in levels}
                if None in shades.values():
                    raise ValueError("annotation tracks have more unordered categories than the eight shared colours; "
                                     "pass palette={level: colour}, or make a track ordered, numeric or the split")
            fill = np.array([to_hex(shades[value]) if value in shades else "none" for value in values], dtype=object)
            heights = np.ones(len(values))
            sections.append((_readable(str(name)), [(str(level), shades[level]) for level in levels]))
        for centre, colour, height, shown in zip(centres, fill, heights, present):
            if shown and colour != "none":
                box = (centre - .5, 0, 1, height) if side == "top" else (0, centre - .5, height, 1)
                track.add_patch(plt.Rectangle(box[:2], box[2], box[3], facecolor=colour, linewidth=0))
    return sections


def heatmap(
    matrix: pd.DataFrame,
    *,
    scale_label: str | None = None,
    row_order: Sequence | None = None,
    column_order: Sequence | None = None,
    col_annot: pd.DataFrame | None = None,
    row_annot: pd.DataFrame | None = None,
    split: str | Sequence[str] | None = None,
    row_split: str | None = None,
    cluster: bool | str = False,
    zscore: str | None = None,
    label_rows: Sequence | None = None,
    palette=None,
    ax=None,
    cmap: str | Colormap | None = None,
    vmin: float | None = None,
    vmax: float | None = None,
    scale: str | None = None,
    allow_clipping: bool = False,
    output=None,
    recipe=None,
):
    """Draw a matrix (rows x columns) as a heatmap, with annotation tracks that stay readable.

    Nonnegative values use a sequential blue scale from zero; values with both signs, and zscore="rows" or
    "columns", use a diverging scale centred on zero (z-scores are capped near the 98th percentile, shown by the
    colorbar's pointed ends). scale="marker" keeps the blue-black-yellow marker scale. Missing values are grey.

    col_annot / row_annot: tables indexed like the matrix columns / rows, one annotation per table column.
    split / row_split: the annotation that defines the main groups. It is drawn as gaps with the group name
    written once, instead of as a colour track with a legend: row groups in bold beside a bracket at the left.
    split=[outer, inner] nests two column groupings: the outer name in bold over a bracket, the inner names below it. Remaining tracks are named at their end; yes/no
    tracks are black marks, numbers grey bars, ordered categories a grey ramp, and only unordered categories
    take colours, from one shared palette (palette={level: colour} to choose them).
    cluster: True, "rows" or "columns" orders by average-linkage clustering, within each split group.
    label_rows: the rows to name, with leader lines; above 50 rows only these are named.
    """
    _validate_recipe(recipe, verify=False)
    table = _ordered(_table(matrix, "matrix"), row_order, column_order)
    values = table.to_numpy(dtype=float)
    if not np.isfinite(values).any():
        raise ValueError("matrix must contain at least one finite value")
    if zscore is not None:
        if zscore not in ("rows", "columns"):
            raise ValueError('zscore must be "rows" or "columns"')
        axis = 1 if zscore == "rows" else 0
        spread = np.nanstd(values, axis=axis, ddof=1, keepdims=True)
        values = (values - np.nanmean(values, axis=axis, keepdims=True)) / np.where(spread > 0, spread, 1)
        scale_label = scale_label or f"{'Row' if axis else 'Column'} z-score"
    scale = scale or ("positive" if zscore is None and not np.any(values[np.isfinite(values)] < 0) else "diverging")
    if scale not in {"positive", "marker", "diverging"}:
        raise ValueError("scale must be 'positive', 'diverging' or 'marker'")
    scale_label = _label("Value" if scale_label is None else scale_label, "scale_label")
    if scale == "positive" and np.any(np.isfinite(values) & (values < 0)):
        raise ValueError("positive scale requires nonnegative finite values; use scale='diverging' for centered scores")
    if scale != "positive":
        extent = float(np.abs(values[np.isfinite(values)]).max())
        if vmin is None and vmax is None:
            if zscore is not None:
                extent = min(extent, max(2., np.ceil(2 * np.nanpercentile(np.abs(values), 98)) / 2))
            vmin, vmax = (-extent, extent) if extent else (-1.0, 1.0)
        elif vmin is None or vmax is None or float(vmin) >= 0 or float(vmax) <= 0 or not np.isclose(abs(float(vmin)), abs(float(vmax))):
            raise ValueError("diverging scale limits must be symmetric around the meaningful zero midpoint")
    if scale == "positive" and vmin is None:
        vmin = 0
    low, high = _limits(values, vmin, vmax)
    if scale == "positive" and low < 0:
        raise ValueError("positive scale vmin must be nonnegative")
    finite = values[np.isfinite(values)]
    if zscore is None:
        _reject_hidden_clipping(values, low, high, allow_clipping)
    extend = _extend(finite, low, high)
    default = {"positive": positive_cmap(), "marker": marker_heatmap_cmap(), "diverging": DIVERGING}[scale]
    selected = (default if cmap is None else plt.get_cmap(cmap)).with_extremes(bad="#d9d9d9")

    annotations = {"top": None if col_annot is None else col_annot.loc[table.columns],
                   "left": None if row_annot is None else row_annot.loc[table.index]}
    groups, outer = {}, None
    if isinstance(split, (list, tuple)):
        if len(split) != 2 or col_annot is None or any(key not in col_annot for key in split):
            raise ValueError("split=[outer, inner] must name two columns of col_annot")
        if annotations["top"][list(split)].isna().any().any():
            raise ValueError(f"split {split!r} has missing values")
        levels = lambda key: list(col_annot[key].cat.categories) if isinstance(col_annot[key].dtype, pd.CategoricalDtype) else list(pd.unique(col_annot[key]))
        rank = {(a, b): i for i, (a, b) in enumerate((a, b) for a in levels(split[0]) for b in levels(split[1]))}
        pairs = list(zip(annotations["top"][split[0]], annotations["top"][split[1]]))
        if any(pair not in rank for pair in pairs):
            raise ValueError(f"split {split!r} has missing values")
        names = sorted(set(pairs), key=rank.get)
        annotations["top"] = annotations["top"].drop(columns=split[0]).assign(**{split[1]: pd.Categorical([f"{a}\x00{b}" for a, b in pairs],
                                                                                          [f"{a}\x00{b}" for a, b in names])})
        split, outer = split[1], True
    for side, key in (("top", split), ("left", row_split)):
        groups[side] = None
        if key is not None:
            if annotations[side] is None or key not in annotations[side]:
                raise ValueError(f"split {key!r} must be a column of {'col_annot' if side == 'top' else 'row_annot'}")
            groups[side] = annotations[side][key]
            if groups[side].isna().any():
                raise ValueError(f"split {key!r} has missing values")
            annotations[side] = annotations[side].drop(columns=key)
    if cluster not in (False, True, "rows", "columns"):
        raise ValueError('cluster must be True, False, "rows" or "columns"')
    rows = _arranged(values, groups["left"], cluster in (True, "rows"))
    columns = _arranged(values.T, groups["top"], cluster in (True, "columns"))
    values, table = values[np.ix_(rows, columns)], table.iloc[rows, columns]
    for side, order in (("top", columns), ("left", rows)):
        annotations[side] = None if annotations[side] is None else annotations[side].iloc[order]
        groups[side] = None if groups[side] is None else groups[side].iloc[order]
    inner = None if groups["top"] is None else groups["top"].astype(str).to_numpy()
    if outer:
        outer = np.array([key.split("\x00")[0] for key in inner], dtype=object)
        inner = np.array([key.split("\x00")[1] for key in inner], dtype=object)
    x, column_titles = _blocks(inner, outer)
    y, row_titles = _blocks(None if groups["left"] is None else groups["left"].to_numpy())
    x = np.arange(values.shape[1], dtype=float) if x is None else x
    y = np.arange(values.shape[0], dtype=float) if y is None else y
    marked = label_rows is not None or len(y) > 50
    tracks = {side: 0 if annotation is None else annotation.shape[1] for side, annotation in annotations.items()}

    destination = _destination(output)
    owned = ax is None
    cell = (min(6, 125 / len(x)), min(5, (90 if marked else 140) / len(y)))
    if outer is not None and len(column_titles) == len(x):
        # One column per inner group: each column is as wide as its name; each outer block as wide as its bold name.
        letter = .55 * .3528 * (BASE_SIZE + 1.5)
        widths = [letter * len(str(name)) / (outer == name).sum() for name in dict.fromkeys(outer)]
        cell = (max(6, 2 + letter * max(len(str(name)) for name, _ in column_titles), *widths), cell[1])
    with theme_context("manuscript") if owned else nullcontext():
        if owned:
            ax = plt.figure(layout="constrained").add_subplot()
        row_edges = np.flatnonzero(np.diff(y) > 1.01) + 1
        column_edges = np.flatnonzero(np.diff(x) > 1.01) + 1
        for row_block in np.split(np.arange(len(y)), row_edges):
            for column_block in np.split(np.arange(len(x)), column_edges):
                image = ax.imshow(np.ma.masked_invalid(values[np.ix_(row_block, column_block)]), aspect="auto",
                                  cmap=selected, vmin=low, vmax=high, interpolation="nearest",
                                  extent=(x[column_block[0]] - .5, x[column_block[-1]] + .5,
                                          y[row_block[-1]] + .5, y[row_block[0]] - .5))
                left, right, top, bottom = x[column_block[0]] - .5, x[column_block[-1]] + .5, y[row_block[0]] - .5, y[row_block[-1]] + .5
                if len(x) <= 60 and len(y) <= 60:
                    ax.vlines(x[column_block[1:]] - .5, top, bottom, color="#FFFFFF", lw=.4)
                    ax.hlines(y[row_block[1:]] - .5, left, right, color="#FFFFFF", lw=.4)
                ax.add_patch(plt.Rectangle((left, top), right - left, bottom - top, fill=False, lw=.5, edgecolor="#404040"))
        _clean_matrix_axis(ax, table, x, y)
        ax.spines[["left", "bottom"]].set_visible(False)
        size = roles(ax.figure)["legend.fontsize"]
        if len(x) > 50:
            ax.set_xticks([])
        if marked:
            ax.set_yticks([])
            names = [str(name) for name in table.index]
            targets = np.array(sorted(y[names.index(str(name))] for name in ([] if label_rows is None else label_rows)))
            if len(targets):
                height = cell[1] if owned else ax.get_window_extent().height / ax.figure.dpi * 25.4 / len(y)
                gap = 1.2 * size * 25.4 / 72 / height
                placed = targets.copy()
                for i in range(1, len(placed)):
                    placed[i] = max(placed[i], placed[i - 1] + gap)
                placed -= max(0, placed[-1] - y[-1])
                for i in range(len(placed) - 2, -1, -1):
                    placed[i] = min(placed[i], placed[i + 1] - gap)
                # x in millimetres from the matrix's left edge, y in rows.
                beside = blended_transform_factory(_millimetres(ax, 0, 0), ax.transData)
                start = -(2.5 * tracks["left"] + 1) if tracks["left"] else 0
                for target, position in zip(targets, placed):
                    ax.plot([start - 3.5, start - 1.2, start - .3], [position, position, target], lw=.3, color="#606060",
                            clip_on=False, transform=beside)
                    ax.text(start - 4, position, names[int(np.flatnonzero(y == target)[0])], ha="right", va="center",
                            fontsize=size, fontstyle="italic", transform=beside)._cellstyle_row_label = True
        if tracks["left"]:
            ax.tick_params(axis="y", pad=4 + (2.5 * tracks["left"] + 1) * 72 / 25.4)
        colours = iter(EDITORIAL_VIVID)
        sections = []
        for side, centres in (("top", x), ("left", y)):
            if annotations[side] is not None:
                sections += _tracks(ax, annotations[side], centres, side, colours, palette, size)
        lift = (2.5 * tracks["top"] + 2) * 72 / 25.4
        above = blended_transform_factory(ax.transData, _millimetres(ax, 0, 1))
        for name, centre in column_titles:
            ax.annotate(str(name), (centre, 1), xycoords=ax.get_xaxis_transform(), xytext=(0, lift),
                        textcoords="offset points", ha="center", va="bottom", fontsize=size + .5, annotation_clip=False)
        if outer is not None:
            if len(column_titles) == len(x):
                ax.set_xticks([])  # one column per inner group: its name above says it
            height = lift / 72 * 25.4 + 1.6 * (size + .5) * 25.4 / 72
            for name in dict.fromkeys(outer):
                span = x[outer == name]
                _bracket(ax, (span[0] - .45, height + .6), (span[-1] + .45, height + .6), above, -3)
                ax.annotate(str(name), ((span[0] + span[-1]) / 2, height + 1.2), xycoords=above, ha="center", va="bottom",
                            fontsize=size + 1.5, fontweight="bold", annotation_clip=False)
        edge = _left_edge(ax)
        for name, centre in row_titles:
            span = y[groups["left"].astype(str).to_numpy() == name]
            _bracket(ax, (0, span[0] - .4), (0, span[-1] + .4), (edge, "data"), 3)
            ax.annotate(str(name), (0, centre), xycoords=(edge, "data"), xytext=(-6, 0), textcoords="offset points",
                        ha="right", va="center", fontsize=size + 1.5, fontweight="bold", annotation_clip=False)
        ax._cellstyle_tracks = tracks["top"] + tracks["left"]
        beyond = 2
        colourbar = colorbar(image, ax, scale_label, extend=extend, offset=beyond)
        if np.isnan(values).any():
            colourbar.ax.text(0, -.04, "Gray cells: missing", transform=colourbar.ax.transAxes,
                              va="top", fontsize=size)
        if sections:
            handles = []
            for name, levels in sections:
                handles.append(Patch(facecolor="none", edgecolor="none", label=name))
                handles += [Patch(facecolor=colour, edgecolor="none", label=level) for level, colour in levels]
            ax.legend(handles=handles, loc="upper left", bbox_to_anchor=(beyond, -27), bbox_transform=_millimetres(ax, 1, 1),
                      frameon=False, fontsize=size, handlelength=.8, handleheight=.8, handletextpad=.4, labelspacing=.3,
                      borderaxespad=0, borderpad=0)
            ax.get_legend()._cellstyle_final = True  # keys already match the tracks, explicit palette included
    if owned:
        style_plot(ax, size_mm=(max(60, 50 + cell[0] * len(x) + 2.5 * tracks["left"]),
                                max(45, 22 + cell[1] * len(y) + 2.5 * tracks["top"] + (4 if column_titles else 0) + (8 if outer is not None else 0))),
                   output=destination, recipe=recipe)
    elif destination is not None:
        _save_figure(ax.figure, destination, recipe=recipe)
    return ax
