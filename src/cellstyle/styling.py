"""Apply CellStyle manuscript typography to existing Matplotlib plots."""

import math
import re
import hashlib
import json
import shutil
import tempfile
import warnings
from pathlib import Path
from collections.abc import Sequence

import matplotlib as mpl
import numpy as np

from matplotlib.axes import Axes

from .project import apply_colors, conflicts, project
from matplotlib.figure import Figure
from matplotlib.category import StrCategoryLocator
from matplotlib.ticker import AutoLocator, FixedLocator, FuncFormatter, LogFormatter, LogLocator, MaxNLocator, ScalarFormatter

from .theme import MODES, _journal_sans, theme_context, roles as _figure_roles
from .layout import correct_layout
from . import labelfit
from .labels import _margin, _repel
from .checks import check_plot
from .provenance import _validate_recipe


# Case-sensitive: mM is a concentration, mm a length.
_UNITS = {"h": "h", "mg": "mg", "ug": "µg", "ng": "ng", "kg": "kg", "min": "min", "s": "s", "ms": "ms", "days": "days", "mm": "mm", "um": "µm",
          "nm": "nm", "au": "a.u.", "pct": "%", "percent": "%", "um2": "µm²", "mm2": "mm²", "mm3": "mm³", "cm3": "cm³",
          "M": "M", "mM": "mM", "uM": "µM", "nM": "nM", "pM": "pM"}
_AMOUNTS = {"g", "mg", "ug", "ng", "pg", "mol", "mmol", "umol", "nmol", "cells"}
_VOLUMES = {"l": "L", "ml": "mL", "ul": "µL"}


# Scanpy and AnnData field names (rank_genes_groups_df, calculate_qc_metrics, clustering) in words.
_FIELDS = {"logfoldchanges": "log$_2$ fold change", "log2fc": "log$_2$ fold change",
           "log2foldchange": "log$_2$ fold change", "pvals": "P", "pvals_adj": "adjusted P", "padj": "adjusted P",
           "scores": "Score", "n_genes": "Genes detected", "n_genes_by_counts": "Genes detected",
           "n_counts": "Total counts", "total_counts": "Total counts", "pct_counts_mt": "Mitochondrial counts (%)",
           "pct_counts_ribo": "Ribosomal counts (%)", "louvain": "Cluster", "leiden": "Cluster",
           # clusterProfiler, gseapy and g:Profiler result columns.
           "generatio": "Gene ratio", "bgratio": "Background ratio", "p.adjust": "adjusted P",
           "qvalue": "q", "pvalue": "P", "adjusted p-value": "adjusted P", "p-value": "P", "nes": "Normalized enrichment score",
           "fdr q-val": "FDR q", "foldenrichment": "Fold enrichment", "description": "", "term": ""}


def _readable(text):
    """Turn a raw column identifier into words with units: il6_pg_ml -> Il6 (pg/mL), time_h -> Time (h).

    Known Scanpy fields get their names (logfoldchanges -> log2 fold change). Written labels
    (containing spaces, capitals or math) are left alone.
    """
    if text in project().get("names", {}):
        return project()["names"][text]
    if text.lower() in _FIELDS:
        return _FIELDS[text.lower()]
    words = text.split("_")
    if " " in text or "$" in text or len(text) < 2 or not (words[0].islower() or len(words) > 1):
        return text
    words[0] = words[0].capitalize() if words[0].isalpha() and words[0].islower() else words[0]
    if len(words) > 2 and words[-2] in _AMOUNTS and words[-1].lower() in _VOLUMES:
        unit = f"{'µ' + words[-2][1:] if words[-2].startswith('u') else words[-2]}/{_VOLUMES[words[-1].lower()]}"
        words = words[:-2]
    elif len(words) > 1 and words[-1] in _UNITS:
        unit = _UNITS[words.pop()]
    else:
        return " ".join(words)
    return f"{' '.join(words)} ({unit})"


