"""Common single-cell and differential-expression figures: volcano plots, composition bars, PCA and enrichment."""
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.lines import Line2D

from .colors import context_color, dot_cmap, editorial_vivid
from .figure import _palette, colorbar, figure
from .labels import margin_labels, repel_labels
from .plots import _category_order
from .theme import roles
from .styling import _destination, _readable, _save_figure, style_plot
from .project import keeps_palette

# Light grey (no signal, still visible on white) to dark blue: lightness falls monotonically.
FEATURE_CMAP = LinearSegmentedColormap.from_list("cellstyle_feature", [context_color(), "#6BAED6", "#08306B"])


def _finish(ax, owned, destination):
    if owned:
        style_plot(ax.figure, output=destination)
    elif destination is not None:
        _save_figure(ax.figure, destination)
    return ax


def _cell_values(adata, gene, layer=None):
    """Per-cell values of a gene (from X or layer) or an obs column, and whether it was a gene."""
    measured = hasattr(adata, "var_names") and gene in adata.var_names
    column = (adata[:, gene].X if layer is None else adata[:, gene].layers[layer]) if measured else getattr(adata, "obs", adata)[gene]
    values = np.asarray(column.toarray() if hasattr(column, "toarray") else column, dtype=float).ravel()
    if not np.isfinite(values).all():
        raise ValueError(f"{gene} has missing or infinite values")
    return values, measured


