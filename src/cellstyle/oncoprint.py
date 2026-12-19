"""Event grids: which samples carry which alteration, grouped, with how often each occurs."""
import numpy as np
import pandas as pd
from matplotlib.patches import FancyBboxPatch

from .figure import figure
from .styling import _destination, _save_figure, style_plot
from .theme import roles


def oncoprint(events, *, groups=None, order=None, colour="#3B6BA5", frequency="Altered (%)", ax=None, output=None):
    """A grid of tiles, one per gene (row) and sample (column): filled where the sample carries the event.

    events: a table of genes x samples, true or 1 where altered (e.g. pd.crosstab(maf.gene, maf.sample)).
    groups: a Series naming each sample's group (response, arm); groups are set apart and named above, in their
    categorical order. Genes run from most to least often altered unless order lists them; within each group,
    samples are sorted so altered tiles line up. frequency: the title of the bar of % altered beside each gene
    (None leaves it out).
    """
    destination = _destination(output)
    table = events.loc[list(order)] if order is not None else events
    if table.isna().any().any():
        raise ValueError("events has missing values; an unknown measurement is neither altered nor unaltered")
    table = table.astype(bool)
    if order is None:
        table = table.loc[table.mean(axis=1).sort_values(ascending=False, kind="stable").index]
    if groups is None:
        groups = pd.Series("", index=table.columns)
    groups = groups.reindex(table.columns)
    if groups.isna().any():
        raise ValueError("groups must name a group for every sample")
    levels = list(groups.cat.categories) if isinstance(groups.dtype, pd.CategoricalDtype) else list(pd.unique(groups))
    columns, x, gap = [], [], 0.
    for level in levels:
        members = table.loc[:, (groups == level).to_numpy()]
        members = members[sorted(members.columns, key=lambda sample: tuple(~members[sample].to_numpy()))]
        x += list(gap + len(columns) + np.arange(members.shape[1]))
        columns += list(members.columns)
        gap += .7
    table, x = table[columns], np.array(x)
    owned = ax is None
    if owned:
        _, ax = figure((max(50, 30 + 3.2 * len(x) + (25 if frequency else 0)), 9 + 3.2 * len(table)))
    for row, gene in enumerate(table.index):
        for position, hit in zip(x, table.loc[gene]):
            ax.add_patch(FancyBboxPatch((position - .42, row - .42), .84, .84, boxstyle="round,pad=0,rounding_size=.12",
                                        facecolor=colour if hit else "#E4E4E4", linewidth=0))
    ax.set(xlim=(x[0] - .6, x[-1] + .6), ylim=(len(table) - .5, -.5), aspect="equal")
    ax.set_yticks(range(len(table)), [str(gene) for gene in table.index], fontstyle="italic")
    ax.set_xticks([])
    ax.tick_params(axis="y", length=0)
    ax.spines[:].set_visible(False)
    size = roles(ax.figure)["axes.labelsize"]
    for level in levels:
        span = x[(groups[columns] == level).to_numpy()]
        if str(level):
            ax.text(span.mean(), -.75, str(level), ha="center", va="bottom", fontsize=size)
    if frequency:
        share = 100 * table.mean(axis=1).to_numpy()
        bar = ax.inset_axes([1.03, 0, .22, 1])
        bar.barh(range(len(table)), share, height=.7, color=colour, linewidth=0)
        bar.set(ylim=ax.get_ylim(), xlim=(0, share.max() * 1.35 or 1), yticks=[], xticks=[])
        bar.spines[:].set_visible(False)
        for row, value in enumerate(share):
            bar.text(value, row, f" {value:.0f}", va="center", ha="left", fontsize=roles(ax.figure)["legend.fontsize"])
        bar.text(0, -.75, frequency, ha="left", va="bottom", fontsize=size)
    ax._cellstyle_fixed_ticks = True
    if owned:
        style_plot(ax.figure, output=destination)
    elif destination is not None:
        _save_figure(ax.figure, destination)
    return ax
