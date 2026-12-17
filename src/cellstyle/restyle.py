"""cs.restyle: make a figure drawn with Matplotlib, seaborn or Scanpy paper- or slide-ready in one call, the
Python side of R's restyle(p, target). Colours the user chose are kept; groups drawn in a library's default
colours get the same colour in every figure (cellstyle.json first, then the session); labels and legends are
fitted at the final size."""
import math
import re
import textwrap
import warnings

import numpy as np
from matplotlib.collections import Collection, PathCollection
from matplotlib.lines import Line2D
from matplotlib.colors import to_hex, to_rgb, to_rgba_array
from matplotlib.figure import Figure
from matplotlib.layout_engine import ConstrainedLayoutEngine
from matplotlib.patches import Patch, Rectangle
from matplotlib.patheffects import withStroke

from .figure import _SLIDE
from .layout import _correct_axes_layout, _warn_if_clipped
from adjustText import adjust_text
from .project import _at_ticks, _hex, _lab, _library_palettes, _look, _names, conflicts, group_colours, library_default, project
from .styling import _destination, _groups, _handles, _readable, _save_figure, style_plot
from .theme import roles, text_sizes

PAPER_MAX_MM = 180  # a two-column figure
_EMBEDDING = re.compile(r"^(x_)?(umap|tsne|t-sne|phate|fdl|fa|draw_graph_fr|draw_graph|diffmap|dc|pca|pc)[ _.-]?[12]$")


def _plain(colour):
    """White, black and greys carry no group: edges, medians, missing values."""
    return np.hypot(*_lab(np.array(to_rgb(colour)))[1:]) < 3


# Mid greys a library palette uses for a group (tab10's seventh colour); not black edges or white.
_GREYS = {to_hex(c) for palette in _library_palettes() for c in palette
          if np.hypot(*_lab(np.array(to_rgb(c)))[1:]) < 3 and 40 < _lab(np.array(to_rgb(c)))[0] < 85}


def _fills(ax):
    return {to_hex(c[:3]) for artist in [*ax.collections, *ax.patches] if getattr(artist, "get_array", lambda: None)() is None
            for c in to_rgba_array(artist.get_facecolor()) if c[-1] and not _plain(c[:3])}


def _embedding(ax):
    labels = [label.get_text().lower().replace(" ", "") for label in (ax.xaxis.label, ax.yaxis.label)]
    points = sum(len(c.get_offsets()) for c in ax.collections if isinstance(c, PathCollection))
    return all(_EMBEDDING.match(label) for label in labels) or (not any(labels) and not len(ax.get_xticks()) and points >= 100)


def _on_data(ax):
    """(text, colour) for group names Scanpy writes on an embedding (legend_loc="on data"): Scanpy writes each name at
    the median of its group's points, so a name goes with the colour whose median is nearest. Names that would share
    a colour are left unassociated."""
    if not _embedding(ax):  # notes on an ordinary scatter plot are not group names
        return []
    points = [c for c in ax.collections if isinstance(c, PathCollection) and len(c.get_offsets()) >= 20 and c.get_array() is None]
    texts = [t for t in ax.texts if t.get_transform() == ax.transData and t.get_text() and not getattr(t, "_cellstyle_final", False)]
    if len(points) != 1 or len(texts) < 2:
        return []
    xy, faces = np.asarray(points[0].get_offsets()), to_rgba_array(points[0].get_facecolor())
    if len(faces) != len(xy):
        return []
    faces = np.array([to_hex(c[:3]) for c in faces])
    medians = {colour: np.median(xy[faces == colour], axis=0) for colour in dict.fromkeys(faces)}
    pairs = [(text, min(medians, key=lambda c: np.hypot(*(medians[c] - text.get_position())))) for text in texts]
    return pairs if len({colour for _, colour in pairs}) == len(pairs) else []


