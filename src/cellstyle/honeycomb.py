"""Honeycomb plots: one packed hexagon of dots per group, each dot a cell coloured by condition or by a value."""
import numpy as np
import pandas as pd
from matplotlib.collections import EllipseCollection
from matplotlib.colors import Normalize
from matplotlib.lines import Line2D

from .embedding import _clean_embedding_axis
from .figure import _palette, colorbar, figure
from .labels import repel_labels
from .layout import _labels_overlap
from .omics import FEATURE_CMAP, _cell_values, _finish
from .plots import _category_order
from .styling import _destination, _readable
from .theme import roles


def _lattice(n):
    """The n hexagonal-lattice points (unit spacing) closest to the centre ring by ring, ordered left to right."""
    k = int(np.sqrt(n)) + 2
    i, j = np.mgrid[-k:k + 1, -k:k + 1].reshape(2, -1)
    points = np.column_stack([i + j / 2, j * np.sqrt(3) / 2]).round(9)
    ring = np.maximum.reduce([abs(i), abs(j), abs(i + j)])
    points = points[np.lexsort((np.arctan2(points[:, 1], points[:, 0]), np.hypot(*points.T), ring))][:n]
    return points[np.lexsort((points[:, 1], points[:, 0]))]


def _pack(radii):
    """Centres for circles given largest first: each goes to the free spot nearest the middle touching two placed circles."""
    centres = np.zeros((len(radii), 2))
    for n in range(1, len(radii)):
        r = radii[n]
        a, b = np.triu_indices(n, 1)
        da, db = radii[a] + r, radii[b] + r
        gap = centres[b] - centres[a]
        d = np.hypot(*gap.T)
        near = d < da + db
        a, da, db, gap, d = a[near], da[near], db[near], gap[near], d[near]
        along = (da ** 2 - db ** 2 + d ** 2) / (2 * d)
        unit = gap / d[:, None]
        side = np.sqrt(np.maximum(da ** 2 - along ** 2, 0))[:, None] * unit[:, ::-1] * [-1, 1]
        base = centres[a] + along[:, None] * unit
        outside = (np.hypot(*centres[:n].T) + radii[:n]).max() + r
        spots = np.vstack([base + side, base - side, [[outside, 0]]])
        apart = np.hypot(*(spots[:, None] - centres[:n]).transpose(2, 0, 1)) >= radii[:n] + r - 1e-9
        spots = spots[apart.all(axis=1)]
        centres[n] = spots[np.argmin(np.hypot(*spots.T))]
    return centres