def _share_limits(figure):
    """Panels in one row that show the same quantity get one y range, with tick labels on the leftmost only."""
    rows = {}
    for ax in figure.axes:
        label, spec = ax.yaxis.label.get_text(), ax.get_subplotspec()
        if label and spec is not None and ax.yaxis.get_visible() and isinstance(ax.yaxis.get_major_formatter(), (ScalarFormatter, LogFormatter)):
            rows.setdefault((label, ax.get_yscale(), ax.yaxis.get_inverted(), spec.get_gridspec(), spec.rowspan.start, spec.rowspan.stop), []).append(ax)
    for axes in rows.values():
        if len(axes) < 2:
            continue
        low, high = min(min(ax.get_ylim()) for ax in axes), max(max(ax.get_ylim()) for ax in axes)
        # Axes with comparison brackets end their axis line at the top of the measured range; keep that for all.
        bounded = [ax.get_yticks() for ax in axes if ax.spines["left"].get_bounds() is not None and len(ax.get_yticks()) > 1]
        # Panels without brackets are labelled to the top of their own data, so the tallest panel sets the ticks.
        bounded += [ticks for ticks in ([tick for tick in ax.get_yticks() if min(ax.get_ylim()) <= tick <= max(ax.get_ylim())]
                                        for ax in axes if bounded and ax.spines["left"].get_bounds() is None) if len(ticks) > 1]
        first = min(axes, key=lambda ax: ax.get_subplotspec().colspan.start)
        if not bounded and any(isinstance(ax.yaxis.get_major_locator(), FixedLocator) for ax in axes):
            # Fixed ticks of one panel cannot label the others: the left axis gets ticks across the shared range.
            shared = (LogLocator() if axes[0].get_yscale() == "log" else MaxNLocator(steps=[1, 2, 5, 10])).tick_values(low, high)
            for ax in axes:
                ax.set_yticks([tick for tick in shared if low <= tick <= high])
        for ax in axes:
            ax.set_ylim((high, low) if ax.yaxis.get_inverted() else (low, high))
            if bounded:
                ticks = np.asarray(max(bounded, key=max))
                if ax.get_yscale() == "linear":
                    step = ticks[1] - ticks[0]
                    ticks = np.arange(np.ceil(low / step) * step, max(ticks) + step / 2, step)
                else:
                    decades = 10.0 ** np.arange(np.ceil(np.log10(low)), np.floor(np.log10(max(ticks))) + 1)
                    ticks = decades if len(decades) > 1 else ticks  # within one decade, the panel's own ticks
                ax.set_yticks(ticks)
                ax.spines["left"].set_bounds(low, ticks.max())
            if ax is not first:
                ax.set_ylabel("")
                ax.tick_params(labelleft=False)


def _share_columns(figure):
    """Stacked panels with the same x label and scale keep one x range, labelled once at the bottom."""
    columns = {}
    for ax in figure.axes:
        label, spec = ax.xaxis.label.get_text(), ax.get_subplotspec()
        if label and spec is not None and ax.xaxis.get_visible() and isinstance(ax.xaxis.get_major_formatter(), (ScalarFormatter, LogFormatter)):
            columns.setdefault((label, ax.get_xscale(), ax.xaxis.get_inverted(), spec.get_gridspec(), spec.colspan.start, spec.colspan.stop), []).append(ax)
    for axes in columns.values():
        low, high = min(min(ax.get_xlim()) for ax in axes), max(max(ax.get_xlim()) for ax in axes)
        last = max(axes, key=lambda ax: ax.get_subplotspec().rowspan.start)
        # Fixed ticks of one panel cannot label the others: the bottom axis gets ticks across the whole shared range.
        fixed = len(axes) > 1 and any(isinstance(ax.xaxis.get_major_locator(), FixedLocator) for ax in axes)
        ticks = (LogLocator() if axes[0].get_xscale() == "log" else MaxNLocator(steps=[1, 2, 5, 10])).tick_values(low, high)
        ticks = [tick for tick in ticks if low <= tick <= high]
        for ax in axes if len(axes) > 1 else []:
            ax.set_xlim((high, low) if ax.xaxis.get_inverted() else (low, high))
            if fixed:
                ax.set_xticks(ticks)
            if ax is not last:
                ax.set_xlabel("")
                ax.tick_params(labelbottom=False)


PITCH = 1.55  # mm per group for each point of tick label size: room for a short name, no dead space between


