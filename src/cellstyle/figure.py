"""Size-first figures: choose the printed size, and text, guides and panels follow."""
import textwrap
from collections.abc import Mapping

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import Normalize
from matplotlib.ticker import FuncFormatter, MaxNLocator
from matplotlib.transforms import Affine2D, ScaledTranslation

from .colors import EDITORIAL_VIVID, editorial_vivid, positive_cmap
from .plots import _category_order
from .project import project
from .theme import _journal_sans, roles, text_sizes, theme_context

# Nature final research artwork: 89 or 183 mm wide, at most 170 mm high, 5-7 pt text,
# 8 pt bold lowercase panel letters (research-figure-guide.nature.com, checked 2026-09-28).
# The shared hierarchy is clamped to that range: title 7, axis labels 6.5, ticks 5.5, legend and annotations 5.
_NATURE = {"max_height": 170, "sizes": text_sizes(6.5, 5, 7) | {"letter": 8}, "scale": 1, "mode": "manuscript"}
# Slides: a 16:9 PowerPoint/Keynote/Google slide is 338.7 x 190.5 mm; "slide" fills it below a title,
# "slide-half" fills one of two columns. Text is read from across a room, so marks and lines are 2.5x heavier.
_SLIDE = {"max_height": 190, "sizes": text_sizes(18), "scale": 2.5, "mode": "presentation"}
SIZES = {"nature-single": (89, _NATURE), "nature-double": (183, _NATURE),
         "slide": (300, _SLIDE | {"height": 150}), "slide-half": (150, _SLIDE | {"height": 150})}
# Any (width, height): sizes that read comfortably on screen and in a notebook (8 pt axis labels).
_MANUSCRIPT = {"max_height": None, "sizes": text_sizes(), "scale": 1, "mode": "manuscript"}


def _spec(size, height_mm):
    if isinstance(size, str):
        if size not in SIZES:
            raise ValueError(f"size must be one of {list(SIZES)} or (width_mm, height_mm)")
        width, spec = SIZES[size]
        height_mm = spec.get("height") if height_mm is None else height_mm
    else:
        spec = _MANUSCRIPT
        width, height_mm = (size, height_mm) if np.isscalar(size) else size
    height = width * (.66 if width < 120 else .45) if height_mm is None else height_mm
    if spec["max_height"] is not None and height > spec["max_height"]:
        raise ValueError(f"{size} artwork must be at most {spec['max_height']} mm high")
    return width, height, spec["sizes"] | {"scale": spec["scale"], "mode": spec["mode"]}


def _new_figure(size, height_mm):
    width, height, roles = _spec(size, height_mm)
    with theme_context("manuscript"):
        fig = plt.figure(figsize=(width / 25.4, height / 25.4), layout="constrained")
    # Space is the premium in a multi-panel figure: 1 mm margins, gutters only as wide as the labels in them.
    pad = roles["scale"] / 25.4
    fig.get_layout_engine().set(w_pad=pad, h_pad=pad, wspace=0, hspace=0)
    fig._cellstyle_roles = roles
    return fig, roles


def _prepare(ax, roles):
    ax.set_prop_cycle(color=EDITORIAL_VIVID)
    ax.tick_params(labelsize=roles["xtick.labelsize"], pad=2 * roles["scale"])
    ax.xaxis.labelpad = ax.yaxis.labelpad = 2 * roles["scale"]
    ax.xaxis.label.set_fontsize(roles["axes.labelsize"])
    ax.yaxis.label.set_fontsize(roles["axes.labelsize"])
    ax.title.set_fontsize(roles["axes.titlesize"])
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)


def figure(size=89, height_mm=None, *, nrows=1, ncols=1, **subplot_kw):
    """Create a figure at its printed size: a width or (width, height) in mm, or a preset.

    A width in mm gives text that reads well day to day (8 pt axis labels). "nature-single" and "nature-double"
    apply Nature's 5-7 pt artwork sizes, "slide" and "slide-half" slide sizes. Every size keeps one hierarchy:
    panel letter > title > axis labels > tick labels > legend and colour bar > annotations (cs.theme.RATIOS). Plot natively or with cs.pl, then call
    cs.style_plot(fig, output=...) to place guides, clean labels and save.
    """
    fig, roles = _new_figure(size, height_mm)
    axes = fig.subplots(nrows, ncols, squeeze=False, **subplot_kw)
    for ax in axes.flat:
        _prepare(ax, roles)
    return fig, axes[0, 0] if axes.size == 1 else axes.squeeze()


