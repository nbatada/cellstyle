"""Common single-cell and differential-expression figures: feature embeddings, volcano plots, composition bars."""
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.lines import Line2D

from .colors import context_color, editorial_vivid
from .embedding import _clean_embedding_axis, _embedding_coordinates
from .figure import colorbar, figure
from .labels import repel_labels
from .plots import _category_order
from .styling import _destination, _readable, _save_figure, style_plot

# Light grey (no signal, still visible on white) to dark blue: lightness falls monotonically.
FEATURE_CMAP = LinearSegmentedColormap.from_list("cellstyle_feature", [context_color(), "#6BAED6", "#08306B"])


def _finish(ax, owned, destination):
    if owned:
        style_plot(ax.figure, output=destination)
    elif destination is not None:
        _save_figure(ax.figure, destination)
    return ax


def feature(adata, gene, *, basis="umap", layer=None, label="Expression", vmax=None, ax=None, output=None):
    """Colour an embedding by one gene (or obs column), highest values drawn on top.

    The gene symbol is the italic title; label names the measurement on the colorbar.
    vmax caps the colour scale (e.g. a percentile you report); values above it share the top colour, marked by the colorbar's pointed end.
    """
    destination = _destination(output)
    coordinates = _embedding_coordinates(adata, basis)[:, :2]
    cells = adata[:, gene] if gene in adata.var_names else None
    column = adata.obs[gene] if cells is None else cells.X if layer is None else cells.layers[layer]
    values = np.asarray(column.toarray() if hasattr(column, "toarray") else column, dtype=float).ravel()
    if not np.isfinite(values).all():
        raise ValueError(f"{gene} has missing or infinite values")
    owned = ax is None
    if owned:
        _, ax = figure((60, 55))
    order = np.argsort(values, kind="stable")
    low = min(values.min(), 0)
    top = vmax if vmax is not None else values.max() if values.max() > low else low + 1
    points = ax.scatter(*coordinates[order].T, c=values[order], cmap=FEATURE_CMAP, vmin=low,
                        vmax=top, s=min(4, 6000 / len(values)), linewidths=0, rasterized=True)
    ax.set_aspect("equal", "box")
    _clean_embedding_axis(ax)
    ax.set_title(_readable(gene) if cells is None else gene, fontstyle="normal" if cells is None else "italic")
    colorbar(points, ax, label, extend="max" if vmax is not None and values.max() > vmax else "neither")
    return _finish(ax, owned, destination)


def volcano(table, lfc, p, *, lfc_threshold=1, alpha=.05, label=10, ax=None, output=None):
    """Log fold change against -log10 P, one point per gene (table index).

    Genes with P < alpha and |lfc| >= lfc_threshold are coloured; pass adjusted P as p.
    label: the n most significant coloured genes, or a list of genes to name.
    P = 0 (below floating-point range) is drawn as a triangle at the smallest non-zero P.
    """
    destination = _destination(output)
    x = table[lfc].to_numpy(dtype=float)
    pvalues = table[p].to_numpy(dtype=float)
    if not (np.isfinite(x).all() and np.isfinite(pvalues).all()) or ((pvalues < 0) | (pvalues > 1)).any():
        raise ValueError(f"{lfc} must be finite and {p} must lie in [0, 1]")
    zero = pvalues == 0
    if zero.all():
        raise ValueError(f"every {p} is 0; supply P values within floating-point range")
    y = -np.log10(np.where(zero, pvalues[~zero].min(), pvalues))
    up = (pvalues < alpha) & (x >= lfc_threshold)
    down = (pvalues < alpha) & (x <= -lfc_threshold)
    owned = ax is None
    if owned:
        _, ax = figure((75, 65))
    groups = [(~(up | down), context_color(), "Not significant"),
              (down, "#0072B2", f"Down ({down.sum()})"), (up, "#D55E00", f"Up ({up.sum()})")]
    for mask, color, name in groups:
        for marker, part in (("o", mask & ~zero), ("^", mask & zero)):
            ax.scatter(x[part], y[part], s=6, marker=marker, color=color, linewidths=0, rasterized=True)
    for value in (-lfc_threshold, lfc_threshold):
        ax.axvline(value, color="#909090", lw=.5, ls=(0, (3, 2)), zorder=0)
    ax.axhline(-np.log10(alpha), color="#909090", lw=.5, ls=(0, (3, 2)), zorder=0)
    handles = [Line2D([], [], ls="", marker="o", ms=3, color=color, label=name) for _, color, name in groups[::-1]]
    if zero.any():
        handles.append(Line2D([], [], ls="", marker="^", ms=3, color="#606060", label=f"{_readable(p)} = 0"))
    ax.legend(handles=handles, loc="upper left")
    ax.set(xlabel=lfc, ylabel=f"−log$_{{10}}$ {_readable(p)}")
    names = table.index.astype(str)
    chosen = np.flatnonzero(up | down)[np.argsort(pvalues[up | down], kind="stable")][:label] \
        if isinstance(label, int) else np.flatnonzero(names.isin([str(name) for name in label]))
    if len(chosen):
        texts = [ax.text(x[i], y[i], names[i], fontsize=5.5, fontstyle="italic", color="#202020") for i in chosen]
        repel_labels(texts, ax)
    return _finish(ax, owned, destination)


def proportions(data, sample, group, *, order=None, group_order=None, palette=None, ax=None, output=None):
    """Stacked bars: the percentage of cells in each group, one bar per sample, n cells above each bar.

    data has one row per cell (e.g. adata.obs). The legend lists groups top to bottom as stacked.
    """
    destination = _destination(output)
    if data[[sample, group]].isna().any().any():
        raise ValueError(f"{sample} and {group} must not have missing values")
    samples = _category_order(data.astype({sample: "category"}), sample, order)
    groups = _category_order(data.astype({group: "category"}), group, group_order)
    counts = pd.crosstab(data[sample], data[group]).reindex(index=samples, columns=groups, fill_value=0)
    counts = counts.loc[counts.sum(axis=1) > 0]
    colors = palette or dict(zip(groups, editorial_vivid(len(groups))))
    owned = ax is None
    if owned:
        _, ax = figure((max(45, 20 + 9 * len(counts)), 60))
    percent = 100 * counts.div(counts.sum(axis=1), axis=0)
    positions = np.arange(len(counts))
    bottom = np.zeros(len(counts))
    for name in groups:
        ax.bar(positions, percent[name], bottom=bottom, width=.8, color=colors[name], label=str(name), linewidth=0)
        bottom += percent[name].to_numpy()
    for position, total in zip(positions, counts.sum(axis=1)):
        ax.text(position, 101, f"{total:,}", ha="center", va="bottom", fontsize=5, color="#404040")
    ax.set_xticks(positions, counts.index.astype(str))
    ax.set(xlim=(-.6, len(counts) - .4), ylim=(0, 100), ylabel="Cells (%)", xlabel=sample)
    ax.spines["bottom"].set_visible(False)
    ax.tick_params(axis="x", length=0)
    handles, labels = ax.get_legend_handles_labels()
    ax.legend(handles[::-1], labels[::-1], title=group, loc="upper left", bbox_to_anchor=(1.01, 1))
    return _finish(ax, owned, destination)