def _groups(ax):
    """How many groups sit along x, for an axis of named groups (0 for numeric axes and matrices)."""
    names = isinstance(ax.xaxis.get_major_formatter(), (ScalarFormatter, LogFormatter)) or ax.images or hasattr(ax, "_cellstyle_label_share")
    return 0 if names or ax.get_legend() is not None else len(ax.get_xticks())


def _pack_groups(figure, scale):
    """Columns of panels get the width their groups need (PITCH each); other panels take the freed space.

    Panels with the same number of groups come out the same size. A figure left with spare width is trimmed
    rather than padded. figure._cellstyle_widths = "equal" keeps the grid as drawn.
    """
    counts = {ax: _groups(ax) for ax in figure.axes}
    if len(figure.axes) < 2 or not any(counts.values()):
        return
    for ax in figure.axes:
        if getattr(ax, "_cellstyle_packed", False):
            ax.set_box_aspect(None)
            ax._cellstyle_packed = False
    pitch = PITCH * _figure_roles(figure)["xtick.labelsize"] / 25.4
    grids = {ax.get_subplotspec().get_gridspec() for ax in figure.axes if ax.get_subplotspec() is not None}
    fitted = len(grids) == 1 and getattr(figure, "_cellstyle_widths", "content") == "content"
    for _ in range(3 if fitted else 0):
        figure.canvas.draw()
        grid, renderer, width = next(iter(grids)), figure.canvas.get_renderer(), figure.get_figwidth()
        boxes = {ax: ax.get_tightbbox(renderer) for ax in counts if ax.get_subplotspec() is not None}
        ratios = np.array(grid.get_width_ratios(), float)
        cells = (max(box.x1 for box in boxes.values()) - min(box.x0 for box in boxes.values())) / figure.dpi * ratios / ratios.sum()
        share = grid.__dict__.setdefault("_cellstyle_share", cells)
        groups, drawn, tall, fixed = np.zeros(grid.ncols), np.zeros(grid.ncols), np.zeros(grid.ncols), np.ones(grid.ncols, bool)
        for ax in boxes:
            span, box = ax.get_subplotspec().colspan, ax.get_position()
            if len(span) == 1:
                groups[span.start] = max(groups[span.start], counts[ax])
                drawn[span.start] = max(drawn[span.start], box.width * width)
                tall[span.start] = max(tall[span.start], box.height * figure.get_figheight())
                fixed[span.start] &= bool(counts[ax])
        fixed &= groups > 0
        if not fixed.any():
            return
        over = cells - drawn
        least = np.where(fixed, 0, np.minimum(share, tall + over))
        step = min(pitch, (cells.sum() - least.sum() - over[fixed].sum()) / groups[fixed].sum())
        if step < .6 * pitch and not getattr(figure, "_cellstyle_cramped", False):
            figure._cellstyle_cramped = True
            needed = 25.4 * (cells.sum() + (pitch - step) * groups[fixed].sum())
            warnings.warn(f"These panels need about {needed:.0f} mm at this text size and the figure is {25.4 * width:.0f} mm, so "
                          "labels may collide. Use two rows (cs.panels(\"ab;cd\")), a wider figure or fewer groups; "
                          "cs.check(fig) lists any overlap.", UserWarning, stacklevel=3)
        new = np.where(fixed, groups * step + over, least)
        # Other panels take the freed space, up to their first share or a 1.6:1 frame; the rest is trimmed.
        most = np.maximum(share, 1.6 * tall + over)[~fixed]
        new[~fixed] = np.clip((cells.sum() - new[fixed].sum()) * share[~fixed] / share[~fixed].sum(), least[~fixed], most)
        if getattr(figure, "_cellstyle_roles", {}).get("mode") != "presentation":
            figure.set_size_inches(width - cells.sum() + new.sum(), figure.get_figheight(), forward=False)
        grid.set_width_ratios(new)
    if fitted:
        return
    figure.canvas.draw()
    for ax in figure.axes:
        box, wanted = ax.get_position(), pitch * counts[ax]
        if wanted and box.width * figure.get_figwidth() > 1.15 * wanted:
            ax.set_box_aspect(box.height * figure.get_figheight() / wanted)
            ax.set_anchor("W")
            ax._cellstyle_packed = True


