"""cs.restyle: make a figure drawn with Matplotlib, seaborn or Scanpy paper- or slide-ready in one call, the
Python side of R's restyle(p, target). Colours the user chose are kept; groups drawn in a library's default
colours get the same colour in every figure (cellstyle.json first, then the session); labels and legends are
fitted at the final size."""
import math
import re
import textwrap
import warnings
from collections import Counter

import numpy as np
from matplotlib.collections import PathCollection
from matplotlib.colors import to_hex, to_rgb, to_rgba_array
from matplotlib.figure import Figure
from matplotlib.layout_engine import ConstrainedLayoutEngine
from matplotlib.patches import Rectangle
from matplotlib.patheffects import withStroke

from .figure import _SLIDE
from .layout import _correct_axes_layout, _warn_if_clipped
from adjustText import adjust_text
from .project import _at_ticks, _hex, _lab, _look, _names, conflicts, group_colours, library_default, project
from .styling import _destination, _groups, _readable, _save_figure, style_plot
from .theme import text_sizes

PAPER_MAX_MM = 180  # a two-column figure
_EMBEDDING = re.compile(r"^(x_)?(umap|tsne|t-sne|phate|fdl|fa|draw_graph_fr|draw_graph|diffmap|dc|pca|pc)[ _.-]?[12]$")


def _plain(colour):
    """White, black and greys carry no group: edges, medians, missing values."""
    return np.hypot(*_lab(np.array(to_rgb(colour)))[1:]) < 3


def _fills(ax):
    return {to_hex(c[:3]) for artist in [*ax.collections, *ax.patches] if getattr(artist, "get_array", lambda: None)() is None
            for c in to_rgba_array(artist.get_facecolor()) if c[-1] and not _plain(c[:3])}


def _embedding(ax):
    labels = [label.get_text().lower().replace(" ", "") for label in (ax.xaxis.label, ax.yaxis.label)]
    points = sum(len(c.get_offsets()) for c in ax.collections if isinstance(c, PathCollection))
    return all(_EMBEDDING.match(label) for label in labels) or (not any(labels) and not len(ax.get_xticks()) and points >= 100)


def _on_data(ax):
    """(text, colour) for group names Scanpy writes on an embedding (legend_loc="on data"): the colour most of the
    points nearest each name are drawn in."""
    points = [c for c in ax.collections if isinstance(c, PathCollection) and len(c.get_offsets()) >= 20 and c.get_array() is None]
    texts = [t for t in ax.texts if t.get_transform() == ax.transData and t.get_text() and not getattr(t, "_cellstyle_final", False)]
    if len(points) != 1 or len(texts) < 2:
        return []
    xy, faces = np.asarray(points[0].get_offsets()), to_rgba_array(points[0].get_facecolor())
    if len(faces) != len(xy):
        return []
    pairs = []
    for text in texts:
        nearest = np.argsort(np.hypot(*(xy - text.get_position()).T))[:25]
        pairs.append((text, Counter(to_hex(faces[i][:3]) for i in nearest).most_common(1)[0][0]))
    return pairs


def _encodings(figure):
    """(axes, [(group, colour as drawn)]) for every way the figure ties names to colours: a legend, ticks whose
    marks carry one colour each, or names written on the data."""
    found = []
    for ax in figure.axes:
        legend = ax.get_legend()
        if legend is not None:
            found.append(([ax], [(t.get_text(), _hex(_look(h))) for h, t in zip(legend.legend_handles, legend.get_texts())]))
        ticks = [name for axis in (ax.xaxis, ax.yaxis) for name, _ in _names(axis)]
        drawn = {name: {c for c in colours if not _plain(c)} for name, colours in _at_ticks(ax).items()}
        if len(ticks) > 1 and all(len(drawn.get(name, ())) == 1 for name in ticks):
            found.append(([ax], [(name, next(iter(drawn[name]))) for name in ticks]))
        on_data = _on_data(ax)
        if on_data:
            found.append(([ax], [(text.get_text(), colour) for text, colour in on_data]))
    found += [(figure.axes, [(t.get_text(), _hex(_look(h))) for h, t in zip(legend.legend_handles, legend.get_texts())])
              for legend in figure.legends]
    return [(axes, pairs) for axes, pairs in found if pairs and all(c for _, c in pairs)]


def _swap(colours, mapping):
    rgba = to_rgba_array(colours).copy()
    for row in rgba:
        new = mapping.get(to_hex(row[:3]))
        if new is not None:
            row[:3] = to_rgb(new)
    return rgba