def _name_groups(ax):
    """An embedding whose legend names one colour per group (Scanpy's default right-margin legend) gets each name at
    the median of its group's points, as legend_loc="on data", and loses the legend. Left alone: names already on
    the data, more than 20 groups, or legend colours that are not each the colour of some points."""
    legend = ax.get_legend()
    if legend is None or not _embedding(ax) or _on_data(ax):
        return
    points = [c for c in ax.collections if isinstance(c, PathCollection) and len(c.get_offsets()) >= 20 and c.get_array() is None]
    pairs = [(t.get_text(), _hex(_look(h))) for h, t in zip(legend.legend_handles, legend.get_texts())]
    if len(points) != 1 or not 2 <= len(pairs) <= 20 or len({c for _, c in pairs}) != len(pairs):
        return
    xy, faces = np.ma.filled(np.ma.asarray(points[0].get_offsets(), dtype=float), np.nan), to_rgba_array(points[0].get_facecolor())
    faces = np.array([to_hex(c[:3]) for c in faces]) if len(faces) == len(xy) else np.array([])
    drawn = np.isfinite(xy).all(axis=1)  # a cell with a missing coordinate gives no position
    if len(faces) != len(xy) or not all(((faces == colour) & drawn).any() for _, colour in pairs):
        return
    at = [np.median(xy[(faces == colour) & drawn], axis=0) for _, colour in pairs]
    if len({tuple(p) for p in at}) != len(at):
        return  # two groups centred on one spot: names there could not be told apart, so the legend stays
    for (name, _), (x, y) in zip(pairs, at):
        ax.text(x, y, name, ha="center", va="center")
    legend.remove()


def _collide(figure, texts):
    figure.canvas.draw()
    boxes = [t.get_window_extent() for t in texts]
    return any(a.overlaps(b) for i, a in enumerate(boxes) for b in boxes[i + 1:])


def _leaders(figure, ax, pairs, scale):
    """A name that does not touch its group (a small or scattered one) gets a thin line to its nearest point."""
    figure.canvas.draw()
    points = next(c for c in ax.collections if isinstance(c, PathCollection) and len(c.get_offsets()) >= 20 and c.get_array() is None)
    xy = ax.transData.transform(points.get_offsets())
    faces = np.array([to_hex(c[:3]) for c in to_rgba_array(points.get_facecolor())])
    pad = figure.dpi / 25.4  # 1 mm
    for text, colour in pairs:
        own = xy[faces == colour]
        box = text.get_window_extent().padded(pad)
        if not len(own) or box.count_contains(own):
            continue
        centre = np.array([box.x0 + box.x1, box.y0 + box.y1]) / 2
        target = own[np.argmin(np.hypot(*(own - centre).T))]
        d = target - centre
        start = centre + d * min(box.width / 2 / max(abs(d[0]), 1e-9), box.height / 2 / max(abs(d[1]), 1e-9), 1)
        ax.plot(*ax.transData.inverted().transform([start, target]).T, color="#777777", lw=.5 * scale, zorder=text.get_zorder() - .1, scalex=False, scaley=False)


def _encodings(figure):
    """(axes, [(group, colour as drawn)]) for every way the figure ties names to colours: a legend, ticks whose
    marks carry one colour each, or names written on the data."""
    found = []
    for ax in figure.axes:
        legend = ax.get_legend()
        if legend is not None:
            found.append(([ax], [(t.get_text(), _hex(_look(h))) for h, t in zip(legend.legend_handles, legend.get_texts())]))
        ticks = [name for axis in (ax.xaxis, ax.yaxis) for name, _ in _names(axis)]
        # A group drawn in a library palette's grey (tab10's seventh colour) is told from edges by that palette.
        drawn = {name: {c for c in colours if not _plain(c)} or {c for c in colours if c in _GREYS} for name, colours in _at_ticks(ax).items()}
        if len(ticks) > 1 and all(len(drawn.get(name, ())) == 1 for name in ticks):
            found.append(([ax], [(name, next(iter(drawn[name]))) for name in ticks]))
        on_data = _on_data(ax)
        if on_data:
            found.append(([ax], [(text.get_text(), colour) for text, colour in on_data]))
    for legend in figure.legends:
        # A figure legend covers the panels that name its groups, by their marks' labels or by their ticks (any
        # panel, when there is only one).
        labels = {t.get_text() for t in legend.get_texts()}
        axes = [ax for ax in figure.axes if any(a.get_label() in labels for a in ax.get_children())
                or labels & {name for axis in (ax.xaxis, ax.yaxis) for name, _ in _names(axis)}] or figure.axes[:len(figure.axes) == 1]
        if axes:
            found.append((axes, [(t.get_text(), _hex(_look(h))) for h, t in zip(legend.legend_handles, legend.get_texts())]))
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
        # Read every colour before setting any: automatic marker colours follow the line colour.
        parts = [(set_, getattr(artist, get)()) for get, set_ in (("get_color", "set_color"),
                 ("get_markerfacecolor", "set_markerfacecolor"), ("get_markeredgecolor", "set_markeredgecolor"))]
        for set_, colour in parts:
            if not isinstance(colour, str) or colour not in ("none", "auto"):
                getattr(artist, set_)(to_hex(_swap(colour, mapping)[0], keep_alpha=True))
        return
    if getattr(artist, "get_array", lambda: None)() is not None:
        return
    # Read faces and edges before setting either: edges drawn as 'face' follow the face colour.
    parts = [(set_, getattr(artist, get)()) for get, set_ in (("get_facecolor", "set_facecolor"), ("get_edgecolor", "set_edgecolor"))
             if hasattr(artist, get)]
    for set_, colours in parts:
        if len(to_rgba_array(colours)):
            swapped = _swap(colours, mapping)
            getattr(artist, set_)(swapped if len(swapped) > 1 else swapped[0])