def _clear_notes(figure):
    """Fit and correlation notes that sit on data move to a free corner, else to one line above the panel."""
    notes = [text for ax in figure.axes for text in ax.texts if hasattr(text, "_cellstyle_points")]
    if not notes:
        return
    figure.canvas.draw()
    renderer = figure.canvas.get_renderer()
    for text in notes:
        ax = text.axes
        points = ax.transData.transform(text._cellstyle_points)
        others = [other.get_window_extent(renderer) for other in ax.texts if other is not text and other.get_visible()]

        def covered():
            box = text.get_window_extent(renderer)
            inside = (points[:, 0] > box.x0) & (points[:, 0] < box.x1) & (points[:, 1] > box.y0) & (points[:, 1] < box.y1)
            crossed = any(line.get_path().transformed(line.get_transform()).intersects_bbox(box, filled=False) for line in ax.lines)
            return inside.any() or crossed or any(box.overlaps(other) for other in others)

        for px, py, ha, va in ((*text.get_position(), text.get_ha(), text.get_va()), (.03, .97, "left", "top"),
                               (.97, .03, "right", "bottom"), (.97, .97, "right", "top"), (.03, .03, "left", "bottom")):
            text.set(position=(px, py), ha=ha, va=va)
            if not covered():
                break
        else:
            above = sum(1 for other in ax.texts if getattr(other, "_cellstyle_above", False))
            lines = text.get_text()
            text.set(text=", ".join(lines.split("\n")), position=(0, 1.02 + .09 * above), ha="left", va="bottom")
            if text.get_window_extent(renderer).width > ax.bbox.width:
                text.set_text(lines)  # a narrow panel keeps the note on its own lines, within its width
            text._cellstyle_above = True


def _one_legend(figure):
    """Panels that repeat the same legend share one."""
    from .figure import merge_legends
    legends = [ax.get_legend() for ax in figure.axes if ax.get_legend() is not None]
    colour = lambda handle: [*map(mpl.colors.to_hex, mpl.colors.to_rgba_array(
        handle.get_color() if hasattr(handle, "get_color") else handle.get_facecolor())), ""][0]
    keys = {(legend.get_title().get_text(), *(text.get_text() for text in legend.get_texts()),
             *map(colour, legend.legend_handles)) for legend in legends}
    if len(legends) > 1 and len(keys) == 1:
        try:
            merge_legends(figure)
        except ValueError:  # symbols differ between panels: each keeps its own legend
            pass


