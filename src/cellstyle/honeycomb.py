"""Honeycomb plots: one packed hexagon of dots per group, each dot a cell coloured by condition or by a value."""
import numpy as np
import pandas as pd
from matplotlib.collections import EllipseCollection
from matplotlib.colors import Normalize, to_rgb
from matplotlib.lines import Line2D
from matplotlib.patches import Circle
from matplotlib.patheffects import Normal, Stroke

from .embedding import _clean_embedding_axis
from .figure import _palette, colorbar, figure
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


def _pack(radii, targets=None):
    """Centres for circles given largest first: each goes to the free spot touching two placed circles nearest its target."""
    targets = np.zeros((len(radii), 2)) if targets is None else targets
    centres = np.zeros((len(radii), 2))
    centres[0] = targets[0]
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
        outside = centres[0] + [(np.hypot(*(centres[:n] - centres[0]).T) + radii[:n]).max() + r, 0]
        spots = np.vstack([base + side, base - side, [outside]])
        apart = np.hypot(*(spots[:, None] - centres[:n]).transpose(2, 0, 1)) >= radii[:n] + r - 1e-9
        spots = spots[apart.all(axis=1)]
        centres[n] = spots[np.argmin(np.hypot(*(spots - targets[n]).T))]
    return centres


def _count(cells, group, by, levels):
    counts = pd.crosstab(cells[group], [cells[key] for key in by])
    if not isinstance(counts.columns, pd.MultiIndex):
        counts.columns = pd.MultiIndex.from_arrays([counts.columns])
    columns = [column for column in counts.columns if column[0] in levels and counts[column].sum()]
    return counts[sorted(columns, key=lambda column: (levels.index(column[0]), *map(str, column[1:])))]


def _totals(counts):
    return counts.T.groupby(level=0, observed=True).sum().sum(axis=1)


def _balance(counts, how, rng, depth):
    """depth cells per colour level: scaled counts or a random draw without replacement."""
    level = counts.columns.get_level_values(0)
    totals = _totals(counts)
    if how is None or (totals == depth).all():
        return counts, None
    if how == "scale":
        return (counts * (depth / totals.reindex(level)).to_numpy()).round().astype(int), depth
    if how != "downsample":
        raise ValueError('balance must be "scale", "downsample" or None')
    drawn = counts.copy()
    for name in totals.index:
        block = counts.loc[:, level == name]
        drawn.loc[:, level == name] = rng.multivariate_hypergeometric(block.to_numpy().ravel(), depth).reshape(block.shape)
    return drawn, depth


def _tint(colour, share):
    rgb = np.array(to_rgb(colour))
    return tuple(rgb + (1 - rgb) * share)


