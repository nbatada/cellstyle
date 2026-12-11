"""Native Matplotlib marker-summary and matrix plots.

These functions only render supplied summaries.  They do not aggregate AnnData,
select markers, infer identity, or choose an expression transformation.
"""
from __future__ import annotations

from contextlib import nullcontext
import textwrap
from collections.abc import Sequence
import warnings

import matplotlib.pyplot as plt
from matplotlib.colors import Colormap, to_hex
from matplotlib.patches import Patch
from matplotlib.transforms import Affine2D, ScaledTranslation, blended_transform_factory
import numpy as np
import pandas as pd

from .colors import EDITORIAL_VIVID, dot_cmap, marker_heatmap_cmap, positive_cmap
from .figure import colorbar
from .provenance import _validate_recipe
from .styling import _destination, _readable, _save_figure, style_plot
from .project import project
from .theme import roles, theme_context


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


def _summarise(adata, markers, groupby, layer):
    """Mean expression and fraction of expressing cells per group, from an AnnData and its marker genes."""
    if markers is None or groupby is None:
        raise ValueError("dotplot(adata, markers, groupby=...) needs the marker genes and the obs column of groups")
    groups = None
    if isinstance(markers, dict):
        groups = np.array([name for name, genes in markers.items() for _ in genes], dtype=object)
        markers = [gene for genes in markers.values() for gene in genes]
    # Like Scanpy, read adata.raw (unscaled expression) when it exists and no layer is named.
    cells = (adata.raw if layer is None and adata.raw is not None else adata)[:, list(markers)]
    values = cells.X if layer is None else cells.layers[layer]
    values = pd.DataFrame(values.toarray() if hasattr(values, "toarray") else np.asarray(values), columns=list(markers))
    by = adata.obs[groupby].to_numpy()
    positive = (values > 0).where(values.notna())
    return values.groupby(by, observed=True).mean(), positive.groupby(by, observed=True).mean(), groups


def dotplot(
    mean_expression,
    fraction_positive=None,
    *,
    groupby: str | None = None,
    layer: str | None = None,
    colour_label: str = "Mean expression",
    size_label: str = "Fraction of cells",
    row_order: Sequence | None = None,
    column_order: Sequence | None = None,
    ax=None,
    cmap: str | Colormap | None = None,
    vmin: float = 0,
    vmax: float | None = None,
    max_area: float = 55,
    size_guide_unit: str = "fraction",
    allow_clipping: bool = False,
    output=None,
    recipe=None,
):
    """Marker dot plot: colour is mean expression, dot area the fraction of expressing cells.

    cs.pl.dotplot(adata, markers, groupby="cell_type") summarises an AnnData here; markers given as
    {"T cell": ["CD3E", ...], ...} are drawn as named gene groups with a gap between them. Or supply the two
    summary tables (groups x genes) yourself.

    ``colour_label`` and ``size_label`` are required because CellStyle cannot
    infer a transform, cutoff, or biological meaning from summary tables.
    Finite zero is retained as zero area/intensity; an unavailable cell is shown
    as a gray x so it is not silently confused with zero.
    """
    _validate_recipe(recipe, verify=False)
    gene_groups = None
    if hasattr(mean_expression, "obs"):
        mean_expression, fraction_positive, gene_groups = _summarise(mean_expression, fraction_positive, groupby, layer)
    colour_label = _label(colour_label, "colour_label")
    size_label = _label(size_label, "size_label")
    if size_guide_unit not in {"percent", "fraction"}:
        raise ValueError("size_guide_unit must be 'percent' or 'fraction'")
    means = _ordered(_table(mean_expression, "mean_expression"), row_order, column_order)
    if gene_groups is not None:
        gene_groups = pd.Series(gene_groups, index=mean_expression.columns).loc[means.columns].to_numpy()
    fractions = _ordered(_table(fraction_positive, "fraction_positive"), row_order, column_order)
    if not means.index.equals(fractions.index) or not means.columns.equals(fractions.columns):
        raise ValueError("mean_expression and fraction_positive must have identical labels")
    fraction_values = fractions.to_numpy(dtype=float)
    if np.isinf(fraction_values).any():
        raise ValueError("fraction_positive values must be finite or missing (NaN), not infinite")
    if np.any(np.isfinite(fraction_values) & ((fraction_values < 0) | (fraction_values > 1))):
        raise ValueError("finite fraction_positive values must be between 0 and 1")
    if not np.isfinite(max_area) or max_area <= 0:
        raise ValueError("max_area must be a positive finite number")
    values = means.to_numpy(dtype=float)
    if np.any(np.isfinite(values) & (values < 0)):
        raise ValueError("mean_expression must be nonnegative for the sequential positive scale")
    low, high = _limits(values, vmin, vmax)
    if low < 0:
        raise ValueError("vmin must be nonnegative for the sequential positive scale")
    _reject_hidden_clipping(values, low, high, allow_clipping)
    destination = _destination(output)
    owned = ax is None
    with theme_context("manuscript") if owned else nullcontext():
        if owned:
            ax = plt.figure(layout="constrained").add_subplot()
        row, col = np.indices(means.shape)
        x, titles = _blocks(gene_groups)
        if x is not None:
            col = x[col]
        valid = np.isfinite(values) & np.isfinite(fraction_values)
        dots = ax.scatter(col[valid], row[valid], s=max_area * fraction_values[valid], c=values[valid],
                          cmap=dot_cmap() if cmap is None else cmap, vmin=low, vmax=high,
                          edgecolor="none", linewidth=0)
        missing = ~valid
        if missing.any():
            ax.scatter(col[missing], row[missing], marker="x", s=18, c="#8c8c8c", linewidth=0.8,
                       label="missing")
        _clean_matrix_axis(ax, means, x)
        for name, centre in titles:
            members = x[gene_groups == name]
            ax.plot([members[0] - .3, members[-1] + .3], [1.015, 1.015], transform=ax.get_xaxis_transform(), color="#000000",
                    lw=.5, clip_on=False)
            ax.annotate(str(name), (centre, 1.015), xycoords=ax.get_xaxis_transform(), xytext=(0, 2), textcoords="offset points",
                        ha="center", va="bottom", fontsize=roles(ax.figure)["legend.fontsize"], annotation_clip=False)
        colorbar(dots, ax, colour_label, extend=_extend(values, low, high))
        handles = [plt.Line2D([], [], marker="o", linestyle="", color="#000000", markeredgewidth=0,
                              markersize=np.sqrt(max_area * value),
                              label=f"{value:.0%}" if size_guide_unit == "percent" else f"{value:g}")
                   for value in (.25, .5, .75, 1.)]
        if missing.any():
            handles.append(plt.Line2D([], [], marker="x", linestyle="", color="#8c8c8c", label="Missing"))
        ax.legend(handles=handles, title=textwrap.fill(size_label, 14, break_long_words=False), alignment="left",
                  loc="upper left", bbox_to_anchor=(1, .55), frameon=False, fontsize=roles(ax.figure)["legend.fontsize"], title_fontsize=roles(ax.figure)["legend.fontsize"],
                  handletextpad=.3, labelspacing=.6, borderaxespad=0)
    if owned:
        style_plot(ax, size_mm=(max(95, 55 + 6 * len(means.columns)), max(60, 24 + 5 * len(means.index))),
                 output=destination, recipe=recipe)
    elif destination is not None:
        _save_figure(ax.figure, destination, recipe=recipe)
    return ax