def style_plot(plot, *, size_mm=None, output=None, recipe=None, receipt=False, direct_labels=None, share_y=True,
               share_x=True, labels=None, widths=None, group_titles=None):
    """Style native axes or a figure, preserving its data and visual encodings.

    Text is capped at the figure's role sizes (cs.figure/cs.panels sizes, else
    manuscript), raw column names become words, a legend that covers data or
    labels moves to a free corner or outside, and crowded tick labels wrap or
    rotate. receipt=True (or a recipe) writes a JSON layout receipt beside output.
    Slide sizes (cs.figure("slide")) set text to slide sizes, thicken marks, keep 3-5 ticks, draw faint
    gridlines on the value axis and, unless direct_labels=False, name series on the data instead of a legend.
    Panels in the same row with the same y label are read as a comparison, so they get one y range and one set
    of tick labels (share_y=False keeps each panel's own range); stacked panels with the same x label likewise
    share one x range labelled at the bottom (share_x=False), and panels repeating one legend get a single legend.
    labels: "short", "full" or "lineage" for this figure (see cs.label_style).
    group_titles: an axis whose ticks are names (cell types, arms, gene sets) says what it shows, so its title is
    hidden; True keeps it (cs.group_titles(True) for every figure). Numeric axes always keep their title.
    widths: "content" (default) sizes each column of panels to its number of groups, so panels with the same
    groups stay identical and the rest take the freed space; "equal" keeps the grid as laid out.
    """
    _validate_recipe(recipe, verify=False)
    if isinstance(plot, Axes):
        figure = plot.figure
    elif isinstance(plot, Figure):
        figure = plot
    else:
        raise TypeError("plot must be a Matplotlib Axes or Figure")

    if size_mm is not None:
        if not isinstance(size_mm, Sequence) or len(size_mm) != 2 or any(
            isinstance(value, bool) or not isinstance(value, (int, float))
            or not math.isfinite(value) or value <= 0
            for value in size_mm
        ):
            raise ValueError("size_mm must contain two positive finite numbers")
    elif len(figure.axes) == 1 and not hasattr(figure, "_cellstyle_roles"):
        size_mm = (min(90, 25 + 12 * _groups(figure.axes[0])) if _groups(figure.axes[0]) else 90, 60)

    destination = _destination(output)

    if size_mm is not None:
        figure.set_size_inches(size_mm[0] / 25.4, size_mm[1] / 25.4, forward=False)
        if len(figure.axes) == 1:
            figure.set_layout_engine("constrained")
    figure.patch.set_facecolor("white")
    if labels is not None:
        if labels not in ("full", "short", "lineage"):
            raise ValueError('labels must be "full", "short" or "lineage"')
        figure._cellstyle_label_style = labels
    if widths is not None:
        if widths not in ("content", "equal"):
            raise ValueError('widths must be "content" or "equal"')
        figure._cellstyle_widths = widths
    apply_colors(figure)
    _one_legend(figure)
    roles = _figure_roles(figure)
    slide = roles["mode"] == "presentation"
    scale = roles["scale"]
    _pack_groups(figure, scale)
    family = _journal_sans()

    def fit(text, role):
        # Cap at the manuscript role and keep a 5 pt floor; smaller guide text keeps its hierarchy.
        # Slides set every text to its role, since plot helpers draw at manuscript sizes.
        text.set_fontsize(roles[role] if slide else max(5, min(text.get_fontsize(), roles[role])))
        text.set_fontfamily(family)

    for ax in figure.axes:
        for title in (ax.title, ax._left_title, ax._right_title):
            fit(title, "axes.titlesize")
        for label in (ax.xaxis.label, ax.yaxis.label):
            label.set_text(_readable(label.get_text()))
            fit(label, "axes.labelsize")
        ax.grid(False)
        if scale != 1 and not getattr(ax, "_cellstyle_scaled", False):
            _thicken(ax, scale)
        ax.tick_params(axis="both", which="both", direction="out", width=.8 * scale)
        for axis, other in ((ax.xaxis, ax.yaxis), (ax.yaxis, ax.xaxis)):
            if getattr(axis, "_cellstyle_grid", False):
                axis.grid(True, color="#E3E3E3", linewidth=.4 * scale)
                continue
            ticks = axis.get_major_ticks()
            if not ticks or ticks[0].tick1line.get_markersize() == 0:
                continue
            axis.set_tick_params(which="major", length=3 * scale)
            numeric = axis.get_scale() == "linear" and isinstance(axis.get_major_formatter(), ScalarFormatter)
            if numeric and type(axis.get_major_formatter()) is ScalarFormatter \
                    and max(abs(value) for value in axis.get_view_interval()) >= 1e4:
                axis.set_major_formatter(_Thousands())
            if axis.get_scale() == "log":
                axis.set_tick_params(which="minor", length=MODES["manuscript"]["xtick.minor.size"] * scale)
            if numeric and not slide and type(axis.get_major_locator()) is AutoLocator:
                # Whole steps of 1, 2 or 5: "0, 2, 4" reads faster than "0.0, 2.5, 5.0".
                axis.set_major_locator(MaxNLocator(nbins="auto", steps=[1, 2, 5, 10], min_n_ticks=3))
            if numeric and slide:
                # Slides: a few round values, faint gridlines along them, and no axis line to compete with the data.
                if type(axis.get_major_locator()) is AutoLocator:
                    axis.set_major_locator(MaxNLocator(nbins=4))
                axis.grid(True, color="#E3E3E3", linewidth=.4 * scale)
                axis._cellstyle_grid = True
                ax.set_axisbelow(True)
                axis.set_tick_params(which="major", length=0)
                ax.spines["left" if axis is ax.yaxis else "bottom"].set_visible(False)
        for label in ax.get_xticklabels() + ax.get_yticklabels():
            fit(label, "xtick.labelsize")
        for spine in ax.spines.values():
            spine.set_linewidth(.8 * scale)
        if "top" in ax.spines and ax.xaxis.get_ticks_position() not in ("top", "both"):
            ax.spines["top"].set_visible(False)
        if "right" in ax.spines and ax.yaxis.get_ticks_position() not in ("right", "both"):
            ax.spines["right"].set_visible(False)
        legend = ax.get_legend()
        if legend is not None:
            size = roles["legend.fontsize"] if slide else \
                max(5, min(legend.get_texts()[0].get_fontsize() if legend.get_texts() else roles["legend.fontsize"],
                           roles["legend.fontsize"]))
            if size != legend._fontsize and legend.get_visible():
                # Handle spacing is fixed when a legend is built, so rebuild it at the new size.
                labels = [t.get_text() for t in legend.get_texts()]
                original, original_labels = ax.get_legend_handles_labels()
                handles = original if original_labels == labels else legend.legend_handles
                anchor = legend._bbox_to_anchor  # stored in display units; rebuild from its own coordinates
                legend = ax.legend(handles, labels, handler_map=legend._custom_handler_map,
                                   title=legend.get_title().get_text() or None, loc=legend._loc,
                                   bbox_to_anchor=None if anchor is None else anchor._bbox,
                                   bbox_transform=None if anchor is None else anchor._transform, ncols=legend._ncols,
                                   fontsize=size, handlelength=1, handletextpad=.4, borderaxespad=.3)
            legend.set_frame_on(False)
            for label in legend.get_texts():
                label.set_fontfamily(family)
            legend.get_title().set_text(_readable(legend.get_title().get_text()))
            fit(legend.get_title(), "legend.title_fontsize")

        if direct_labels if direct_labels is not None else slide:
            from .emphasis import direct_labels as name_series
            name_series(ax)

    if share_y:
        _share_limits(figure)
    if share_x:
        _share_columns(figure)
    if group_titles is not None:
        figure._cellstyle_group_titles = group_titles
    for ax in figure.axes:
        for axis in (ax.xaxis, ax.yaxis):
            names = [label.get_text().split("\n")[0] for label in axis.get_ticklabels() if label.get_text()]
            if axis.get_scale() == "linear" and isinstance(axis.get_major_locator(), (FixedLocator, StrCategoryLocator)) and names \
                    and not any(re.fullmatch(r"[-−+]?[\d.,]+ ?%?", name) for name in names):
                axis.label.set_visible(getattr(figure, "_cellstyle_group_titles", labelfit.GROUP_TITLES))
    correct_layout(figure)
    for ax in figure.axes:
        if hasattr(ax, "_cellstyle_repel"):
            _repel(ax)
        if hasattr(ax, "_cellstyle_margin"):
            _margin(ax)
    _clear_notes(figure)
    if destination is not None:
        _save_figure(figure, destination, recipe=recipe, receipt=receipt)
    return plot


