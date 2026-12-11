"""Size-first figures: choose the printed size, and text, guides and panels follow."""
import textwrap

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import Normalize
from matplotlib.ticker import FuncFormatter, MaxNLocator
from matplotlib.transforms import Affine2D, ScaledTranslation

from .colors import editorial_vivid, positive_cmap
from .plots import _category_order
from .theme import MODES, _journal_sans, theme_context

# Nature final research artwork: 89 or 183 mm wide, at most 170 mm high, 5-7 pt text,
# 8 pt bold lowercase panel letters (research-figure-guide.nature.com, checked 2026-09-28).
JOURNALS = {"nature": {"single": 89, "double": 183, "max_height": 170, "text": 7, "small": 6, "guide": 5.5, "letter": 8}}
_MANUSCRIPT = {"max_height": None, "text": MODES["manuscript"]["axes.labelsize"],
               "small": MODES["manuscript"]["xtick.labelsize"], "guide": MODES["manuscript"]["legend.fontsize"],
               "letter": 9}


def _spec(size, height_mm):
    if isinstance(size, str):
        journal, _, column = size.partition("-")
        if journal not in JOURNALS or column not in ("single", "double"):
            raise ValueError(f"size must be one of {[f'{j}-{c}' for j in JOURNALS for c in ('single', 'double')]} or (width_mm, height_mm)")
        spec = JOURNALS[journal]
        width = spec[column]
    else:
        spec = _MANUSCRIPT
        width, height_mm = (size, height_mm) if np.isscalar(size) else size
    height = width * (.66 if width < 120 else .45) if height_mm is None else height_mm
    if spec["max_height"] is not None and height > spec["max_height"]:
        raise ValueError(f"{size} artwork must be at most {spec['max_height']} mm high")
    roles = {"axes.titlesize": spec["text"], "axes.labelsize": spec["text"], "xtick.labelsize": spec["small"],
             "ytick.labelsize": spec["small"], "legend.fontsize": spec["guide"],
             "legend.title_fontsize": spec["guide"], "letter": spec["letter"]}
    return width, height, roles


def _new_figure(size, height_mm):
    width, height, roles = _spec(size, height_mm)
    with theme_context("manuscript"):
        fig = plt.figure(figsize=(width / 25.4, height / 25.4), layout="constrained")
    fig._cellstyle_roles = roles
    return fig, roles


def _prepare(ax, roles):
    ax.tick_params(labelsize=roles["xtick.labelsize"])
    ax.xaxis.label.set_fontsize(roles["axes.labelsize"])
    ax.yaxis.label.set_fontsize(roles["axes.labelsize"])
    ax.title.set_fontsize(roles["axes.titlesize"])
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)


def figure(size="nature-single", height_mm=None, *, nrows=1, ncols=1, **subplot_kw):
    """Create a figure at its printed size, e.g. "nature-single", "nature-double" or (90, 60) mm.

    Text sizes follow the size's rules. Plot natively or with cs.pl, then call
    cs.style_plot(fig, output=...) to place guides, clean labels and save.
    """
    fig, roles = _new_figure(size, height_mm)
    axes = fig.subplots(nrows, ncols, squeeze=False, **subplot_kw)
    for ax in axes.flat:
        _prepare(ax, roles)
    return fig, axes[0, 0] if axes.size == 1 else axes.squeeze()


def panels(layout, size="nature-double", height_mm=None):
    """Lay out lettered panels from a mosaic such as "ab;cd" or "aab;ccd".

    Each distinct character is one panel and is drawn as its bold letter at the
    panel's top-left, outside its tick and axis labels. Returns (fig, {letter: ax}).
    """
    fig, roles = _new_figure(size, height_mm)
    axes = fig.subplot_mosaic(layout)
    family = _journal_sans()
    for letter, ax in axes.items():
        _prepare(ax, roles)
        ax.annotate(letter, (0, 1), xycoords=lambda renderer, ax=ax: ax.get_tightbbox(renderer, bbox_extra_artists=[]),
                    ha="right", va="bottom", fontsize=roles["letter"], fontweight="bold", family=family,
                    annotation_clip=False)
    return fig, axes