def honeycomb(data, group, color, *, replicate=None, outline=None, facet=None, arrange="size", order=None, palette=None,
              balance="scale", per=None, min_size=2, top=100, label=10, label_by=None, mark=None, layer=None, seed=0,
              ax=None, output=None):
    """One hexagon of dots per group (cell type, cluster, clonotype), largest in the middle; each dot is a cell.

    data: a per-cell table or AnnData (its .obs). color: a categorical column such as condition or tissue, whose
    cells form contiguous blocks within each group, or a numeric column or gene, shown low to high left to right.
    Unequal cell numbers per colour bias every group's split, so balance="scale" scales each colour to the smallest
    total (counts rounded), "downsample" draws that many cells at random (seed), None draws the counts as they are.
    The legend gives the cells per colour before balancing.
    replicate: a donor or sample column; each colour block is split by replicate, darkest first, so a split that
    one donor drives is visible. outline: a boolean column; its True cells get a dark ring (e.g. both TCR chains found).
    facet: one panel per value (timepoint, tissue, patient); a group keeps its position in every panel.
    arrange: "size" (largest in the middle); "bias" (two colours: groups enriched in the first sit left, in the
    second right); or a mapping of group to lineage, so groups of one lineage sit together.
    per: cells per dot (default 1, or a round number that keeps the plot under about 5,000 dots).
    Groups with fewer than min_size cells, or beyond the top largest, are left out and counted beneath the plot.
    label: name the n largest groups, or a list of groups; label_by: a column whose most common value per group is
    shown instead of the group's name (CDR3, V gene). mark: "shared" rings groups found in more than one colour,
    or a list of groups to ring (e.g. clonotypes of known specificity).
    Cells are pooled across replicates: the plot is an overview of size and balance, not evidence of a
    difference between conditions. Test per-replicate proportions for that (cs.pl.proportions, cs.plot).
    """
    destination = _destination(output)
    cells = getattr(data, "obs", data)
    keys = [key for key in (group, replicate, outline, facet, label_by) if key is not None]
    if cells[keys].isna().any().any():
        raise ValueError(f"{', '.join(keys)} must not have missing values")
    numeric = color not in cells or pd.api.types.is_numeric_dtype(cells[color]) and not isinstance(cells[color].dtype, pd.CategoricalDtype)
    if numeric:
        values = _cell_values(data, color, layer)[0]
        cells = cells.assign(_value=values, _cells="cells")
        levels = ["cells"]
    elif cells[color].isna().any():
        raise ValueError(f"{color} must not have missing values")
    else:
        levels = _category_order(cells.astype({color: "category"}), color, order)
    by = ["_cells" if numeric else color] + [key for key in (replicate, outline) if key is not None]
    names = [None] if facet is None else [name for name in _category_order(cells.astype({facet: "category"}), facet, None) if (cells[facet] == name).any()]
    parts = [cells if name is None else cells[cells[facet] == name] for name in names]
    raw = [_count(part, group, by, levels) for part in parts]
    rng = np.random.default_rng(seed)
    depth = min(_totals(table).min() for table in raw)
    tables, depths = zip(*(_balance(table, None if numeric else balance, rng, depth) for table in raw))
    totals = _totals(pd.concat(raw).fillna(0).astype(int))
    levels = [level for level in levels if totals.get(level, 0)]
    pooled = pd.concat(tables).fillna(0).groupby(level=0, observed=True).sum()
    sizes = pooled.sum(axis=1).sort_values(ascending=False, kind="stable")
    shown = sizes.index[sizes.ge(min_size).to_numpy()][:top]
    if per is None:
        need = sizes[shown].sum() / 5000
        per = 1 if need <= 1 else next(step * 10 ** power for power in range(12) for step in (1, 2, 5) if step * 10 ** power >= need)
    dots = [(table.reindex(shown).fillna(0) / per).round().astype(int) for table in tables]
    largest = np.max([table.sum(axis=1).to_numpy() for table in dots], axis=0) if len(shown) else np.array([])
    shown, largest = shown[largest > 0], largest[largest > 0]
    if not len(shown):
        raise ValueError(f"no {group} group has {max(min_size, per)} or more cells; lower min_size or per")
    radii = np.array([np.hypot(*_lattice(n).T).max() + 1.5 for n in largest])
    owned = ax is None
    if owned:
        _, ax = figure((70 + 50 * (len(names) - 1), 60), ncols=len(names))
    axes = np.atleast_1d(ax)
    if len(axes) != len(names):
        raise ValueError(f"facet has {len(names)} panels; pass that many axes or none")
    named = list(shown[:label]) if isinstance(label, int) else [name for name in label if name in shown]
    text = {name: str(name) for name in shown} if label_by is None else cells.groupby(group, observed=True)[label_by].agg(lambda value: str(value.mode().iat[0]))
    size = roles(axes[0].figure)["annotation"]
    box = axes[0].get_position()
    points = np.array([box.width * axes[0].figure.get_figwidth(), box.height * axes[0].figure.get_figheight()]) * 72 / 1.15
    shares = pooled.loc[shown].T.groupby(level=0, observed=True).sum().T.reindex(columns=levels)
    if isinstance(arrange, str) and arrange == "bias":
        if len(levels) != 2:
            raise ValueError('arrange="bias" needs exactly two colour levels')
        bias = (shares[levels[1]] / shares.sum(axis=1) - .5).to_numpy()
        targets = lambda room: np.column_stack([bias * 2 * np.sqrt((room ** 2).sum()), np.zeros(len(shown))])
    elif isinstance(arrange, str):
        targets = None
    else:
        lineage = [arrange.get(name, "other") for name in shown]
        angle = {name: 2 * np.pi * index / len(set(lineage)) for index, name in enumerate(dict.fromkeys(lineage))}
        heading = np.array([[np.cos(angle[name]), np.sin(angle[name])] for name in lineage]) * (len(angle) > 1)
        targets = lambda room: .6 * np.sqrt((room ** 2).sum()) * heading
    unit = 2.2 * np.sqrt((radii ** 2).sum()) / points.min()
    for _ in range(4):  # labelled groups keep a band above the hexagon for their name, at the scale the packing ends up with
        room = radii + 1.6 * size * unit * shown.isin(named)
        centres = _pack(room, None if targets is None else targets(room))
        span = np.array([np.ptp(np.r_[centres[:, 0] - room, centres[:, 0] + room]), np.ptp(np.r_[centres[:, 1] - radii, centres[:, 1] + room])])
        unit, previous = (span / points).max(), unit
        if abs(unit - previous) <= .02 * previous:
            break
    marked = "In more than one" if isinstance(mark, str) else next(iter(mark)) if isinstance(mark, dict) else "Marked"
    ringed = set(shown[(shares > 0).sum(axis=1).to_numpy() > 1] if isinstance(mark, str) else next(iter(mark.values())) if isinstance(mark, dict) else mark or [])
    colors = None if numeric else _palette(levels, None, palette)
    replicates = sorted(cells[replicate].astype(str).unique()) if replicate else []
    tints = dict(zip(replicates, np.linspace(0, .6, len(replicates)) if len(replicates) > 1 else [0]))
    norm = Normalize(min(cells["_value"].min(), 0), cells["_value"].max()) if numeric else None
    halo = [Stroke(linewidth=2, foreground="#FFFFFF"), Normal()]
    dropped = 0
    pad = np.zeros(2)
    if not isinstance(arrange, str) and len(angle) > 1:
        pad = np.array([max(.6 * size * len(str(family)) for family in angle), 1.8 * size]) * unit
    for panel, name, part, table in zip(axes, names, parts, dots):
        offsets, faces, rings, shades = [], [], [], []
        for key, centre in zip(shown, centres):
            row = table.loc[key]
            if not row.sum():
                continue
            offsets.append(_lattice(row.sum()) + centre)
            columns = [column for column in table.columns for _ in range(row[column])]
            faces += [_tint(colors[column[0]], tints[str(column[1])] if replicate else 0) for column in columns] if colors else []
            rings += [bool(column[-1]) if outline else False for column in columns]
            for column in table.columns[row.to_numpy() > 0] if numeric else []:  # values stay with their replicate and outline
                match = (part[group] == key) & part[by[1:]].eq(list(column[1:])).all(axis=1)
                shades += [chunk.mean() for chunk in np.array_split(np.sort(part.loc[match, "_value"].to_numpy()), row[column])]
            if key in ringed:
                panel.add_patch(Circle(centre, radii[shown.get_loc(key)] - .9, fill=False, lw=.6, color="#000000"))
        dot = EllipseCollection(.9, .9, 0, units="xy", offsets=np.vstack(offsets or [np.empty((0, 2))]), offset_transform=panel.transData,
                                edgecolors="#000000", linewidths=[.4 if ring else 0 for ring in rings])
        if numeric:
            dot.set(array=np.array(shades), cmap=FEATURE_CMAP, norm=norm)
        else:
            dot.set_facecolor(faces)
        panel.add_collection(dot)
        panel.set(xlim=((centres[:, 0] - room).min() - pad[0], (centres[:, 0] + room).max() + pad[0]),
                  ylim=((centres[:, 1] - radii).min() - pad[1], (centres[:, 1] + room).max() + pad[1]))
        panel.set_aspect("equal", "box")
        _clean_embedding_axis(panel)
        if name is not None:
            panel.set_title(str(name))
        present = [key for key in named if table.loc[key].sum()]
        where = dict(zip(shown, zip(centres, radii)))
        texts = [panel.text(where[key][0][0], where[key][0][1] + where[key][1] - .6, text[key], ha="center", va="bottom",
                            fontsize=size, color="#000000", path_effects=halo) for key in present]
        if not isinstance(arrange, str) and len(angle) > 1:
            for family, turn in angle.items():
                direction = np.array([np.cos(turn), np.sin(turn)])
                members = np.array([key == family for key in lineage])
                far = (centres[members] @ direction + room[members]).max()
                texts.append(panel.text(*(far * direction), family, fontsize=size, color="#000000", fontweight="bold",
                                        ha="left" if direction[0] > .3 else "right" if direction[0] < -.3 else "center",
                                        va="bottom" if direction[1] > .3 else "top" if direction[1] < -.3 else "center", path_effects=halo))
        renderer = panel.figure.canvas.get_renderer()
        kept = []
        drawn = np.array([table.loc[key].sum() > 0 for key in shown])
        for key, label in zip(present + list(angle if not isinstance(arrange, str) and len(angle) > 1 else []), texts):  # a name that would cover a larger group's name or another group's dots is left out
            box = label.get_window_extent(renderer).expanded(1.1, 1.1).transformed(panel.transData.inverted())
            nearest = np.clip(centres, [box.x0, box.y0], [box.x1, box.y1])
            covers = (np.hypot(*(nearest - centres).T) < radii - 1) & drawn & (shown != key)
            if covers.any() or _labels_overlap(kept + [label], renderer):
                label.remove()
                dropped += 1
            else:
                kept.append(label)
    last = axes[-1]
    if numeric:
        colorbar(dot, last, color if color not in getattr(data, "obs", data) else _readable(color))
    else:
        handles = [Line2D([], [], ls="", marker="o", ms=3, color=colors[level], label=f"{level} ({totals[level]:,})") for level in levels]
        handles += [Line2D([], [], ls="", marker="o", ms=3, color=_tint("#404040", tints[value]), label=value) for value in replicates]
        handles += [Line2D([], [], ls="", marker="o", ms=3, mfc="#BDBDBD", mec="#000000", mew=.6, label=_readable(outline))] if outline else []
        handles += [Line2D([], [], ls="", marker="o", ms=7, mfc="none", mec="#000000", mew=.6,
                           label=marked)] if ringed else []
        last.legend(handles=handles, title=_readable(color), loc="upper left", bbox_to_anchor=(1.01, 1), borderaxespad=0)
    hidden = len(sizes) - len(shown)
    notes = ([f"{dropped:,} {'name' if dropped == 1 else 'names'} left out for space"] if dropped else []) + ([f"1 dot = {per:,} cells"] if per > 1 else []) + ([f"{hidden:,} smaller groups not shown"] if hidden else [])
    notes += [f"← {levels[0]}-enriched   {levels[1]}-enriched →"] if isinstance(arrange, str) and arrange == "bias" else []
    if notes:
        axes[0].text(0, 0, "\n".join(notes), transform=axes[0].transAxes, va="top", fontsize=size, color="#000000")
    described = (f"Honeycomb: one dot per {'cell' if per == 1 else f'{per:,} cells'}, grouped by {_readable(group)}, "
                 f"{len(shown):,} groups shown" + (f" ({hidden:,} smaller not shown)" if hidden else "") + ".")
    if not numeric:
        described += " Cells per " + _readable(color) + ": " + ", ".join(f"{level} {totals[level]:,}" for level in levels) + "."
        depth = [value for value in depths if value is not None]
        if depth:
            described += (f" {'Scaled' if balance == 'scale' else f'Downsampled (seed {seed})'} to "
                          f"{', '.join(f'{value:,}' for value in depth)} cells each{' per panel' if facet else ''}.")
    if replicate:
        described += f" Shades within a colour: {_readable(replicate)} {', '.join(replicates)}, dark to light."
    axes[0]._cellstyle_methods = [described + " Cells pooled across replicates; descriptive only."]
    _finish(axes[0], owned, destination)
    return axes[0] if facet is None else axes