class _Thousands(ScalarFormatter):
    """Matplotlib's own tick text (precision, offsets) with thousands separators: 12000 -> 12,000."""

    def __call__(self, value, position=None):
        return re.sub(r"(?<![\d.,])\d{5,}", lambda match: f"{int(match.group()):,}", super().__call__(value, position))


def _thicken(ax, scale):
    """Scale marks and lines drawn at manuscript weight to a larger canvas, once per axes."""
    ax._cellstyle_scaled = True
    for collection in ax.collections:
        if hasattr(collection, "get_sizes") and len(collection.get_sizes()):
            collection.set_sizes(collection.get_sizes() * scale ** 2)
        collection.set_linewidths(collection.get_linewidths() * scale)
    for line in ax.lines:
        line.set_linewidth(line.get_linewidth() * scale)
        line.set_markersize(line.get_markersize() * scale)
    for patch in ax.patches:
        patch.set_linewidth(patch.get_linewidth() * scale)
    for text in [text for text in ax.texts if not getattr(text, "_cellstyle_final", False)]:
        text.set_fontsize(text.get_fontsize() * scale)
    # Legend keys drawn from proxies (e.g. a dot-size guide) must keep matching the data they encode.
    legend = ax.get_legend()
    for handle in [] if legend is None else legend.legend_handles:
        if hasattr(handle, "set_markersize"):
            handle.set_markersize(handle.get_markersize() * scale)
        elif hasattr(handle, "get_sizes") and len(handle.get_sizes()):
            handle.set_sizes(handle.get_sizes() * scale ** 2)