def _repaint(artist, mapping):
    if hasattr(artist, "set_markerfacecolor"):
        for get, set_ in (("get_color", "set_color"), ("get_markerfacecolor", "set_markerfacecolor"), ("get_markeredgecolor", "set_markeredgecolor")):
            colour = getattr(artist, get)()
            if not isinstance(colour, str) or colour not in ("none", "auto"):
                getattr(artist, set_)(to_hex(_swap(colour, mapping)[0], keep_alpha=True))
        return
    if getattr(artist, "get_array", lambda: None)() is not None:
        return
    for get, set_ in (("get_facecolor", "set_facecolor"), ("get_edgecolor", "set_edgecolor")):
        if hasattr(artist, get) and len(to_rgba_array(getattr(artist, get)())):
            swapped = _swap(getattr(artist, get)(), mapping)
            getattr(artist, set_)(swapped if len(swapped) > 1 else swapped[0])


def _recolour(figure):
    """Groups drawn in a library's default colours get their project or session colour; any other palette was
    chosen by the user and stays. A colour stands for a group only where it is unambiguous: one colour per name,
    and every filled mark in the panel drawn in one of them. Otherwise the panel is left as drawn."""
    for axes, pairs in _encodings(figure):
        names, drawn = [n for n, _ in pairs], [c for _, c in pairs]
        if len(set(drawn)) != len(drawn) or len(set(names)) != len(names):
            continue
        if not library_default(drawn):
            # A palette the plot chose wins over cellstyle.json, as in R: the panel keeps its colours.
            # cellstyle's own plots record a chosen palette themselves (keeps_palette).
            drawn_by_cellstyle = any(hasattr(a, "_cellstyle_group") for ax in axes for a in [*ax.collections, *ax.patches])
            if not all(_plain(c) for c in drawn) and not drawn_by_cellstyle:
                for ax in axes:
                    ax._cellstyle_explicit = True
            continue
        if any(getattr(ax, "_cellstyle_explicit", False) or not _fills(ax) <= set(drawn) for ax in axes):
            continue
        wanted = group_colours(names)
        mapping = {old: wanted[name] for name, old in pairs}
        for ax in axes:
            legends = [ax.get_legend()] if ax.get_legend() is not None else []
            for artist in [*ax.collections, *ax.patches, *ax.lines, *(h for legend in legends for h in legend.legend_handles)]:
                _repaint(artist, mapping)
            ax._cellstyle_keyed = getattr(ax, "_cellstyle_keyed", {}) | {name: wanted[name] for name in names}
        if len(axes) > 1:
            for legend in figure.legends:
                for handle in legend.legend_handles:
                    _repaint(handle, mapping)


def _key_length(handles, size):
    """Legend key length, in font sizes, that holds the largest symbol: big dots must not run into their names."""
    widths = [np.sqrt(max(h.get_sizes(), default=0)) for h in handles if isinstance(h, PathCollection)]
    widths += [h.get_markersize() for h in handles if hasattr(h, "get_markersize")]
    return max([1, *(w / size for w in widths)])


def _legend_from(legend, figure, rows=None, **where):
    """A figure legend with the symbols, names and text size of this one, its title wrapped to the names' width.
    rows: one row per sub-legend (seaborn writes the hue and size titles as entries), else rows of up to `rows`."""
    handles, texts = list(legend.legend_handles), [t.get_text() for t in legend.get_texts()]
    title, size = legend.get_title().get_text(), legend.get_texts()[0].get_fontsize()
    title = textwrap.fill(title, max(max(map(len, texts)), 10), break_long_words=False) if title else None
    options = dict(title=title, fontsize=size, title_fontsize=size, frameon=False, handlelength=_key_length(handles, size),
                   handletextpad=.4, columnspacing=1, borderaxespad=.2, alignment="left")
    if rows is not None:
        # Matplotlib fills columns first: order the entries so each row reads left to right.
        heads = [i for i, h in enumerate(handles) if not h.get_visible() or (isinstance(h, PathCollection) and not len(h.get_sizes()))]
        starts = heads if heads and heads[0] == 0 and len(heads) > 1 else list(range(0, len(texts), rows))
        lines = [list(zip(handles, texts))[a:b] for a, b in zip(starts, [*starts[1:], len(texts)])]
        width = max(map(len, lines))
        blank = (Rectangle((0, 0), 0, 0, visible=False), "")
        lines = [line + [blank] * (width - len(line)) for line in lines]
        entries = [line[column] for column in range(width) for line in lines]
        handles, texts = [h for h, _ in entries], [t for _, t in entries]
        options["ncols"] = width
    return figure.legend(handles, texts, **options, **where)