def volcano(table, lfc, p, *, lfc_threshold=1, alpha=.05, label=10, margin=False, ax=None, output=None):
    """Log fold change against -log10 P, one point per gene (table index).

    Genes with P < alpha and |lfc| >= lfc_threshold are coloured; pass adjusted P as p.
    label: the n most significant coloured genes, or a list of genes to name.
    margin=True lists the labels in two columns beside the data instead: down-regulated genes on the left and
    up-regulated on the right, most significant first, each joined to its point by a thin leader. label then
    counts per side (at most 15, fewer if the panel is short); cs.label_map(ax.figure) returns both lists in order.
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
        _, ax = figure((110 if margin else 75, 65))
    groups = [(~(up | down), context_color(), "Not significant"),
              (down, "#0072B2", f"Down ({down.sum()})"), (up, "#D55E00", f"Up ({up.sum()})")]
    for mask, color, name in groups:
        for marker, part in (("o", mask & ~zero), ("^", mask & zero)):
            ax.scatter(x[part], y[part], s=6, marker=marker, color=color, linewidths=0, rasterized=True)
    for value in (-lfc_threshold, lfc_threshold):
        ax.axvline(value, color="#909090", lw=.5, ls=(0, (3, 2)), zorder=0)
    rule = ax.axhline(-np.log10(alpha), color="#909090", lw=.5, ls=(0, (3, 2)), zorder=0)
    handles = [Line2D([], [], ls="", marker="o", ms=3, color=color, label=name) for _, color, name in groups[::-1]]
    if zero.any():
        handles.append(Line2D([], [], ls="", marker="^", ms=3, color="#606060", label=f"{_readable(p)} = 0"))
    ax.legend(handles=handles, loc="upper left", bbox_to_anchor=(1.01, 1), borderaxespad=0)  # beside the data: gene labels need the corners
    ax.set(xlabel=lfc, ylabel=f"−log$_{{10}}$ {_readable(p)}")
    names = table.index.astype(str)
    ranked = np.argsort(pvalues, kind="stable")
    listed = np.isin(names, [str(name) for name in label]) if not isinstance(label, int) else None
    if margin:
        sides = {side: [(names[i], x[i], y[i]) for i in ranked if (mask[i] if listed is None else listed[i] and sign * x[i] > 0)]
                 for side, mask, sign in (("down", down, -1), ("up", up, 1))}
        pad = .04 * np.ptp(x)
        margin_labels(ax, {side: genes[:label] if listed is None else genes for side, genes in sides.items()}, (x.min() - pad, x.max() + pad), rule)
        return _finish(ax, owned, destination)
    chosen = ranked[(up | down)[ranked]][:label] if listed is None else np.flatnonzero(listed)
    if len(chosen):
        texts = [ax.text(x[i], y[i], names[i], fontsize=roles(ax.figure)["annotation"], fontstyle="italic", color="#000000") for i in chosen]
        repel_labels(texts, ax)
    return _finish(ax, owned, destination)


@keeps_palette
def proportions(data, sample, group, *, order=None, group_order=None, palette=None, split=None, ylabel="Cells (%)",
                fraction=False, ax=None, output=None):
    """Stacked bars: the percentage of cells in each group, one bar per sample, n cells above each bar.

    data has one row per cell (e.g. adata.obs). The legend lists groups in one row above the bars when it fits,
    else top to bottom as stacked beside them. split: a column constant within each sample (response, arm) that
    divides the samples, each part named above its bars with its number of samples. ylabel names what the cells
    are ("Fraction of γδ T cells"); fraction=True draws 0-1 instead of percent. Above 40 samples the bars touch
    and are not named one by one, since 40 names or counts cannot be read.
    """
    destination = _destination(output)
    columns = [sample, group] + ([split] if split is not None else [])
    if data[columns].isna().any().any():
        raise ValueError(f"{', '.join(columns)} must not have missing values")
    samples = _category_order(data.astype({sample: "category"}), sample, order)
    groups = _category_order(data.astype({group: "category"}), group, group_order)
    counts = pd.crosstab(data[sample], data[group]).reindex(index=samples, columns=groups, fill_value=0)
    counts = counts.loc[counts.sum(axis=1) > 0]
    parts = None
    if split is not None:
        per_sample = data.groupby(sample, observed=True)[split].nunique()
        if (per_sample > 1).any():
            raise ValueError(f"{split} must be constant within each {sample}")
        parts = data.drop_duplicates(sample).set_index(sample)[split].reindex(counts.index)
        levels = _category_order(data, split, None)
        counts = counts.loc[sorted(counts.index, key=lambda name: (levels.index(parts[name]), list(counts.index).index(name)))]
        parts = parts.reindex(counts.index)
    colors = palette or _palette(groups, None)
    owned = ax is None
    many = len(counts) > 40
    if owned:
        _, ax = figure((min(183, max(45, 20 + (1 if many else 9) * len(counts))), 60))
    scale = 1 if fraction else 100
    share = scale * counts.div(counts.sum(axis=1), axis=0)
    positions = np.arange(len(counts))
    bottom = np.zeros(len(counts))
    for name in groups:
        ax.bar(positions, share[name], bottom=bottom, width=1 if many else .8, color=colors[name], label=str(name),
               linewidth=0)
        bottom += share[name].to_numpy()
    size = roles(ax.figure)["annotation"]
    if not many:
        for position, total in zip(positions, counts.sum(axis=1)):
            ax.text(position, 1.01 * scale, f"{total:,}", ha="center", va="bottom", fontsize=size, color="#000000")
        ax.set_xticks(positions, counts.index.astype(str))
    else:
        ax.set_xticks([])
    ax.set(xlim=(-.6 if not many else -.5, len(counts) - (.4 if not many else .5)), ylim=(0, scale), ylabel=ylabel,
           xlabel=sample)
    ax.spines["bottom"].set_visible(False)
    ax.tick_params(axis="x", length=0)
    if parts is not None:
        edges = np.flatnonzero(parts.to_numpy()[1:] != parts.to_numpy()[:-1]) + .5
        for edge in edges:
            ax.axvline(edge, color="#000000", linewidth=.8)
        bounds = np.r_[-.5, edges, len(counts) - .5]
        for (left, right), name in zip(zip(bounds, bounds[1:]), pd.unique(parts)):
            ax.text((left + right) / 2, 1.01 * scale + (0 if many else .06 * scale), f"{name}, n = {right - left:.0f}",
                    ha="center", va="bottom", fontsize=size, color="#000000")
    handles, labels = ax.get_legend_handles_labels()
    # One row above the bars when every key fits across the panel: compact, and in the order the eye reads.
    from matplotlib.font_manager import FontProperties
    renderer = ax.figure.canvas.get_renderer()
    legend_size = roles(ax.figure)["legend.fontsize"]
    text_width = sum(renderer.get_text_width_height_descent(label, FontProperties(size=legend_size), ismath=False)[0]
                     for label in labels)
    keys = renderer.points_to_pixels(legend_size) * 2.2 * len(labels)
    if text_width + keys < ax.bbox.width:
        ax.legend(handles, labels, loc="lower left", bbox_to_anchor=(0, 1.08 if parts is not None else 1.02),
                  ncol=len(labels), frameon=False, handlelength=.8, handletextpad=.3, columnspacing=.8,
                  borderaxespad=0)
    else:
        ax.legend(handles[::-1], labels[::-1], title=group, loc="upper left", bbox_to_anchor=(1.01, 1))
    return _finish(ax, owned, destination)


_MARKERS = ["o", "s", "^", "D", "v", "P"]


def pca(data, *, meta=None, color=None, shape=None, label=None, components=(1, 2), scale=False, top=None,
        ellipse=False, ax=None, output=None):
    """Samples on two principal components, each axis labelled with its share of variance.

    data: a samples x features DataFrame (rows are samples; centred here, and scaled to unit variance with
    scale=True; top keeps the n most variable features), or an AnnData holding sc.pp.pca results.
    color, shape: columns of meta (adata.obs) for condition and batch. label: True names every sample; by
    default samples are named when there are at most 20. ellipse: 95% normal ellipses for groups of five or more.
    Axes share one scale, so distances on the page are distances in the data. Scores, variance ratios and
    loadings are kept as ax.cellstyle_pca.
    """
    destination = _destination(output)
    first, second = (component - 1 for component in components)
    if hasattr(data, "obsm"):
        scores, ratio = np.asarray(data.obsm["X_pca"]), np.asarray(data.uns["pca"]["variance_ratio"])
        names, meta, loadings = data.obs_names, data.obs, None
        described = f"PCA of {data.n_obs:,} observations as stored in the AnnData object."
    else:
        values = data.to_numpy(dtype=float)
        if not np.isfinite(values).all():
            raise ValueError("data has missing or infinite values; impute or drop those features before PCA")
        spread = values.var(axis=0)
        varied = np.count_nonzero(spread)
        keep = np.argsort(spread)[::-1][:varied if top is None else min(top, varied)]
        centred = values[:, keep] - values[:, keep].mean(axis=0)
        if scale:
            centred = centred / centred.std(axis=0, ddof=1)
        u, s, vt = np.linalg.svd(centred, full_matrices=False)
        scores, ratio, names = u * s, s ** 2 / np.sum(s ** 2), data.index
        loadings = pd.DataFrame(vt.T, index=data.columns[keep], columns=[f"PC{i + 1}" for i in range(len(s))])
        described = (f"PCA of {len(data)} samples on {len(keep):,} features"
                     f"{' (the most variable)' if top is not None else ''}"
                     f"{f' ({values.shape[1] - varied:,} constant features dropped)' if not spread.all() else ''}, "
                     f"{'centred and scaled to unit variance' if scale else 'centred, not scaled'}.")
    if meta is not None and not hasattr(data, "obsm"):
        meta = meta.loc[data.index]
    for column in (color, shape):
        if column is not None and meta[column].isna().any():
            raise ValueError(f"{column!r} has missing values; resolve them so no sample is silently dropped")
    owned = ax is None
    if owned:
        _, ax = figure((70 if color is not None or shape is not None else 58, 56))
    x, y = scores[:, first], scores[:, second]
    colors = [None] if color is None else _category_order(meta, color, None)
    shapes = [None] if shape is None else _category_order(meta, shape, None)
    if len(shapes) > len(_MARKERS):
        raise ValueError(f"shape supports at most {len(_MARKERS)} levels")
    palette = _palette(colors, None)
    for level in colors:
        for marker, batch in zip(_MARKERS, shapes):
            mask = np.ones(len(x), bool) if level is None else (meta[color] == level).to_numpy()
            mask = mask & (True if batch is None else (meta[shape] == batch).to_numpy())
            ax.scatter(x[mask], y[mask], s=14, marker=marker, color=palette[level], linewidths=0, zorder=3)._cellstyle_group = level
        members = np.ones(len(x), bool) if level is None else (meta[color] == level).to_numpy()
        if ellipse and members.sum() >= 5:
            from matplotlib.patches import Ellipse
            eigenvalues, eigenvectors = np.linalg.eigh(np.cov(x[members], y[members]))
            width, height = 2 * np.sqrt(eigenvalues * 5.991)  # chi-square 95% quantile, 2 d.f.
            ax.add_patch(Ellipse((x[members].mean(), y[members].mean()), width, height,
                                 angle=np.degrees(np.arctan2(*eigenvectors[::-1, 0])), facecolor="none",
                                 edgecolor=palette[level], linewidth=.5))._cellstyle_group = level
    handles = [] if color is None else [Line2D([], [], ls="", marker="o", ms=3.5, color=palette[level], label=str(level))
                                        for level in colors]
    if shape is not None:
        handles += [Line2D([], [], ls="", label=_readable(shape))]
        handles += [Line2D([], [], ls="", marker=marker, ms=3.5, color="#606060", label=str(batch))
                    for marker, batch in zip(_MARKERS, shapes)]
    if handles:
        ax.legend(handles=handles, title=color, loc="upper left", bbox_to_anchor=(1.02, 1), borderaxespad=0)
    if label or (label is None and len(x) <= 20):
        repel_labels([ax.text(px, py, str(name), fontsize=roles(ax.figure)["annotation"], color="#000000") for px, py, name in zip(x, y, names)], ax)
    ax.margins(.1)
    ax.set_aspect("equal", adjustable="datalim")
    ax.set(xlabel=f"PC{first + 1} ({ratio[first]:.0%} of variance)", ylabel=f"PC{second + 1} ({ratio[second]:.0%} of variance)")
    ax.locator_params(nbins=4)
    ax.cellstyle_pca = {"scores": pd.DataFrame(scores, index=names).rename(columns=lambda i: f"PC{i + 1}"),
                        "variance_ratio": pd.Series(ratio, index=[f"PC{i + 1}" for i in range(len(ratio))]),
                        "loadings": loadings}
    ax._cellstyle_methods = [described + (" Ellipses, 95% normal regions." if ellipse else "")]
    return _finish(ax, owned, destination)


def _numbers(values):
    """Numeric column; clusterProfiler ratios written as '12/200' become fractions."""
    if pd.api.types.is_numeric_dtype(values):
        return values.astype(float)
    parts = values.astype(str).str.split("/", expand=True).astype(float)
    return parts[0] / parts[1] if parts.shape[1] == 2 else parts[0]


def enrichment(table, term, x, *, p=None, size=None, group=None, top=15, ax=None, output=None):
    """Enrichment dot plot from a clusterProfiler, gseapy or g:Profiler table, one row per term.

    term: the column of term names, shown in full where they fit and wrapped or abbreviated where they do not
    (cs.label_map lists what was shortened). x: the column on the x axis (gene ratio, fold enrichment, NES).
    p: adjusted P, drawn as colour (-log10). size: gene count, drawn as dot area. top: terms kept, by P (else by |x|).
    group: a column of clusters or contrasts; the terms then form rows, the groups columns, and x is drawn as dot
    area unless size is given.
    """
    destination = _destination(output)
    table = table.assign(**{x: _numbers(table[x])}).reset_index(drop=True)
    if p is not None and (table[p].isna().any() or ((table[p] < 0) | (table[p] > 1)).any()):
        raise ValueError(f"{p} must lie in [0, 1]")
    rank = table[p] if p is not None else -table[x].abs()
    if group is None:
        table = table.loc[rank.sort_values(kind="stable").index[:top]].sort_values(x, kind="stable")
        terms, columns = list(table[term]), None
        px, py = table[x].to_numpy(), np.arange(len(table))
        area_by = size
    else:
        if p is None:
            raise ValueError("group needs p: colour shows each term's adjusted P in each group")
        columns = _category_order(table, group, None)
        best = table.assign(_rank=rank).sort_values("_rank", kind="stable").groupby(group, observed=True).head(top)
        # Rows follow the group in which each term is most significant, so each group's terms sit together.
        leader = best.drop_duplicates(term).assign(_column=lambda d: d[group].map({c: i for i, c in enumerate(columns)}))
        terms = list(leader.sort_values(["_column", "_rank"], kind="stable")[term])[::-1]
        table = table.loc[table[term].isin(terms)]
        px = table[group].map({c: i for i, c in enumerate(columns)}).to_numpy()
        py = table[term].map({t: i for i, t in enumerate(terms)}).to_numpy()
        area_by = size or x
    owned = ax is None
    if owned:
        _, ax = figure((89 if group is None else 62 + 7 * len(columns), max(48, 14 + 5.5 * len(terms))))
    ax._cellstyle_label_share = .4
    if area_by is not None:
        amount = table[area_by].to_numpy(dtype=float)
        area = lambda value: 4 + 44 * (np.asarray(value, dtype=float) - amount.min()) / max(np.ptp(amount), 1e-12)
        sizes = area(amount)
    else:
        sizes = 22
    if p is not None:
        strength = -np.log10(np.clip(table[p].to_numpy(dtype=float), 1e-300, None))
        dots = ax.scatter(px, py, s=sizes, c=strength, cmap=dot_cmap(), vmin=0, linewidths=0, zorder=3)
        colorbar(dots, ax, f"−log$_{{10}}$ {_readable(p)}")
    else:
        ax.scatter(px, py, s=sizes, color="#0072B2", linewidths=0, zorder=3)
    ax.set_yticks(np.arange(len(terms)), terms)
    ax.set_ylim(-.7, len(terms) - .3)
    ax.tick_params(axis="y", length=2)
    ax.spines["left"].set_visible(False)
    if group is None:
        ax.set_xlabel(x)
        ax.margins(x=.08)
        if px.min() < 0 < px.max():
            ax.axvline(0, color="#909090", lw=.5, zorder=0)
        else:
            ax.hlines(py, min(0, px.min()) if px.min() > 0 else px.max(), px, color="#D0D0D0", lw=.5, zorder=1)
            ax.set_xlim(left=0) if px.min() > 0 else None
    else:
        ax.set_xticks(np.arange(len(columns)), [str(c) for c in columns], rotation=45, ha="right", rotation_mode="anchor")
        ax.set_xlim(-.6, len(columns) - .4)
        ax.tick_params(axis="x", length=2)
        ax.spines["bottom"].set_visible(False)
    if area_by is not None:
        shown = {f"{float(f'{v:.2g}'):g}": v for v in np.linspace(amount.min(), amount.max(), 3)}
        handles = [Line2D([], [], ls="", marker="o", color="#606060", markeredgewidth=0, ms=np.sqrt(area(v)),
                          label=label) for label, v in shown.items()]
        # Below the colour bar, which keeps to the top 45% of the panel, so the two guides cannot meet.
        ax.legend(handles=handles, title=area_by, loc="upper left", bbox_to_anchor=(1.02, .42), borderaxespad=0,
                  labelspacing=.6)
    return _finish(ax, owned, destination)
