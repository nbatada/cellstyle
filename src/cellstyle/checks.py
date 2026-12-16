"""Bounded, rendered figure checks; never infer scientific meaning."""
import hashlib
import json
import re
from pathlib import Path
import numpy as np
from matplotlib.axes import Axes
from matplotlib.container import BarContainer
from matplotlib.ticker import ScalarFormatter
from matplotlib.collections import PathCollection
from matplotlib.container import BarContainer, ErrorbarContainer
from matplotlib.figure import Figure
from matplotlib.text import Text

from .group_labels import _GroupLabels
from .project import _names, conflicts
from .stats import MAX_REPLICATES
from .layout import _legend_covers_labels, _legend_covers_data, _ticklabels, _labels_overlap


_RAINBOW = {'jet', 'rainbow', 'hsv', 'gist_rainbow', 'nipy_spectral', 'gist_ncar', 'turbo'}


_P_TEXT = re.compile(r'^\s*(\*{1,4}|n\.?s\.?|(adj(usted)?\.?\s*)?[pP](\s*adj\.?|\s*value)?\s*[=<\u2264]\s*[\d.]+.*)\s*$')


def _many_observations(ax):
    """A violin (a smoothed distribution of many values) or more than MAX_REPLICATES points at one group tick."""
    # Smooth outlines on an axis of group names are violins; a band along a numeric axis (a fitted curve's
    # confidence interval) is not a count of observations.
    if (_names(ax.xaxis) or _names(ax.yaxis)) and any(type(c).__name__ in ('PolyCollection', 'FillBetweenPolyCollection') and
           max((len(p.vertices) for p in c.get_paths()), default=0) > 40 for c in ax.collections):
        return True
    points = [np.asarray(c.get_offsets(), dtype=float).reshape(-1, 2) for c in ax.collections if isinstance(c, PathCollection)]
    if not points or not _names(ax.xaxis):
        return False
    x = np.rint(np.concatenate(points)[:, 0])
    return len(x) > 0 and np.unique(x, return_counts=True)[1].max() > MAX_REPLICATES