def _order_legends(figure):
    """Legend entries follow the first order list in cellstyle.json that names them all."""
    orders = project().get("order", {}).values()
    for ax in figure.axes:
        legend = ax.get_legend()
        if legend is None:
            continue
        labels = [t.get_text() for t in legend.get_texts()]
        order = next((o for o in orders if set(labels) <= set(o)), None)
        if order is None or [l for l in order if l in labels] == labels:
            continue
        handles = dict(zip(labels, legend.legend_handles))
        wanted = [l for l in order if l in labels]
        ax.legend([handles[l] for l in wanted], wanted, title=legend.get_title().get_text() or None, loc=legend._loc,
                  bbox_to_anchor=None if legend._bbox_to_anchor is None else legend._bbox_to_anchor._bbox,
                  bbox_transform=None if legend._bbox_to_anchor is None else legend._bbox_to_anchor._transform)


def _redundant_legends(figure):
    """A legend that repeats the names on an axis says nothing new."""
    for ax in figure.axes:
        legend = ax.get_legend()
        if legend is not None:
            labels = {t.get_text() for t in legend.get_texts()}
            if any(labels == {name for name, _ in _names(axis)} for axis in (ax.xaxis, ax.yaxis)):
                legend.remove()


def _place_legend(figure):
    """A one-panel legend outside the panel stays at the side (in columns if too tall) unless a legend below, in rows,
    leaves a panel more than 15% larger, as in R."""
    axes = [ax for ax in figure.axes if getattr(ax, "_colorbar", None) is None]
    if len(axes) != 1 or axes[0].get_legend() is None or not isinstance(figure.get_layout_engine(), ConstrainedLayoutEngine):
        return
    ax, legend = axes[0], axes[0].get_legend()
    figure.canvas.draw()
    renderer = figure.canvas.get_renderer()
    box = legend.get_window_extent(renderer)
    if ax.bbox.contains(box.x0, box.y0) and ax.bbox.contains(box.x1, box.y1):
        return  # inside, in a free corner
    side = ax.bbox.width * ax.bbox.height
    legend.set_visible(False)
    columns, below = len(legend.get_texts()), None
    while columns:
        if below is not None:
            below.remove()
        below = _legend_from(legend, figure, rows=columns, loc="outside lower center")
        figure.canvas.draw()
        width = below.get_window_extent(renderer).width
        if width <= .95 * figure.bbox.width or columns == 1:
            break
        columns = max(1, min(columns - 1, math.floor(columns * .9 * figure.bbox.width / width)))
    if ax.bbox.width * ax.bbox.height > 1.15 * side:
        legend.remove()
        return
    below.remove()
    legend.set_visible(True)
    title = legend.get_title().get_text()
    if title:
        legend.get_title().set_text(textwrap.fill(title, max(10, *(len(t.get_text()) for t in legend.get_texts())), break_long_words=False))
    if box.height > .95 * figure.bbox.height:
        ax.legend(legend.legend_handles, [t.get_text() for t in legend.get_texts()], title=legend.get_title().get_text() or None,
                  loc=legend._loc, bbox_to_anchor=legend._bbox_to_anchor, fontsize=legend.get_texts()[0].get_fontsize(),
                  frameon=False, handlelength=1, handletextpad=.4, ncols=math.ceil(box.height / (.95 * figure.bbox.height)))