def merge_legends(fig, title=None):
    """Replace identical per-panel legends with one figure legend outside the panels."""
    seen, handler_map = {}, {}
    for ax in fig.axes:
        legend = ax.get_legend()
        if legend is None:
            continue
        title = title or legend.get_title().get_text()
        labels = [text.get_text() for text in legend.get_texts()]
        original, original_labels = ax.get_legend_handles_labels()
        # Original artists keep composite symbols such as error bars; proxies are the fallback.
        for handle, label in zip(original if original_labels == labels else legend.legend_handles, labels):
            seen.setdefault(label, handle)
        handler_map.update(legend._custom_handler_map or {})
        legend.remove()
    if seen:
        roles = getattr(fig, "_cellstyle_roles", _spec((90, 60), None)[2])
        fig.legend(list(seen.values()), list(seen), title=title or None, loc="outside right upper", frameon=False,
                   handler_map=handler_map,
                   fontsize=roles["legend.fontsize"], title_fontsize=roles["legend.title_fontsize"],
                   handlelength=1, handletextpad=.4)
    return fig


def colorbar(mappable, ax, label, extend="neither"):
    """Add a compact colorbar at ax's top-right: 1.5 mm wide, at most 15 mm tall, three ticks, label above."""
    from .styling import _readable
    roles = getattr(ax.figure, "_cellstyle_roles", _spec((90, 60), None)[2])
    height = min(15, .45 * ax.get_position().height * ax.figure.get_figheight() * 25.4)
    # Millimetres from the axes' top-right corner, so the bar keeps its printed size when the figure is resized.
    corner = Affine2D().scale(1 / 25.4) + ax.figure.dpi_scale_trans + ScaledTranslation(1, 1, ax.transAxes)
    bar = ax.figure.colorbar(mappable, cax=ax.inset_axes([2, -height, 1.5, height], transform=corner), extend=extend)
    if type(mappable.norm) is Normalize:
        bar.locator = MaxNLocator(nbins=3)
    bar.formatter = FuncFormatter(lambda value, _: f"{value:g}")
    bar.update_ticks()
    bar.outline.set_linewidth(.5)
    bar.ax.tick_params(labelsize=roles["legend.fontsize"], direction="out", length=1.5, width=.5, pad=1.5)
    bar.ax.minorticks_off()
    bar.ax.set_title(textwrap.fill(_readable(label), 14, break_long_words=False), loc="left",
                     fontsize=roles["legend.fontsize"], pad=3)
    return bar


def plot(data, x, y, *, hue=None, pair=None, ax=None, output=None):
    """Choose a plot from the data and draw it.

    Two numeric columns: a scatter (coloured by hue), or a hexbin density above 5,000 points.
    Groups (non-numeric x, or numeric x with at most 8 levels): paired lines when
    pair is given; every point with a median and IQR for up to 30 per group; a box
    plot with points up to 200; a violin with points above that.
    """
    from . import pl
    from .styling import _destination, _save_figure, style_plot
    grouped = not pd.api.types.is_numeric_dtype(data[x]) or data[x].nunique() <= 8
    if not grouped:
        if not np.isfinite(data[[x, y]].to_numpy(dtype=float)).all():
            raise ValueError(f"{x} and {y} must contain only finite measurements")
        if hue is not None and data[hue].isna().any():
            raise ValueError(f"{hue} has missing values; resolve them so no observation is silently dropped")
        if hue is not None and len(data) > 5000:
            raise ValueError("A density plot pools observations; omit hue or subset the data")
        destination = _destination(output)
        owned = ax is None
        if owned:
            _, ax = figure((90, 60))
        if len(data) <= 5000:
            levels = [None] if hue is None else [level for level in _category_order(data, hue, None)
                                                 if (data[hue] == level).any()]
            for level, color in zip(levels, editorial_vivid(len(levels))):
                part = data if level is None else data.loc[data[hue] == level]
                pl.scatter(part[x], part[y], ax=ax, color=color, size=12)
                ax.collections[-1].set_label(None if level is None else str(level))
            if hue is not None:
                ax.legend(title=hue)
        else:
            bins = ax.hexbin(data[x], data[y], gridsize=60, mincnt=1, bins="log", cmap=positive_cmap(), linewidths=0)
            colorbar(bins, ax, "Observations per bin")
        ax.set(xlabel=x, ylabel=y)
        if owned:
            style_plot(ax.figure, output=destination)
        elif destination is not None:
            _save_figure(ax.figure, destination)
        return ax
    if pair is not None:
        if hue is not None:
            raise ValueError("pair and hue cannot be combined")
        return pl.paired(data, pair, x, y, ax=ax, output=output)
    largest = data.groupby([x] if hue is None else [x, hue], observed=True).size().max()
    if largest <= 30:
        if hue is None:
            return pl.swarm(data, x, y, ax=ax, output=output)
        return pl.grouped_swarm(data, x, y, hue, ax=ax, output=output)
    shape = pl.boxplot if largest <= 200 else pl.violin
    return shape(data, x, y, hue=hue, ax=ax, output=output)