def _drawn(artist):
    """The group colours a mark is drawn in (greys, white and black carry none)."""
    colours = to_rgba_array(artist.get_color()) if hasattr(artist, "set_markerfacecolor") else \
        [*to_rgba_array(getattr(artist, "get_facecolor", lambda: [])()), *to_rgba_array(getattr(artist, "get_edgecolor", lambda: [])())]
    return {to_hex(c) for c in colours if c[-1] and not _plain(c[:3])}  # "none" gives no colour at all


def _recolour(figure):
    """Groups drawn in a library's default colours get their project or session colour; any other palette was
    chosen by the user and stays. A colour stands for a group only where it is unambiguous: one colour per name,
    and every filled mark in the panel drawn in one of them. Otherwise the panel is left as drawn. Each mark is
    repainted once, however many encodings (legend, ticks) name its group."""
    done = set()
    # The widest encodings first; a mark is repainted only by a mapping that covers all its colours.
    for axes, pairs in sorted(_encodings(figure), key=lambda e: -len(e[1])):
        names, drawn = [n for n, _ in pairs], [c for _, c in pairs]
        # A group drawn in black, white or grey cannot be told from edges and reference lines: leave it as drawn,
        # unless a library's default palette gave it that grey (tab10's seventh colour).
        if len(set(drawn)) != len(drawn) or len(set(names)) != len(names) or any(_plain(c) and c not in _GREYS for c in drawn) or (any(_plain(c) for c in drawn) and not library_default(drawn)):
            continue
        if not library_default(drawn):
            # A palette the plot chose wins over cellstyle.json, as in R: the panel keeps its colours.
            # cellstyle's own plots record a chosen palette themselves (keeps_palette).
            drawn_by_cellstyle = any(hasattr(a, "_cellstyle_group") for ax in axes for a in [*ax.collections, *ax.patches])
            if not all(_plain(c) for c in drawn) and not drawn_by_cellstyle:
                for ax in axes:
                    ax._cellstyle_explicit = True
            continue
        # Marks coloured through a colour map cannot follow a new colour per group: leave the panel as drawn.
        if any(getattr(ax, "_cellstyle_explicit", False) or not _fills(ax) <= set(drawn)
               or any(c.get_array() is not None for c in ax.collections) for ax in axes):
            continue
        # Every mark not yet repainted must be drawn only in these colours, or the encoding is left as drawn
        # (its legend too).
        pending = [a for ax in axes for a in [*ax.collections, *ax.patches, *ax.lines] if id(a) not in done]
        if not all(_drawn(a) <= {old for _, old in pairs} for a in pending):
            continue
        wanted = group_colours(names)
        mapping = {old: wanted[name] for name, old in pairs}
        # Figure legends follow only when they name these groups.
        legends = [legend for legend in figure.legends if {t.get_text() for t in legend.get_texts()} <= set(names)]
        for artist in pending:
            done.add(id(artist))
            _repaint(artist, mapping)
        for ax in axes:
            legends += [ax.get_legend()] if ax.get_legend() is not None else []
            ax._cellstyle_keyed = getattr(ax, "_cellstyle_keyed", {}) | {name: wanted[name] for name in names}
        # Every artist drawn in each key (an error bar's marker, line and caps, not just its representative).
        drawn = [a for legend in legends for a in legend.findobj(lambda a: isinstance(a, (Line2D, Collection, Patch)))
                 if a is not legend.legendPatch]
        for handle in [*(h for legend in legends for h in legend.legend_handles), *drawn]:
            if id(handle) not in done and _drawn(handle) <= set(mapping):
                done.add(id(handle))
                _repaint(handle, mapping)