def _fit_canvas(figure, margin_mm=1):
    """Figures laid out by hand (Scanpy's dot plots, violins and panel grids) keep their arrangement; the panels
    are moved and scaled so every label sits inside the canvas without leaving empty margins."""
    laid_out = all(ax.get_subplotspec() is not None and ax.get_subplotspec().get_gridspec().figure is not None for ax in figure.axes)
    if (isinstance(figure.get_layout_engine(), ConstrainedLayoutEngine) and laid_out) or not figure.axes:
        return False
    figure.set_layout_engine(None)
    for _ in range(4):
        figure.canvas.draw()
        renderer = figure.canvas.get_renderer()
        # A panel's legend and labels must not reach into the next panel in its row: that panel's neighbour narrows.
        tight = {ax: ax.get_tightbbox(renderer) for ax in figure.axes if ax.get_visible()}
        moved = False
        for left in tight:
            for right in tight:
                a, b = left.get_position(), right.get_position()
                if a.x0 < b.x0 and min(a.y1, b.y1) > max(a.y0, b.y0) and a.x1 <= b.x0 + 1e-6:
                    over = (tight[left].x1 + renderer.points_to_pixels(4) - tight[right].x0) / figure.bbox.width
                    if over > .002 and a.width - over > .05:
                        left.set_position([a.x0, a.y0, a.width - over, a.height])
                        moved = True
        if moved:
            continue
        content = figure.get_tightbbox(renderer)  # inches
        boxes = [ax.get_position() for ax in figure.axes]
        width, height = figure.get_size_inches()
        a = np.array([min(b.x0 for b in boxes) * width, min(b.y0 for b in boxes) * height,
                      max(b.x1 for b in boxes) * width, max(b.y1 for b in boxes) * height])
        m = margin_mm / 25.4
        target = np.array([m + a[0] - content.x0, m + a[1] - content.y0,
                           width - m - (content.x1 - a[2]), height - m - (content.y1 - a[3])])
        if np.abs(target - a).max() < .01:
            return True
        if target[2] - target[0] < .2 * width or target[3] - target[1] < .2 * height:
            warnings.warn("The labels need most of the canvas: give the figure a larger size_mm.", UserWarning, stacklevel=3)
            return True
        sx, sy = (target[2] - target[0]) / (a[2] - a[0]), (target[3] - target[1]) / (a[3] - a[1])
        for ax, b in zip(figure.axes, boxes):
            x0, y0 = target[0] + (b.x0 * width - a[0]) * sx, target[1] + (b.y0 * height - a[1]) * sy
            ax.set_position([x0 / width, y0 / height, b.width * sx, b.height * sy])
    return True