def panels(layout, size=183, height_mm=None, widths="content"):
    """Lay out lettered panels from a mosaic such as "ab;cd" or "aab;ccd".

    Each distinct character is one panel and is drawn as its bold letter at the
    panel's top-left, outside its tick and axis labels. Returns (fig, {letter: ax}).
    widths="content" gives each column of panels the width its groups need; "equal" keeps the mosaic's widths.
    """
    fig, roles = _new_figure(size, height_mm)
    fig._cellstyle_widths = widths
    axes = fig.subplot_mosaic(layout)
    family = _journal_sans()
    for letter, ax in axes.items():
        _prepare(ax, roles)
        ax._cellstyle_letter = letter
        ax.annotate(letter, (0, 1), xycoords=lambda renderer, ax=ax: ax.get_tightbbox(renderer, bbox_extra_artists=[]),
                    ha="right", va="bottom", fontsize=roles["letter"], fontweight="bold", family=family,
                    annotation_clip=False)._cellstyle_final = True
    return fig, axes


def merge_legends(fig, title=None):
    """Replace identical per-panel legends with one figure legend outside the panels."""
    from .legends import merge_panel_legends
    roles = getattr(fig, "_cellstyle_roles", _spec((90, 60), None)[2])
    return merge_panel_legends(fig, title, roles)



def colorbar(mappable, ax, label, extend="neither", offset=2):
    """Add a compact colorbar at ax's top-right: 1.5 mm wide, at most 15 mm tall, three ticks, label above."""
    from .styling import _readable
    roles = getattr(ax.figure, "_cellstyle_roles", _spec((90, 60), None)[2])
    scale = roles["scale"]
    height = min(15 * scale, .45 * ax.get_position().height * ax.figure.get_figheight() * 25.4)
    # Millimetres from the axes' top-right corner, so the bar keeps its printed size when the figure is resized.
    corner = Affine2D().scale(1 / 25.4) + ax.figure.dpi_scale_trans + ScaledTranslation(1, 1, ax.transAxes)
    bar = ax.figure.colorbar(mappable, cax=ax.inset_axes([offset * scale, -height, 1.5 * scale, height], transform=corner), extend=extend)
    if type(mappable.norm) is Normalize:
        bar.locator = MaxNLocator(nbins=3)
    else:
        bar.formatter = FuncFormatter(lambda value, _: f"{value:g}")
    bar.update_ticks()
    bar.outline.set_linewidth(.5 * scale)
    bar.ax.tick_params(labelsize=roles["legend.fontsize"], direction="out", length=1.5 * scale, width=.5 * scale,
                       pad=1.5 * scale)
    bar.ax.minorticks_off()
    bar.ax.set_title(textwrap.fill(_readable(label), 14, break_long_words=False), loc="left",
                     fontsize=roles["legend.fontsize"], pad=3)
    return bar


def _palette(levels, highlight, palette=None):
    """Okabe-Ito colours by identity, not by row order; with highlight, only those levels are coloured and the rest are grey."""
    if palette is not None:
        if not isinstance(palette, Mapping):
            raise TypeError("palette must map identity labels to colors")
        missing = [level for level in levels if level not in palette]
        if missing:
            raise ValueError(f"Palette missing identities: {missing}")
        return {level: palette[level] if highlight is None or level in highlight else "#BDBDBD" for level in levels}
    if highlight is None:
        known = project().get("colors", {})
        others = sorted((level for level in levels if str(level) not in known), key=lambda level: (type(level).__name__, str(level)))
        free = [colour for colour in EDITORIAL_VIVID if colour.lower() not in known.values()] if len(others) < len(levels) else EDITORIAL_VIVID
        if len(others) > len(free):
            editorial_vivid(9)
        return {level: known.get(str(level)) or free[others.index(level)] for level in levels}
    missing = [level for level in highlight if level not in list(levels)]
    if missing:
        raise ValueError(f"highlight names levels that are not in the data: {missing}")
    # Highlighted groups keep their project theme colour; only groups the theme does not name take a vivid one.
    known = project().get("colors", {})
    colors = {level: known.get(str(level)) or colour for level, colour in zip(highlight, editorial_vivid(len(highlight)))}
    return {level: colors.get(level, "#BDBDBD") for level in levels}