def _blocks(groups):
    """Cell centres with a gap between consecutive groups, and each group's (name, centre)."""
    if groups is None:
        return None, []
    groups = np.asarray(groups, dtype=object)
    centres = np.arange(len(groups)) + .35 * np.r_[0, np.cumsum(groups[1:] != groups[:-1])]
    names = list(dict.fromkeys(groups))
    return centres, [(name, centres[groups == name].mean()) for name in names]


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
    split: str | None = None,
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
    written once, instead of as a colour track with a legend. Remaining tracks are named at their end; yes/no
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
    default = {"positive": positive_cmap(), "marker": marker_heatmap_cmap(), "diverging": plt.get_cmap("RdBu_r")}[scale]
    selected = (default if cmap is None else plt.get_cmap(cmap)).with_extremes(bad="#d9d9d9")

    annotations = {"top": None if col_annot is None else col_annot.loc[table.columns],
                   "left": None if row_annot is None else row_annot.loc[table.index]}
    groups = {}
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
    x, column_titles = _blocks(None if groups["top"] is None else groups["top"].to_numpy())
    y, row_titles = _blocks(None if groups["left"] is None else groups["left"].to_numpy())
    x = np.arange(values.shape[1], dtype=float) if x is None else x
    y = np.arange(values.shape[0], dtype=float) if y is None else y
    marked = label_rows is not None or len(y) > 50
    tracks = {side: 0 if annotation is None else annotation.shape[1] for side, annotation in annotations.items()}

    destination = _destination(output)
    owned = ax is None
    cell = (min(6, 125 / len(x)), min(5, (90 if marked else 140) / len(y)))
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
                            fontsize=size, fontstyle="italic", transform=beside)
        if tracks["left"]:
            ax.tick_params(axis="y", pad=4 + (2.5 * tracks["left"] + 1) * 72 / 25.4)
        colours = iter(EDITORIAL_VIVID)
        sections = []
        for side, centres in (("top", x), ("left", y)):
            if annotations[side] is not None:
                sections += _tracks(ax, annotations[side], centres, side, colours, palette, size)
        for name, centre in column_titles:
            ax.annotate(str(name), (centre, 1), xycoords=ax.get_xaxis_transform(), xytext=(0, (2.5 * tracks["top"] + 2) * 72 / 25.4),
                        textcoords="offset points", ha="center", va="bottom", fontsize=size + .5, annotation_clip=False)
        for name, centre in row_titles:
            ax.annotate(str(name), (1, centre), xycoords=ax.get_yaxis_transform(), xytext=(3, 0), textcoords="offset points",
                        ha="center", va="center", rotation=270, fontsize=size + .5, annotation_clip=False)
        ax._cellstyle_tracks = tracks["top"] + tracks["left"]
        # Row group names sit at the matrix's right edge, so the colorbar and legend start beyond them.
        beyond = 6 if row_titles else 2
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
                                max(45, 22 + cell[1] * len(y) + 2.5 * tracks["top"] + (4 if column_titles else 0))),
                   output=destination, recipe=recipe)
    elif destination is not None:
        _save_figure(ax.figure, destination, recipe=recipe)
    return ax
