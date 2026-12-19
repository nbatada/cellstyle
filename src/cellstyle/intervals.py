"""Ordered point-and-interval displays of supplied estimates."""
from contextlib import nullcontext

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import FuncFormatter, LogLocator, NullFormatter

from .provenance import _validate_recipe
from .styling import _destination, _save_figure, style_plot
from .theme import roles, theme_context


def _fit_annotations(ax, data_end):
    """Widen the x axis until every annotation ends inside it; the axis line and ticks stop at the data."""
    renderer = ax.figure.canvas.get_renderer()
    for _ in range(3):
        right = max(text.get_window_extent(renderer).x1 for text in ax.texts)
        if right <= ax.bbox.x1:
            break
        low, high = ax.get_xlim()
        to_data = ax.transData.inverted()
        need = to_data.transform((right + 4, 0))[0]
        ax.set_xlim(low, need if ax.get_xscale() == "linear" else need * 1.05)
    ticks = ax.get_xticks()
    last = min([tick for tick in ticks if tick >= data_end] or [ax.get_xlim()[1]])
    for minor, shown in ((False, ticks), (True, ax.get_xticks(minor=True))):
        ax.set_xticks([tick for tick in shown if ax.get_xlim()[0] <= tick <= last], minor=minor)
    ax.spines["bottom"].set_bounds(ax.get_xlim()[0], last)


def forest(data, label, estimate, lower, upper, *, interval_label, reference=None,
           log_scale=False, annotate=True, ax=None, output=None, recipe=None):
    """Plot supplied intervals in table order. Name their definition explicitly.

    For example, use interval_label="95% CI", reference=1 and log_scale=True
    for ratios with supplied confidence limits. No estimate or interval is fitted.
    annotate: write each estimate in bold beside its interval, with the interval below it
    ("OR = 1.84" over "[95% CI 1.05–3.21]"); the axis widens so the text stays inside it.
    """
    _validate_recipe(recipe, verify=False)
    destination = _destination(output)
    if not isinstance(interval_label, str) or not interval_label.strip():
        raise ValueError("interval_label must name the supplied interval")
    if data.empty or data[label].isna().any() or data[label].astype(str).duplicated().any():
        raise ValueError("Supply one clearly identified row per estimate")
    fields = [estimate, lower, upper]
    if any(not pd.api.types.is_numeric_dtype(data[key]) for key in fields):
        raise ValueError("Estimates and bounds must be numeric")
    center, lo, hi = data[fields].to_numpy(dtype=float, na_value=np.nan).T
    if not np.isfinite([center, lo, hi]).all() or np.any(lo > hi):
        raise ValueError("Supply finite estimates and ordered bounds")
    if reference is not None and not np.isfinite(reference):
        raise ValueError("reference must be finite")
    if log_scale and (min(lo.min(), center.min()) <= 0 or (reference is not None and reference <= 0)):
        raise ValueError("A log scale requires positive values and reference")
    owned = ax is None
    set_y_axis = owned or (not ax.has_data() and getattr(ax.yaxis, "isDefault_majloc", False)
                           and getattr(ax.yaxis, "isDefault_majfmt", False))
    with theme_context("manuscript") if owned else nullcontext():
        if owned:
            _, ax = plt.subplots()
        y = np.arange(len(data))
        if not set_y_axis:
            labels = data[label].astype(str).tolist()
            ticks = {t.get_text(): pos for t, pos in zip(ax.get_yticklabels(), ax.get_yticks())}
            if any(name in ticks for name in labels):
                if not all(name in ticks for name in labels):
                    raise ValueError("Caller axis labels must cover every estimate")
                y = np.array([ticks[name] for name in labels])
        if reference is not None:
            ax.axvline(reference, color="#777777", linestyle="--", linewidth=.7, zorder=0)
        # The interval is drawn from its own bounds: a supplied estimate may lie outside it (bootstrap percentiles).
        ax.hlines(y, lo, hi, color="#1F3F6E", linewidth=1.2)
        ax.plot(np.r_[lo, hi], np.r_[y, y], ls="", marker="|", ms=6, mew=1.2, color="#1F3F6E")
        ax.scatter(center, y, s=45, color="#1F3F6E", zorder=3)
        if annotate:
            size = roles(ax.figure)["annotation"] + 1
            for value, low, high, position in zip(center, lo, hi, y):
                ax.annotate(f"{estimate} = {value:.2f}", (high, position), xytext=(5, 1), textcoords="offset points",
                            ha="left", va="bottom", fontsize=size, fontweight="bold")
                ax.annotate(f"[{interval_label} {low:.2f}–{high:.2f}]", (high, position), xytext=(5, -1),
                            textcoords="offset points", ha="left", va="top", fontsize=size - 1)
        if set_y_axis:
            ax.set_yticks(y, data[label].astype(str))
            ax.set_ylim(len(data) - .5, -.5)
        if log_scale:
            ax.set_xscale("log")
            decimal = FuncFormatter(lambda value, _: f"{value:.6g}")
            # 1-2-5 steps as one set of major ticks, so every label sits on the same baseline.
            ax.xaxis.set_major_locator(LogLocator(base=10, subs=(1, 2, 5)))
            ax.xaxis.set_major_formatter(decimal)
            ax.xaxis.set_minor_locator(LogLocator(base=10, subs="auto"))
            ax.xaxis.set_minor_formatter(NullFormatter())
        if not ax.get_xlabel():
            ax.set_xlabel(f"{estimate} ({interval_label})")
        if owned:
            style_plot(ax, size_mm=(90, max(40, 18 + 11 * len(data))), output=None if annotate else destination, recipe=recipe)
            if annotate:
                _fit_annotations(ax, hi.max())
                if destination is not None:
                    _save_figure(ax.figure, destination, recipe=recipe)
        elif annotate:
            _fit_annotations(ax, hi.max())
            if destination is not None:
                _save_figure(ax.figure, destination, recipe=recipe)
        elif destination is not None:
            _save_figure(ax.figure, destination, recipe=recipe)
    return ax