def plot(data, x, y, *, hue=None, pair=None, palette=None, highlight=None, compare=None, unit=None, test=None, fit=None,
         corr=None, ax=None, output=None, _vertical=False):
    """Choose a plot from the data and draw it.

    pair: the subject column; each subject's observations are joined at adjacent visits, whatever the number of visits.
    palette: a mapping or ColorRegistry of identity colours; otherwise colours follow the labels, not the row order.
    Two numeric columns: a scatter (coloured by hue), or a hexbin density above 5,000 points.
    Groups (non-numeric x, or numeric x with at most 8 levels): every point with a median and IQR for up to 30 per group; a box
    plot with points up to 200; a violin with points above that. Unordered groups are sorted by
    median (categorical dtype keeps its order); long or many group names put the groups on the y axis.
    highlight: levels (of hue, else of x) drawn in colour against grey, to show the comparison that matters.
    compare: True, a reference level or a list of (a, b) pairs: brackets with exact Holm-adjusted P and n per
    group (cs.compare), only once unit= or pair= states the independent replicate. unit: the column naming the
    independent replicate (donor, mouse); one mean per unit is drawn and tested; unit="row": each row is one. fit: "linear" (R², P, n) or "dose-response" (EC50); corr: "spearman" or "pearson".
    cs.caption(ax.figure) returns the legend sentence for whatever was tested.
    """
    from .project import EXPLICIT, HIGHLIGHT, INSIDE_PLOT
    # Colours the caller chose are kept: the project theme does not repaint them, now or when the figure is restyled.
    token, inside = EXPLICIT.set(palette is not None or EXPLICIT.get()), INSIDE_PLOT.set(True)
    context = HIGHLIGHT.set(highlight is not None or HIGHLIGHT.get())
    try:
        ax = _draw(data, x, y, hue=hue, pair=pair, palette=palette, highlight=highlight, compare=compare, unit=unit,
                   test=test, fit=fit, corr=corr, ax=ax, output=output, _vertical=_vertical)
    finally:
        EXPLICIT.reset(token)
        INSIDE_PLOT.reset(inside)
        HIGHLIGHT.reset(context)
    if palette is not None:
        ax._cellstyle_explicit = True
    if highlight is not None:
        ax._cellstyle_highlight = True  # its grey is context, not a theme conflict
    return ax