def restyle(figure, target="paper", *, size_mm=None, print_mm=None, **options):
    """Make an existing figure (Matplotlib, seaborn, Scanpy) paper- or slide-ready in one call, as R's
    restyle(p, target): the cellstyle look at its final size, the same colour for each group in every figure, and
    labels and legends fitted to that size.

    target: "paper" (8 pt text, 0.8 pt axes; a multi-panel figure at most 180 mm wide) or "slide" (18 pt,
    300 x 150 mm, heavier lines). size_mm: (width, height) of the saved canvas. print_mm: the width the figure will
    be printed at, when the canvas is saved larger and shrunk later: text and lines are drawn size_mm / print_mm
    times larger so they print at their sizes.
    Colours: a palette the plot chose is kept, also for groups cellstyle.json names (as in R). Groups drawn in a library's default colours take their
    cellstyle.json colour, else the colour the group got earlier in this session (cs.group_colours), else a new
    one; legends follow cellstyle.json's order. A group whose colour cannot be tied to its marks keeps its colours
    in the data and the legend alike, and is named in a warning.
    Fitting: tick labels wrap or rotate only where they collide; a legend outside one panel goes at the side or
    below, whichever leaves the larger panel; a legend repeating an axis is dropped; embedding axes lose their
    numbers; names written on an embedding are set at annotation size and moved apart.
    Other options are cs.style_plot's (output=, labels=, group_titles=, ...)."""
    figure = figure if isinstance(figure, Figure) else figure.figure
    if target not in ("paper", "slide"):
        raise ValueError('target must be "paper" or "slide"')
    single = len([ax for ax in figure.axes if getattr(ax, "_colorbar", None) is None]) == 1
    width = figure.get_figwidth() * 25.4
    if size_mm is None and target == "slide":
        size_mm = (300, 150)
    elif size_mm is None and print_mm is not None:
        size_mm = tuple(figure.get_size_inches() * 25.4)
    elif size_mm is None and not single and width > PAPER_MAX_MM:
        size_mm = (PAPER_MAX_MM, figure.get_figheight() * 25.4 * PAPER_MAX_MM / width)
    elif size_mm is None and single and _embedding(figure.axes[0]):
        size_mm = (60, 60) if figure.axes[0].get_legend() is None else (90, 60)
    if target == "slide":
        figure._cellstyle_roles = _SLIDE["sizes"] | {"scale": _SLIDE["scale"], "mode": "presentation"}
    else:
        k = 1 if print_mm is None else size_mm[0] / print_mm
        figure._cellstyle_roles = text_sizes(8 * k) | {"scale": k, "mode": "manuscript", "exact": True}
        for ax in figure.axes:
            ax._cellstyle_scaled = True  # marks were drawn for this canvas: only text and axis lines follow print_mm
    if size_mm is not None and not single:
        figure.set_size_inches(size_mm[0] / 25.4, size_mm[1] / 25.4, forward=False)
        size_mm = None
    for ax in figure.axes:
        if _embedding(ax):
            ax.set_xticks([])
            ax.set_yticks([])
        # Tick labels are rotated only where they collide at the final size (fitted below), not by habit.
        ax.tick_params(axis="x", labelrotation=0)
        for label in ax.get_xticklabels():
            label.set(rotation=0, ha="center", rotation_mode="default")
        if " " not in ax.get_title() and ax.get_title():
            ax.set_title(_readable(ax.get_title()))
    _recolour(figure)
    _redundant_legends(figure)
    _order_legends(figure)
    if single and size_mm is None:
        # Each named group gets room for its longest name at tick size (about .55 em per character), at least 12 mm.
        ax, groups = figure.axes[0], _groups(figure.axes[0])
        longest = max((len(t.get_text()) for t in ax.get_xticklabels()), default=0)
        pitch = max(12, .55 * longest * figure._cellstyle_roles["xtick.labelsize"] / 72 * 25.4 + 2)
        size_mm = (min(90, 25 + pitch * groups) if groups else 90, 60)
    destination = _destination(options.pop("output", None))
    saving = {key: options.pop(key) for key in ("recipe", "receipt") if key in options}
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", "There are no gridspecs with layoutgrids")  # Scanpy's grids: fitted below
        warnings.filterwarnings("ignore", "CellStyle layout still has clipped")  # checked once the figure is fitted
        result = style_plot(figure, size_mm=size_mm, **options)
    roles = figure._cellstyle_roles
    names = {ax: [text for text, _ in _on_data(ax)] for ax in figure.axes if _embedding(ax)}
    # Text the plot wrote itself (group brackets, notes) at tick size; small side axes (Scanpy's dot-size and colour
    # guides) are legends, so their text takes the legend size.
    area = {ax: ax.get_position().width * ax.get_position().height for ax in figure.axes}
    for ax in figure.axes:
        guide = area[ax] < .15 * max(area.values())
        for text in ax.texts:
            if not getattr(text, "_cellstyle_final", False):
                text.set_fontsize(roles["legend.fontsize" if guide else "xtick.labelsize"])
        if guide:
            ax.title.set_fontsize(roles["legend.title_fontsize"])
            ax.tick_params(labelsize=roles["legend.fontsize"])
    for text in sum(names.values(), []):
        text.set_fontsize(roles["annotation"] * (1.25 if target == "slide" else 1))
        text.set_path_effects([withStroke(linewidth=1.5 * roles["scale"], foreground="white")])  # readable on any colour
    _place_legend(figure)
    panels = [ax for ax in figure.axes if ax.get_visible() and ax.name == "rectilinear" and getattr(ax, "_colorbar", None) is None]
    if _fit_canvas(figure):
        # Figures laid out by hand get their tick labels fitted at the panel sizes they end up with.
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", "CellStyle layout still has clipped")
            for ax in panels:
                _correct_axes_layout(figure, ax)
        _fit_canvas(figure)
    figure.canvas.draw()
    for ax in panels:
        _warn_if_clipped(figure, ax, figure.canvas.get_renderer())
    for ax, texts in names.items():
        if texts:
            # Names stay on their groups: only names that collide move, as little as needed.
            figure.canvas.draw()
            adjust_text(texts, ax=ax, expand=(1.05, 1.1), force_text=(.2, .3), force_explode=(0, 0), force_pull=(.05, .05),
                        arrowprops=dict(arrowstyle="-", color="#777777", lw=.5))
    found, unverified = conflicts(figure)
    left = list(dict.fromkeys([label for _, label, *_ in found] + [label for _, label in unverified]))
    if left:
        warnings.warn(f"cs.restyle left {', '.join(left)} in the colours they were drawn in: their marks cannot be "
                      "recoloured safely or their colours cannot be read, and recolouring the legend alone would "
                      "misreport the data. Pass the theme colours when plotting (palette=cs.project()['colors']; "
                      "saturation=1 in seaborn). cs.check(fig) lists them.", UserWarning, stacklevel=2)
    if destination is not None:
        _save_figure(figure, destination, **saving)
    return result