def _destination(output):
    if output is None:
        return None
    destination = Path(output)
    if destination.suffix.lower() not in {".pdf", ".svg", ".png"}:
        raise ValueError("output must end in .pdf, .svg, or .png")
    if not destination.parent.is_dir():
        raise FileNotFoundError(f"Output directory does not exist: {destination.parent}")
    for path in (destination, Path(str(destination) + ".cellstyle.json")):
        if path.exists() or path.is_symlink():
            raise FileExistsError(f"Output already exists: {path}")
    return destination


def _save_figure(figure, destination, *, recipe=None, receipt=False):
    _validate_recipe(recipe)
    destination = _destination(destination)
    receipt_path = Path(str(destination) + ".cellstyle.json")
    with tempfile.TemporaryDirectory(dir=destination.parent) as temporary:
        candidate = Path(temporary) / destination.name
        with theme_context("manuscript"), mpl.rc_context({"savefig.bbox": None, "svg.fonttype": "none"}):
            inspection = check_plot(figure)
            figure.savefig(candidate, dpi=300)
        artifact = _artifact_dimensions(candidate)
        record = {"schema": "cellstyle-save-1", "asset_sha256": hashlib.sha256(candidate.read_bytes()).hexdigest(),
                   "source_provenance": recipe.to_record(destination.parent.resolve()) if recipe is not None else "not supplied",
                   "inspection": inspection, "artifact": artifact,
                   "inspection_scope": "canvas geometry before export; saved-file dimensions when supported"}
        candidate_receipt = Path(temporary) / "report.json"
        candidate_receipt.write_text(json.dumps(record, indent=2, allow_nan=False) + "\n")
        receipt = receipt or recipe is not None
        created = []
        try:
            for source, target in ((candidate, destination), (candidate_receipt, receipt_path))[:2 if receipt else 1]:
                with target.open("xb") as stream:
                    created.append(target)
                    with source.open("rb") as input_stream:
                        shutil.copyfileobj(input_stream, stream)
        except Exception:
            for path in created:
                path.unlink()
            raise
    if inspection['diagnostics']:
        codes = sorted({d["code"] for d in inspection["diagnostics"]})
        warnings.warn(f"CellStyle saved {destination.name} with {len(inspection['diagnostics'])} "
                      f"layout issue(s): {', '.join(codes)}.", UserWarning, stacklevel=3)


def _artifact_dimensions(path):
    kind = path.suffix[1:].lower()
    if kind == "png":
        from PIL import Image
        with Image.open(path) as image:
            return {"format": kind, "width_px": image.width, "height_px": image.height,
                    "dpi": list(image.info.get("dpi", ())) }
    if kind in ("svg", "pdf"):
        from .export import measure_panel
        try:
            return {"format": kind, **measure_panel(path)}
        except (ImportError, ValueError) as exc:
            return {"format": kind, "inspection": "unverified", "reason": str(exc)}
    return {"format": kind, "inspection": "unverified"}


def restyle(figure, **options):
    """Restyle a figure drawn with plain Matplotlib, seaborn or Scanpy, without touching its plotting code:
    the cellstyle look and sizes, readable axis names, fitted labels, placed legends and the project theme's
    colours for every labelled group. Takes the options of cs.style_plot (size_mm=, output=, labels=, ...).
    A group whose marks cannot be recoloured safely (seaborn box and violin plots, Scanpy) keeps its colours in the
    data and the legend alike, and is named in a warning."""
    result = style_plot(figure, **options)
    found, unverified = conflicts(figure if isinstance(figure, Figure) else figure.figure)
    left = list(dict.fromkeys([label for _, label, *_ in found] + [label for _, label in unverified]))
    if left:
        warnings.warn(f"cs.restyle left {', '.join(left)} in the colours they were drawn in: their marks cannot be "
                      "recoloured safely or their colours cannot be read, and recolouring the legend alone would "
                      "misreport the data. Pass the theme colours when plotting (palette=cs.project()['colors']; "
                      "saturation=1 in seaborn). cs.check(fig) lists them.", UserWarning, stacklevel=2)
    return result