def _draw(data, x, y, *, hue, pair, palette, highlight, compare, unit, test, fit, corr, ax, output, _vertical):
    from . import stats
    from .distributions import grouped_swarm, paired
    from .plots import quantitative_scatter, replicate_distribution
    from .shapes import boxplot, violin
    from .styling import _destination, _save_figure, style_plot
    if pair is not None and (hue is not None or palette is not None):
        raise ValueError("pair and hue cannot be combined" if hue is not None else "A paired plot has no identity color mapping")
    if compare is not None and (fit is not None or corr is not None):
        raise ValueError("compare tests groups of x and fit/corr model x as a number; choose one")
    grouped = not pd.api.types.is_numeric_dtype(data[x]) or pair is not None or compare is not None or _vertical \
        or (data[x].nunique() <= 8 and fit is None and corr is None)
    if not grouped:
        if not np.isfinite(data[[x, y]].to_numpy(dtype=float)).all():
            raise ValueError(f"{x} and {y} must contain only finite measurements")
        if hue is not None and data[hue].isna().any():
            raise ValueError(f"{hue} has missing values; resolve them so no observation is silently dropped")
        if hue is not None and len(data) > 5000:
            raise ValueError("A density plot pools observations; omit hue or subset the data")
        if hue is None and palette is not None:
            raise ValueError("A continuous plot requires hue to use an identity palette")
        levels = [None] if hue is None else [level for level in _category_order(data, hue, None)
                                             if (data[hue] == level).any()]
        colors = _palette(levels, highlight if hue is not None else None, palette)
        destination = _destination(output)
        owned = ax is None
        if owned:
            _, ax = figure((90, 60))
        if len(data) <= 5000:
            # Grey levels first so the highlighted ones are drawn on top.
            for level in sorted(levels, key=lambda level: colors[level] != "#BDBDBD"):
                color = colors[level]
                part = data if level is None else data.loc[data[hue] == level]
                quantitative_scatter(part[x], part[y], ax=ax, color=color, size=12)
                ax.collections[-1].set_label(None if level is None else str(level))
            if hue is not None:
                ax.legend(title=hue)
        else:
            bins = ax.hexbin(data[x], data[y], gridsize=60, mincnt=1, bins="log", cmap=positive_cmap(), linewidths=0)
            colorbar(bins, ax, "Observations per bin")
        if fit is not None:
            stats.fit(ax, data[x], data[y], fit)
        if corr is not None:
            stats.correlation(ax, data[x], data[y], corr)
        ax.set(xlabel=x, ylabel=y)
        if owned:
            style_plot(ax.figure, output=destination)
        elif destination is not None:
            _save_figure(ax.figure, destination)
        return ax
    if unit is not None and not stats._per_row(data, unit):
        # Draw what is tested: one mean per independent replicate, not its sub-samples.
        data = data.groupby(list(dict.fromkeys(column for column in (x, hue, pair, unit) if column is not None)), observed=True)[y].mean().reset_index()
    if compare is not None:
        if hue is not None:
            raise ValueError("compare tests the groups of x; facet or subset instead of combining it with hue")
        destination, owned = _destination(output), ax is None
        if owned:
            _, ax = figure((25 + 12 * data[x].nunique(), 60))
        plot(data, x, y, pair=pair, palette=palette, highlight=highlight, ax=ax, _vertical=True)
        stats.compare(ax, data, x, y, pairs=compare, unit=unit, pair=pair, test=test)
        if owned:
            style_plot(ax.figure, output=destination)
        elif destination is not None:
            _save_figure(ax.figure, destination)
        return ax
    if pair is not None:
        return paired(data, pair, x, y, ax=ax, output=output)
    order = _category_order(data, x, None)
    if not isinstance(data[x].dtype, pd.CategoricalDtype) and not pd.api.types.is_numeric_dtype(data[x]) and x not in project().get("order", {}):
        # Tukey: order nominal groups by value so the ranking is read directly.
        order = list(data.groupby(x)[y].median().sort_values(ascending=False).index)
    if ax is not None:
        # The same groups in another panel of this figure keep that panel's order and colours, so panels compare.
        order = next((kept for column, kept in (getattr(other, "_cellstyle_order", (None, [])) for other in ax.figure.axes)
                      if column == x and set(kept) == set(order)), order)
        ax._cellstyle_order = (x, order)
    names = [str(level) for level in order]
    # Brackets need the groups along x; long names are wrapped by style_plot instead.
    horizontal = not _vertical and (max(map(len, names)) > 12 or sum(map(len, names)) > 60)
    hue_order = None
    if hue is not None:
        hue_order = _category_order(data, hue, None)
        if not isinstance(data[hue].dtype, pd.CategoricalDtype) and hue not in project().get("order", {}):
            # Row order must not decide the legend: every panel lists the same levels in the same order.
            hue_order = sorted(hue_order, key=str)
        data = data.assign(**{hue: pd.Categorical(data[hue], hue_order)})
    palette = _palette(order if hue is None else hue_order, highlight, palette)
    largest = data.groupby([x] if hue is None else [x, hue], observed=True).size().max()
    empty = [level for level in order if not (data[x] == level).any()]
    if largest <= 30:
        if hue is None:
            ax = replicate_distribution(data, x, y, order=order, palette=palette, ax=ax, output=None, horizontal=horizontal)
        else:
            ax = grouped_swarm(data, x, y, hue, order=order, palette=palette, ax=ax, output=None)
    else:
        shape = boxplot if largest <= 200 else violin
        ax = shape(data, x, y, hue=hue, order=order, palette=palette, horizontal=horizontal, ax=ax, output=None)
    if empty:
        # A declared group without data (a category level with no rows) keeps its place and says so, instead of
        # vanishing: "not measured" is a result the reader needs.
        from matplotlib.transforms import blended_transform_factory
        size = roles(ax.figure)["annotation"]
        ticks = {t.get_text(): v for t, v in zip(*(((ax.get_yticklabels(), ax.get_yticks()) if horizontal
                                                     else (ax.get_xticklabels(), ax.get_xticks()))))}
        for level in empty:
            if str(level) in ticks:
                if horizontal:
                    where = blended_transform_factory(ax.transAxes, ax.transData)
                    ax.text(.02, ticks[str(level)], "no data", transform=where, va="center", ha="left",
                            fontsize=size, color="#000000")
                else:
                    where = blended_transform_factory(ax.transData, ax.transAxes)
                    ax.text(ticks[str(level)], .02, "no data", transform=where, va="bottom", ha="center",
                            rotation=90, fontsize=size, color="#000000")
    if output is not None:
        style_plot(ax.figure, output=_destination(output))
    return ax