def _key_length(handles, size):
    """Legend key length, in font sizes, that holds the largest symbol: big dots must not run into their names."""
    widths = [np.sqrt(max(h.get_sizes(), default=0)) for h in handles if isinstance(h, PathCollection)]
    widths += [h.get_markersize() for h in handles if hasattr(h, "get_markersize")]
    return max([1, *(w / size for w in widths)])


def _numeric_label(text):
    return re.fullmatch(r"[-\u2212+]?[\d.,]+(e[-+]?\d+)?%?", text.strip()) is not None


def _empty(handle):
    """A legend symbol that draws nothing: seaborn's stand-in before each key's name."""
    if not hasattr(handle, "get_visible"):
        return False
    if not handle.get_visible() or (isinstance(handle, PathCollection) and not len(handle.get_sizes())):
        return True
    return hasattr(handle, "get_marker") and handle.get_marker() in ("", " ", "None", None) and handle.get_linestyle() in ("None", "", " ")


def _keys(legend):
    """The legend as keys: (name, [(symbol, label)]). Seaborn writes each key's name as an entry with an empty
    symbol; a legend title names the only key. A numeric scale keeps its first, middle and last steps: enough to
    read it, and the legend stays small."""
    entries = list(zip(_handles(legend), [t.get_text() for t in legend.get_texts()]))
    heads = [i for i, (h, _) in enumerate(entries) if _empty(h)]
    if not heads or heads[0] != 0:
        return [(legend.get_title().get_text(), entries)]
    keys = [(entries[a][1], entries[a + 1:b]) for a, b in zip(heads, [*heads[1:], len(entries)])]
    return [(name, [items[0], items[len(items) // 2], items[-1]] if len(items) > 3 and all(_numeric_label(t) for _, t in items)
             else items) for name, items in keys]


def _legend_from(legend, figure, layout, **where):
    """A figure legend with this one's symbols at legend text size, each key's name written in its row instead of
    above it. layout: "line" puts every key on one line, "rows" one row per key, a number rows of that many entries."""
    keys, size = _keys(legend), roles(figure)["annotation"]
    blank = (Rectangle((0, 0), 0, 0, visible=False), "")
    lines = [[(blank[0], name)] * bool(name) + items for name, items in keys]
    if layout == "line":
        lines = [sum(lines, [])]
    elif layout != "rows":
        lines = [line[k:k + layout] for line in lines for k in range(0, len(line), layout)]
    width = max(map(len, lines))
    lines = [line + [blank] * (width - len(line)) for line in lines]
    # Matplotlib fills columns first: order the entries so each row reads left to right.
    entries = [line[column] for column in range(width) for line in lines]
    handles = [h for h, _ in entries]
    return figure.legend(handles, [t for _, t in entries], fontsize=size, frameon=False, ncols=width,
                         handler_map=legend.get_legend_handler_map(),
                         handlelength=_key_length(handles, size), handletextpad=.3, columnspacing=.8, borderaxespad=.2,
                         labelspacing=.2, **where)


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
        handles = dict(zip(labels, _handles(legend)))
        wanted = [l for l in order if l in labels]
        ax.legend([handles[l] for l in wanted], wanted, title=legend.get_title().get_text() or None, loc=legend._loc,
                  handler_map=legend.get_legend_handler_map(),
                  bbox_to_anchor=None if legend._bbox_to_anchor is None else legend._bbox_to_anchor._bbox,
                  bbox_transform=None if legend._bbox_to_anchor is None else legend._bbox_to_anchor._transform)


def _redundant_legends(figure):
    """A legend that repeats the names on an axis says nothing new."""
    for ax in figure.axes:
        legend = ax.get_legend()
        if legend is not None:
            # Only when the marks at each tick are drawn in that name's legend colour alone.
            keys = {t.get_text(): _hex(_look(h)) for h, t in zip(legend.legend_handles, legend.get_texts())}
            drawn = {name: {c for c in colours if not _plain(c)} for name, colours in _at_ticks(ax).items()}
            if any(set(keys) == {name for name, _ in _names(axis)} for axis in (ax.xaxis, ax.yaxis)) \
                    and all(drawn.get(name) == {colour} for name, colour in keys.items()):
                legend.remove()


def _place_legend(figure):
    """A one-panel legend outside the panel stays at the side (in columns if too tall) unless a legend below, on one
    line if it fits, leaves a panel more than 15% larger, as in R."""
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
    below = None
    for layout in ("line", "rows", *range(len(legend.get_texts()), 0, -1)):
        if below is not None:
            below.remove()
        below = _legend_from(legend, figure, layout, loc="outside lower center")
        figure.canvas.draw()
        if below.get_window_extent(renderer).width <= .95 * figure.bbox.width:
            break
    if ax.bbox.width * ax.bbox.height > 1.15 * side:
        legend.remove()
        return
    below.remove()
    legend.set_visible(True)
    title = legend.get_title().get_text()
    if title:
        legend.get_title().set_text(textwrap.fill(title, max(10, *(len(t.get_text()) for t in legend.get_texts())), break_long_words=False))
    _columns(figure, ax)


def _columns(figure, ax):
    """A legend taller than the canvas wraps into columns instead of squeezing every panel to make room for it."""
    legend = ax.get_legend()
    if legend is None or not legend.get_texts():
        return
    figure.canvas.draw()
    box = legend.get_window_extent(figure.canvas.get_renderer())
    if box.height > .95 * figure.bbox.height:
        ax.legend(_handles(legend), [t.get_text() for t in legend.get_texts()], handler_map=legend.get_legend_handler_map(), title=legend.get_title().get_text() or None,
                  loc=legend._loc, bbox_to_anchor=None if legend._bbox_to_anchor is None else legend._bbox_to_anchor._bbox,
                  bbox_transform=None if legend._bbox_to_anchor is None else legend._bbox_to_anchor._transform, fontsize=legend.get_texts()[0].get_fontsize(),
                  frameon=False, handlelength=1, handletextpad=.4, ncols=math.ceil(box.height / (.95 * figure.bbox.height)))


def _laid_out(figure):
    """Constrained layout is placing every panel (Scanpy's hand-made grids defeat it)."""
    return isinstance(figure.get_layout_engine(), ConstrainedLayoutEngine) and \
        all(ax.get_subplotspec() is not None and ax.get_subplotspec().get_gridspec().figure is not None for ax in figure.axes)


def _quiet_guides(figure):
    """Legends and colour bars must never draw the eye: legend text at annotation size, colour bars at most 15 mm
    long and 1.5 mm thick (scaled for slides), wherever the layout lets them be set."""
    size, scale = roles(figure)["annotation"], roles(figure)["scale"]
    for legend in [*(ax.get_legend() for ax in figure.axes), *figure.legends]:
        if legend is not None:
            for text in [*legend.get_texts(), legend.get_title()]:
                text.set_fontsize(size)
    laid_out = _laid_out(figure)
    width, height = figure.get_size_inches() * 25.4
    for ax in figure.axes:
        if getattr(ax, "_colorbar", None) is None:
            continue
        ax.tick_params(labelsize=size, length=1.5 * scale, width=.5 * scale)
        ax.xaxis.label.set_fontsize(size)
        ax.yaxis.label.set_fontsize(size)
        ax.title.set_fontsize(size)
        if laid_out:
            continue
        box = ax.get_position()
        long, thick = 15 * scale, 1.5 * scale
        if box.width * width >= box.height * height:  # horizontal
            w, h = min(box.width, long / width), min(box.height, thick / height)
            ax.set_position([box.x0, box.y1 - h, w, h])
        else:
            w, h = min(box.width, thick / width), min(box.height, long / height)
            ax.set_position([box.x0, box.y1 - h, w, h])


def _guide_row(figure, ax, scale):
    """A side guide (Scanpy's dot-size key and colour bar) reads as one quiet row: its title on one line to the left
    of the keys, three size keys (smallest, middle, largest) and three colour ticks."""
    title, size = " ".join(ax.get_title().split()), ax.title.get_fontsize()
    figure.canvas.draw()
    if not title or any(t.get_visible() and t.get_text() for t in ax.get_yticklabels()):  # Scanpy's guides: a title, no y labels
        return
    # A size key: one row of dots growing left to right, one number under each.
    dots = [c for c in ax.collections if isinstance(c, PathCollection) and 2 < len(c.get_offsets()) <= 10
            and len(np.unique(np.asarray(c.get_offsets())[:, 1])) == 1 and np.all(np.diff(np.resize(c.get_sizes(), len(c.get_offsets()))) > 0)]
    if len(dots) == 1 and len(ax.collections) == 1 and len(ax.get_xticks()) == len(dots[0].get_offsets()) and \
            all(_numeric_label(t.get_text()) for t in ax.get_xticklabels()):
        keep = [0, len(dots[0].get_offsets()) // 2, -1]
        xy, sizes, ticks = dots[0].get_offsets(), dots[0].get_sizes(), ax.get_xticklabels()
        dots[0].set_offsets(np.asarray(xy)[keep])
        dots[0].set_sizes(np.resize(sizes, len(xy))[keep])
        ax.set_xticks(np.asarray(xy)[keep, 0], [ticks[i].get_text() for i in keep])
        ax.set_xlim(xy[0][0] - 1, xy[-1][0] + 1)
    elif any(c.get_array() is not None for c in ax.collections):
        lo, hi = sorted(ax.get_xlim())
        ticks = [t for t in ax.get_xticks() if lo <= t <= hi]
        ax.set_xticks([ticks[0], ticks[len(ticks) // 2], ticks[-1]] if len(ticks) > 3 else ticks)
    ax.set_title("")
    # The title takes room to the left of the keys; the canvas is refitted afterwards, so the row may overhang.
    text = figure.text(0, 0, title, fontsize=size)
    figure.canvas.draw()
    width = (text.get_window_extent().width / figure.dpi + 1.5 * scale / 25.4) / figure.get_figwidth()
    text.remove()
    box = ax.get_position()
    ax.set_position([box.x0 + width, box.y0, min(box.width, (20 if dots else 15) * scale / 25.4 / figure.get_figwidth()), box.height])
    ax.set_ylabel(title, rotation=0, ha="right", va="center", fontsize=size)
    ax.yaxis.set_label_coords(-1.5 * scale / 25.4 / figure.get_figwidth() / ax.get_position().width,
                              ax.transLimits.transform((0, dots[0].get_offsets()[0][1]))[1] if dots else .5)
    ax.yaxis.set_visible(True)
    ax.tick_params(axis="y", left=False, labelleft=False)


def _fit_canvas(figure, margin_mm=1):
    """Figures laid out by hand (Scanpy's dot plots, violins and panel grids) keep their arrangement; the panels
    are moved and scaled so every label sits inside the canvas without leaving empty margins."""
    if _laid_out(figure) or not figure.axes:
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
    cellstyle.json colour, else a new one, which is saved to cellstyle.json so later scripts (Python or R) reuse it
    (cs.group_colours; "NS" or "Other" get grey); legends follow cellstyle.json's order. An embedding whose legend
    names its groups gets the names on the data instead. A group whose colour cannot be tied to its marks keeps its colours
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
        for ax in figure.axes:
            if getattr(ax, "_cellstyle_paper", False):  # a paper restyle left marks at paper size: thicken them now
                ax._cellstyle_scaled = ax._cellstyle_paper = False
    else:
        k = 1 if print_mm is None else size_mm[0] / print_mm
        figure._cellstyle_roles = text_sizes(8 * k) | {"scale": k, "mode": "manuscript", "exact": True}
        for ax in figure.axes:
            # Marks were drawn for this canvas: only text and axis lines follow print_mm.
            ax._cellstyle_paper = not getattr(ax, "_cellstyle_scaled", False) or getattr(ax, "_cellstyle_paper", False)
            ax._cellstyle_scaled = True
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
    for ax in figure.axes:
        _name_groups(ax)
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
    pairs = {ax: _on_data(ax) for ax in figure.axes if _embedding(ax)}
    names = {ax: [text for text, _ in pairs[ax]] for ax in pairs}
    for ax in names:
        # Embedding coordinates mean nothing: no axes at all. A lone embedding whose groups are named (on the data or
        # in a legend) loses its title, which only repeats them; a colour scale keeps the title that names it.
        ax.set_axis_off()
        named = names[ax] or ax.get_legend() is not None or figure.legends
        if len(names) == 1 and named and not any(c.get_array() is not None for c in ax.collections):
            ax.set_title("")
    # Text the plot wrote itself (group brackets, notes) at tick size; small side axes (Scanpy's dot-size and colour
    # guides) are legends, so their text takes the legend size.
    area = {ax: ax.get_position().width * ax.get_position().height for ax in figure.axes}
    guides = []
    for ax in figure.axes:
        guide = area[ax] < .3 * max(area.values()) and not ax.texts and not _embedding(ax)
        for text in ax.texts:
            if not getattr(text, "_cellstyle_final", False):
                text.set_fontsize(roles[getattr(text, "_cellstyle_role", "annotation" if guide else "xtick.labelsize")])
        if guide:
            ax.title.set_fontsize(roles["annotation"])
            ax.tick_params(labelsize=roles["annotation"])
            guides.append(ax)
    for text in sum(names.values(), []):
        text.set_fontsize(roles["annotation"] * (1.25 if target == "slide" else 1))
        text.set(fontweight="bold", path_effects=[withStroke(linewidth=2 * roles["scale"], foreground="white")])  # a halo: readable on any colour
    _place_legend(figure)
    panels = [ax for ax in figure.axes if ax.get_visible() and ax.name == "rectilinear" and getattr(ax, "_colorbar", None) is None]
    _quiet_guides(figure)
    for ax in guides if not _laid_out(figure) else []:
        _guide_row(figure, ax, roles["scale"])
    for ax in panels if len(panels) > 1 else []:
        _columns(figure, ax)
    if _fit_canvas(figure):
        # Figures laid out by hand get their tick labels fitted at the panel sizes they end up with.
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", "CellStyle layout still has clipped")
            for ax in panels:
                _correct_axes_layout(figure, ax)
        _fit_canvas(figure)
    _quiet_guides(figure)  # fitting the canvas may have scaled the colour bars up again
    for ax in names:
        # Points large enough that clusters read as filled shapes, at the panel size the figure ends up with.
        figure.canvas.draw()
        area = ax.bbox.width * ax.bbox.height * (72 / figure.dpi) ** 2
        points = [c for c in ax.collections if isinstance(c, PathCollection) and len(c.get_offsets())]
        if points and len(np.unique(np.concatenate([c.get_sizes() for c in points]))) == 1:  # sizes that encode a value are kept
            n = sum(len(c.get_offsets()) for c in points)
            # A map coloured by a value (expression) gets smaller points than a map of groups: enlarged as far, they
            # overlap until the few cells that express a marker hide the background that shows where it is not.
            low, high = (1, 8) if any(c.get_array() is not None for c in points) else (4, 30)
            for c in points:
                # Sizes are for a marker one unit wide: Scanpy's "." is drawn half as wide, so it needs four times
                # the size. Points are only ever enlarged.
                width = np.ptp(c.get_paths()[0].vertices[:, 0]) if c.get_paths() else 1
                c.set_sizes([max(float(c.get_sizes()[0]), float(np.clip(2 * area / n, low, high)) / max(width, .1) ** 2)])
    figure.canvas.draw()
    for ax in panels:
        if ax.axison:
            _warn_if_clipped(figure, ax, figure.canvas.get_renderer())
    for ax, texts in names.items():
        if texts:
            # Names stay on their groups: only names that collide move, as little as needed.
            figure.canvas.draw()
            adjust_text(texts, ax=ax, expand=(1.05, 1.1), force_text=(.2, .3), force_explode=(0, 0), force_pull=(.05, .05))
            _leaders(figure, ax, pairs[ax], roles["scale"])
    for ax in panels:
        # Labels the plot wrote on its data (a volcano's gene names) never overlap: colliding ones move apart, each
        # joined to its point by a thin leader.
        texts = [t for t in ax.texts if ax not in names and t.get_visible() and t.get_text().strip() and t.get_transform() == ax.transData
                 and not getattr(t, "_cellstyle_final", False) and getattr(t, "_cellstyle_role", None) is None]
        for grow in (1.2, 1.4, 1.7):
            if len(texts) < 2 or not _collide(figure, texts):
                break
            adjust_text(texts, ax=ax, expand=(grow, grow + .2), arrowprops=dict(arrowstyle="-", color="#777777", lw=.5 * roles["scale"]))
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