def honeycomb(data, group, color, *, order=None, palette=None, balance="scale", per=None, min_size=2, top=100,
              label=10, layer=None, seed=0, ax=None, output=None):
    """One hexagon of dots per group (cell type, cluster, clonotype), largest in the middle; each dot is a cell.

    data: a per-cell table or AnnData (its .obs). color: a categorical column such as condition or sample, whose
    cells form contiguous blocks within each group, or a numeric column or gene, shown low to high left to right.
    Unequal cell numbers per colour bias every group's split, so balance="scale" scales each colour to the smallest
    total (counts rounded), "downsample" draws that many cells at random (seed), None draws the counts as they are.
    The legend gives the cells per colour before balancing.
    per: cells per dot (default 1, or a round number that keeps the plot under about 5,000 dots).
    Groups with fewer than min_size cells, or beyond the top largest, are left out and counted beneath the plot.
    label: name the n largest groups, or a list of groups.
    Cells are pooled across replicates: the plot is an overview of size and balance, not evidence of a
    difference between conditions. Test per-replicate proportions for that (cs.pl.proportions, cs.plot).
    """
    destination = _destination(output)
    cells = getattr(data, "obs", data)
    groups = cells[group]
    if groups.isna().any():
        raise ValueError(f"{group} must not have missing values")
    numeric = color not in cells or pd.api.types.is_numeric_dtype(cells[color]) and not isinstance(cells[color].dtype, pd.CategoricalDtype)
    if numeric:
        values = pd.Series(_cell_values(data, color, layer)[0], index=cells.index)
        counts = groups.value_counts().to_frame("cells")
    else:
        if cells[color].isna().any():
            raise ValueError(f"{color} must not have missing values")
        levels = _category_order(cells.astype({color: "category"}), color, order)
        counts = pd.crosstab(groups, cells[color]).reindex(columns=levels, fill_value=0)
        levels = [level for level in levels if counts[level].sum()]
        counts = counts[levels]
    totals = counts.sum()
    depth = totals.min()
    balanced = balance is not None and not numeric and totals.nunique() > 1
    if balanced and balance == "scale":
        counts = (counts * depth / totals).round().astype(int)
    elif balanced and balance == "downsample":
        rng = np.random.default_rng(seed)
        counts = pd.DataFrame({level: rng.multivariate_hypergeometric(counts[level].to_numpy(), depth) for level in counts},
                              index=counts.index)
    elif balanced:
        raise ValueError('balance must be "scale", "downsample" or None')
    sizes = counts.sum(axis=1).sort_values(ascending=False, kind="stable")
    shown = sizes.index[sizes.ge(min_size).to_numpy()][:top]
    if per is None:
        need = sizes[shown].sum() / 5000
        per = 1 if need <= 1 else next(step * 10 ** power for power in range(12) for step in (1, 2, 5) if step * 10 ** power >= need)
    dots = (counts.loc[shown] / per).round().astype(int)
    shown = shown[dots.sum(axis=1).to_numpy() > 0]
    if not len(shown):
        raise ValueError(f"no {group} group has {max(min_size, per)} or more cells; lower min_size or per")
    lattices = [_lattice(dots.loc[name].sum()) for name in shown]
    radii = np.array([np.hypot(*points.T).max() + 1.5 for points in lattices])
    owned = ax is None
    if owned:
        _, ax = figure((70, 60))
    named = list(shown[:label]) if isinstance(label, int) else [name for name in label if name in shown]
    size = roles(ax.figure)["annotation"]
    # Labelled groups keep a band above their hexagon for the name: one line of text at the plot's expected scale.
    unit = 2.2 * np.sqrt((radii ** 2).sum()) / (ax.get_position().height * ax.figure.get_figheight() * 72)
    band = 1.6 * size * unit
    room = np.where(shown.isin(named), np.maximum(radii + band, [.3 * size * unit * len(str(name)) for name in shown]), radii)
    centres = _pack(room)
    offsets = np.vstack([points + centre for points, centre in zip(lattices, centres)])
    dot = EllipseCollection(.9, .9, 0, units="xy", offsets=offsets, offset_transform=ax.transData, linewidths=0)
    if numeric:
        ranked = [np.sort(values[groups == name].to_numpy()) for name in shown]
        shades = np.concatenate([[chunk.mean() for chunk in np.array_split(cell, len(points))] for cell, points in zip(ranked, lattices)])
        dot.set(array=shades, cmap=FEATURE_CMAP, norm=Normalize(min(shades.min(), 0), shades.max()))
        ax.add_collection(dot)
        colorbar(dot, ax, color if color not in cells else _readable(color))
    else:
        colors = _palette(levels, None, palette)
        dot.set_facecolor([colors[level] for name in shown for level in levels for _ in range(dots.loc[name, level])])
        ax.add_collection(dot)
        handles = [Line2D([], [], ls="", marker="o", ms=3, color=colors[level], label=f"{level} ({totals[level]:,})") for level in levels]
        ax.legend(handles=handles, title=_readable(color), loc="upper left", bbox_to_anchor=(1.01, 1), borderaxespad=0)
    ax.set(xlim=((centres[:, 0] - room).min(), (centres[:, 0] + room).max()), ylim=((centres[:, 1] - radii).min(), (centres[:, 1] + room).max()))
    ax.set_aspect("equal", "box")
    _clean_embedding_axis(ax)
    hidden = len(sizes) - len(shown)
    notes = ([f"1 dot = {per:,} cells"] if per > 1 else []) + ([f"{hidden:,} smaller groups not shown"] if hidden else [])
    if notes:
        ax.text(0, 0, "; ".join(notes), transform=ax.transAxes, va="top", fontsize=size, color="#000000")
    where = dict(zip(shown, zip(centres, radii)))
    texts = [ax.text(where[name][0][0], where[name][0][1] + where[name][1] - 1.2, str(name), ha="center", va="bottom",
                     fontsize=size, color="#000000") for name in named]
    if texts and _labels_overlap(texts, ax.figure.canvas.get_renderer()):
        repel_labels(texts, ax)
    described = (f"Honeycomb: one dot per {'cell' if per == 1 else f'{per:,} cells'}, grouped by {_readable(group)}, "
                 f"{len(shown):,} groups shown" + (f" ({hidden:,} smaller not shown)" if hidden else "") + ".")
    if not numeric:
        described += " Cells per " + _readable(color) + ": " + ", ".join(f"{level} {totals[level]:,}" for level in levels) + "."
        if balanced:
            described += f" {'Scaled' if balance == 'scale' else f'Downsampled (seed {seed})'} to {depth:,} cells each."
    ax._cellstyle_methods = [described + " Cells pooled across replicates; descriptive only."]
    return _finish(ax, owned, destination)