def check_plot(plot):
    """Inspect a rendered figure and return a JSON-ready report: status PASS, WARN or PARTIAL, and diagnostics
    that each carry a code and a message saying how to fix it. Nothing is changed. Also available as cs.check.
    PARTIAL means something could not be verified, such as theme colours listed in unverified_colours.

    PASS means only that the listed checks found no issue. It is not scientific,
    accessibility, exported-font, or journal acceptance. Drawing can run the
    figure's existing layout engine, as a normal canvas draw does.
    """
    figure = plot.figure if isinstance(plot, Axes) else plot
    if not isinstance(figure, Figure):
        raise TypeError('plot must be a Matplotlib Axes or Figure')
    report = {'schema': 'cellstyle-plot-check-1', 'status': 'PARTIAL',
              'size_mm': (figure.get_size_inches() * 25.4).tolist(),
              'diagnostics': [], 'coverage': {'checked': [], 'limitations': [
                  'Scientific meaning, units, denominators and statistical validity are not inferred.',
                  'Font substitution, glyph appearance and accessibility require separate review.',
                  'Mark clipping, annotation collisions and marker-edge overlap are not checked.']}}
    if not hasattr(figure.canvas, 'get_renderer'):
        report['coverage']['limitations'].append('Canvas does not expose a renderer; geometry was not inspected.')
        return report
    figure.canvas.draw()
    renderer = figure.canvas.get_renderer()
    drawn = []
    original = renderer.draw_text

    def record(*args, **kwargs):
        artist = kwargs.get('mtext')
        if artist is not None and artist.get_text().strip() and artist.get_alpha() != 0 and artist not in drawn:
            drawn.append(artist)
        return original(*args, **kwargs)

    renderer.draw_text = record
    try:
        figure.canvas.draw()
    finally:
        renderer.draw_text = original
    report['coverage']['checked'].append('Bounds of text emitted by the canvas renderer')
    legends = [legend for legend in [*(ax.get_legend() for ax in figure.axes), *figure.legends] if legend is not None]
    outside = False
    for text in drawn:
        box = text.get_window_extent(renderer)
        if (box.x0 < figure.bbox.x0 - 1 or box.y0 < figure.bbox.y0 - 1 or
                box.x1 > figure.bbox.x1 + 1 or box.y1 > figure.bbox.y1 + 1):
            if any(text in legend.get_texts() or text is legend.get_title() for legend in legends):
                # A legend placed beside the panel (Scanpy's default) is kept by bbox_inches="tight", as Scanpy saves,
                # but cropped on a fixed canvas: not an error, never a PASS.
                outside = True
                note = 'A legend lies outside the canvas: it is kept only when saved with bbox_inches="tight".'
                if note not in report['coverage']['limitations']:
                    report['coverage']['limitations'].append(note)
                continue
            report['diagnostics'].append({'code': 'TEXT_OUTSIDE_CANVAS', 'text': text.get_text(),
                'message': 'Text extends beyond the canvas; move it or increase size_mm.'})
    unsupported = outside

    def warn(code, axes, message):
        report['diagnostics'].append({'code': code, 'message': message} | ({} if axes is None else {'axes': axes}))

    for index, ax in enumerate(figure.axes):
        if not ax.get_visible():
            continue
        for layer in ax.artists:
            if isinstance(layer, _GroupLabels) and layer.get_visible():
                for label in layer.report:
                    if label["overlaps_previous"] or label["outside_panel"]:
                        report["diagnostics"].append({
                            "code":"GROUP_LABEL_FIT", "axes":index, "text":label["label"],
                            "message":"Group label intersects another group label or exceeds the panel."
                        })
                if "Adaptive group label fit" not in report["coverage"]["checked"]:
                    report["coverage"]["checked"].append("Adaptive group label fit")
        if ax.name != 'rectilinear':
            unsupported = True
            report['coverage']['limitations'].append(f'Axes {index}: {ax.name} tick and legend checks unsupported.')
            continue
        if getattr(ax, '_colorbar', None) is not None:
            continue
        for axis_name, axis in [('x', ax.xaxis), ('y', ax.yaxis)]:
            if ax.axison and axis.get_visible() and _labels_overlap(_ticklabels(axis), renderer):
                report['diagnostics'].append({'code': 'TICK_LABEL_OVERLAP', 'axes': index,
                    'message': f'{axis_name} tick labels overlap; increase size_mm or adjust label placement.'})
        # Bars of means with error bars hide the distribution and n (Weissgerber et al. 2015, PLoS Biol 13:e1002128).
        if (any(isinstance(c, BarContainer) for c in ax.containers)
                and any(isinstance(c, ErrorbarContainer) for c in ax.containers)
                and not any(isinstance(c, PathCollection) and len(c.get_offsets()) for c in ax.collections)):
            report['diagnostics'].append({'code': 'BARS_HIDE_OBSERVATIONS', 'axes': index,
                'message': 'Bars with error bars hide the observations; show every point (cs.plot) or state n per group.'})
        legend = ax.get_legend()
        if legend is not None and legend.get_visible():
            box = legend.get_window_extent(renderer)
            for target_index, target in enumerate(figure.axes):
                if target.get_visible() and _legend_covers_labels(target, box, renderer):
                    report['diagnostics'].append({'code': 'LEGEND_COVERS_LABEL', 'axes': index,
                        'message': f'Legend overlaps an axis label, tick or title in axes {target_index}; reserve space outside the labels.'})
                if target.get_visible() and target.name == 'rectilinear' and _legend_covers_data(target, box):
                    report['diagnostics'].append({'code': 'LEGEND_COVERS_DATA', 'axes': index,
                        'message': f'Legend covers supported data marks in axes {target_index}; reserve space outside the panel.'})
    quantities = {}
    for index, ax in enumerate(figure.axes):
        if not ax.get_visible() or ax.name != 'rectilinear' or getattr(ax, '_colorbar', None) is not None:
            continue
        legend = ax.get_legend()
        if legend is not None and legend.get_visible() and len({str(handle.get_facecolor() if hasattr(handle, 'get_facecolor')
                                                                    else handle.get_color()) for handle in legend.legend_handles}) > 8:
            warn('TOO_MANY_COLOURS', index, 'More than eight colours in one legend cannot be told apart reliably; '
                 'label groups on the data, use highlight= or facet.')
        for artist in [*ax.images, *ax.collections]:
            if artist.get_array() is not None and artist.get_cmap().name.removesuffix('_r') in _RAINBOW:
                warn('RAINBOW_COLORMAP', index, f'Colormap {artist.get_cmap().name} is not perceptually uniform and '
                     'fails for colour-blind readers; use the cellstyle default, viridis or a diverging map.')
        for bars in ax.containers:
            if isinstance(bars, BarContainer) and len(bars):
                vertical = bars.orientation != 'horizontal'
                axis_low = min(ax.get_ylim() if vertical else ax.get_xlim())
                if (ax.get_yscale() if vertical else ax.get_xscale()) == 'linear' and axis_low > 0:
                    warn('BAR_NOT_FROM_ZERO', index, 'Bar length encodes the value, so the value axis must start at zero; '
                         'start at zero or draw points instead.')
        if getattr(ax, 'cellstyle_stats', None) is None and any(_P_TEXT.match(t.get_text()) for t in ax.texts if t.get_visible()):
            # A P value cellstyle did not compute: what was tested, and on which n, cannot be read from the figure.
            if _many_observations(ax):
                warn('P_VALUE_FROM_CELLS', index, 'A P value is drawn over a distribution of many observations (a violin, '
                     f'or more than {MAX_REPLICATES} points per group): it usually comes from testing cells, which are not '
                     'independent. Test one value per donor (cs.plot(..., compare=True, unit=...)).')
            else:
                unsupported = True
                report['coverage']['limitations'].append(f'Axes {index}: P values drawn by hand; the test and its n are not verified.')
        if getattr(ax, '_cellstyle_tracks', 0) > 6:
            warn('TOO_MANY_TRACKS', index, 'More than six annotation tracks; make the main grouping the split and '
                 'drop tracks the text does not discuss.')
        if ax.yaxis.label.get_text() and isinstance(ax.yaxis.get_major_formatter(), ScalarFormatter):
            quantities.setdefault((ax.yaxis.label.get_text(), ax.get_yscale()), []).append((index, ax.get_ylim()))
    for (label, _), members in quantities.items():
        if len({tuple(np.round(limits, 9)) for _, limits in members}) > 1:
            warn('SAME_QUANTITY_DIFFERENT_LIMITS', members[0][0], f'Panels {[i for i, _ in members]} show "{label}" on '
                 'different y ranges; give them one range (cs.style_plot does for panels in a row) or say so in the legend.')
    # The words only: an annotation's leader line is not text.
    boxes = [(text, Text.get_window_extent(text, renderer)) for text in drawn
             if text.get_rotation() % 90 == 0 and all(ax.name == 'rectilinear' for ax in figure.axes)]
    for i, (first, a) in enumerate(boxes):
        hit = next((second for second, b in boxes[i + 1:]
                    if min(a.x1, b.x1) - max(a.x0, b.x0) > 1 and min(a.y1, b.y1) - max(a.y0, b.y0) > 1), None)
        if hit is not None:
            warn('TEXT_OVERLAP', None, f'"{first.get_text()[:30]}" overlaps "{hit.get_text()[:30]}"; enlarge the figure, '
                 'use fewer panels per row or shorten the text.')
            break
    for text in drawn:
        if text.get_fontsize() < 5:
            warn('TEXT_TOO_SMALL', None, f'"{text.get_text()[:30]}" is {text.get_fontsize():.1f} pt; print needs at least 5 pt. '
                 'Enlarge the figure or shorten the text.')
            break
    found, unverified = conflicts(figure)
    for index, label, drawn, expected in found:
        warn('THEME_COLOUR_CONFLICT', index, f'"{label}" is drawn in {drawn} but the project theme (cellstyle.json) '
             f'gives it {expected}. Call cs.restyle(fig), or pass the theme colour when plotting.')
    # A theme colour the checker cannot read is never reported as matching: the status is at best PARTIAL.
    report['unverified_colours'] = [{'axes': index, 'label': label} for index, label in unverified]
    if unverified:
        unsupported = True
        report['coverage']['limitations'].append('Theme colours not verified (marks unreadable or legend entries without '
            'their marks): ' + ', '.join(f'"{label}" in ' + ('the figure legend' if index is None else f'axes {index}') for index, label in unverified) + '.')
    report['coverage']['checked'].extend(['Legend colour count, rainbow colormaps, bar baselines, annotation tracks, '
                                          'shared-quantity y ranges, minimum text size, overlap between upright or vertical texts','Bars with error bars but no observations',
        'Visible rectilinear major tick-label overlap',
        'Axes legends against labels, scatter centres, lines and patch paths'])
    if figure.legends:
        unsupported = True
        report['coverage']['limitations'].append('Figure-level legend overlap is not inspected.')
    report['status'] = 'WARN' if report['diagnostics'] else 'PARTIAL' if unsupported else 'PASS'
    return report


def check_saved_plot(path):
    """Read a save receipt only if its figure bytes still match; not authentication."""
    path = Path(path)
    receipt = json.loads(Path(str(path) + '.cellstyle.json').read_text())
    if receipt.get('schema') != 'cellstyle-save-1':
        raise ValueError('Unsupported save receipt schema')
    if receipt.get('asset_sha256') != hashlib.sha256(path.read_bytes()).hexdigest():
        raise ValueError('Saved figure changed; the layout report is stale. Re-export or review the edited artifact.')
    from .provenance import source_freshness
    receipt['freshness'] = source_freshness(receipt.get('source_provenance'), path.parent.resolve())
    return receipt
