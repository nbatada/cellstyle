"""Project theme: one cellstyle.json beside the analysis keeps colours, group order, axis names and label
rules the same in every figure of a manuscript, in Python and R.

    {"colors": {"PR": "#009E73", "SD": "#CC79A7", "PD": "#E69F00"},
     "order": {"response": ["CR", "PR", "SD", "PD"]},
     "names": {"pfs_months": "Progression-free survival (months)"},
     "abbreviations": {"tumour-infiltrating lymphocytes": "TIL"},
     "labels": "short"}

The file is found by walking up from the working directory; cs.use_project(path) names one explicitly.
"""
import json
import re
from contextvars import ContextVar
import warnings
from itertools import combinations
from pathlib import Path

import numpy as np
from matplotlib.category import StrCategoryConverter
from matplotlib.collections import Collection, PathCollection
from matplotlib.container import BarContainer
from matplotlib.colors import to_hex, to_rgb, to_rgba_array
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

NAME = "cellstyle.json"
KEYS = {"colors", "order", "names", "abbreviations", "labels"}
# Machado, Oliveira and Fernandes (2009), deuteranomaly severity 1.0, on linear RGB.
_DEUTAN = np.array([[.367322, .860646, -.227968], [.280085, .672501, .047413], [-.011820, .042940, .968881]])
_explicit = None
_loaded = {}


def _lab(rgb):
    linear = np.where(rgb <= .04045, rgb / 12.92, ((rgb + .055) / 1.055) ** 2.4)
    xyz = linear @ np.array([[.4124, .2126, .0193], [.3576, .7152, .1192], [.1805, .0722, .9505]]) / [.95047, 1, 1.08883]
    f = np.where(xyz > .008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.array([116 * f[1] - 16, 500 * (f[0] - f[1]), 200 * (f[1] - f[2])])


def _confusable(colors):
    """Pairs of names whose colours are hard to tell apart, for everyone or with red-green colour blindness."""
    pairs = []
    for (a, first), (b, second) in combinations(colors.items(), 2):
        rgb = [np.array(to_rgb(colour)) for colour in (first, second)]
        linear = [np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4) for c in rgb]
        seen = [np.clip(_DEUTAN @ c, 0, 1) ** (1 / 2.4) * 1.055 - .055 for c in linear]
        if first != second and min(np.linalg.norm(_lab(rgb[0]) - _lab(rgb[1])),
                                   np.linalg.norm(_lab(np.clip(seen[0], 0, 1)) - _lab(np.clip(seen[1], 0, 1)))) < 12:
            pairs.append((a, b))
    return pairs


def use_project(path=None):
    """Use this cellstyle.json (None: go back to finding it from the working directory)."""
    global _explicit
    _explicit = None if path is None else Path(path)


def _path():
    return _explicit or next((folder / NAME for folder in [Path.cwd(), *Path.cwd().parents] if (folder / NAME).is_file()), None)


def project():
    """The project theme in force, as a dict ({} when there is no cellstyle.json)."""
    path = _path()
    if path is None:
        return {}
    modified = path.stat().st_mtime
    if _loaded.get(path, (None,))[0] != modified:
        theme = json.loads(path.read_text(encoding="utf-8"))
        if set(theme) - KEYS:
            raise ValueError(f"{path}: unknown keys {sorted(set(theme) - KEYS)}; allowed are {sorted(KEYS)}")
        theme["colors"] = {str(name): to_hex(colour) for name, colour in theme.get("colors", {}).items()}
        # Pairs both picked by cellstyle (its palette, saved by cs.restyle) are as far apart as its list allows.
        own = {colour.lower() for colour in PALETTE} | {GREY}
        pairs = [(a, b) for a, b in _confusable(theme["colors"]) if not {theme["colors"][a], theme["colors"][b]} <= own]
        if pairs:
            warnings.warn(f"{path}: colours are hard to tell apart for {', '.join(f'{a} and {b}' for a, b in pairs)}; "
                          "choose colours that differ in lightness as well as hue.", UserWarning, stacklevel=2)
        _loaded[path] = (modified, theme)
    return _loaded[path][1]


def _hex(colour):
    colours = to_rgba_array(colour)
    return to_hex(colours[0][:3]) if len(colours) else None


EXPLICIT = ContextVar("cellstyle_explicit_palette", default=False)  # set while a caller's palette= is drawn
INSIDE_PLOT = ContextVar("cellstyle_inside_plot", default=False)  # cs.plot passes its own resolved palette on
HIGHLIGHT = ContextVar("cellstyle_highlight", default=False)  # set while cs.plot(highlight=...) draws its grey context


def keeps_palette(draw):
    """A palette= the caller passes is kept: the project theme does not repaint it, now or on restyling."""
    import functools
    import inspect
    signature = inspect.signature(draw)

    @functools.wraps(draw)
    def wrapper(*args, **kwargs):
        if signature.bind(*args, **kwargs).arguments.get("palette") is None or INSIDE_PLOT.get():
            return draw(*args, **kwargs)
        token = EXPLICIT.set(True)
        try:
            result = draw(*args, **kwargs)
        finally:
            EXPLICIT.reset(token)
        for ax in getattr(result, "axes", None) if hasattr(result, "savefig") else [result]:
            ax._cellstyle_explicit = True
        return result
    return wrapper
GREY = "#bdbdbd"  # cs.plot(highlight=...) context: left as drawn
# Colours handed to groups that cellstyle.json does not name, in this order; the same list as R's group_colours().
PALETTE = ["#0072B2", "#D55E00", "#009E73", "#E69F00", "#56B4E9", "#CC79A7", "#882255", "#332288",
           "#44AA99", "#999933", "#AA4499", "#117733", "#E31A1C", "#6A3D9A", "#B15928", "#1F78B4",
           "#33A02C", "#FF7F00", "#661100", "#6699CC", "#DDCC77", "#FB9A99", "#A6CEE3", "#CAB2D6"]
_session = {}
# Groups that are the backdrop, not a finding (a volcano's non-significant genes, "Other" in a composition): grey.
BACKGROUND = re.compile(r"(ns|n\.s\.|not ?significant|non-?significant|other|others|none|unassigned|unknown|rest|background)", re.I)


def group_colours(groups, save=True):
    """{group: colour} that stays the same in every figure and script, in Python and R: cellstyle.json first, else
    the next colour cellstyle.json has not used (backdrop groups such as "NS" or "Other" get grey). With save=True,
    new colours are written to cellstyle.json (the one in force, else a new one in the working directory) so later
    scripts, in either language, reuse them; if it cannot be written they hold for this session."""
    # Keys are compared as text: cluster 0 and "0" are one group, as in the saved file.
    named = {str(name): colour.lower() for name, colour in project().get("colors", {}).items()}
    known = named | {name: colour for name, colour in _session.items() if name not in named}
    # New groups take colours in sorted order, as in R: the same names get the same colours whatever order a
    # plot lists them in.
    new = sorted(group for group in dict.fromkeys(map(str, groups)) if group not in known)
    used = {colour.lower() for colour in known.values()}
    free = [colour.lower() for colour in PALETTE if colour.lower() not in used]
    picked = {}
    for group in new:
        if BACKGROUND.fullmatch(str(group)):
            picked[group] = GREY
            continue
        if not free:
            # Past the list: hues spaced by the golden angle, never one already given out.
            from colorsys import hls_to_rgb
            step = len(used)
            while not free:
                colour = to_hex(hls_to_rgb(step * .618034 % 1, .45, .75))
                step += 1
                free += [colour] if colour not in used else []
        picked[group] = free.pop(0)
        used.add(picked[group])
    _session.update(picked)
    known.update(picked)
    # Saved: every requested colour the file does not hold yet, also one picked earlier with save=False.
    unsaved = {group: known[group] for group in dict.fromkeys(map(str, groups)) if group not in named}
    if save and unsaved:
        _save_colours(unsaved)
    return {group: known[str(group)] for group in groups}


def _save_colours(picked):
    path = _path() or Path.cwd() / NAME
    try:
        theme = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        theme["colors"] = theme.get("colors", {}) | {str(name): colour.upper() for name, colour in picked.items()}
        path.write_text(json.dumps(theme, indent=2) + "\n", encoding="utf-8")
    except OSError as error:
        warnings.warn(f"cellstyle could not save colours to {path} ({error}): they hold for this session only.", UserWarning, stacklevel=3)
        return
    warnings.warn(f"cellstyle saved colours for {', '.join(map(str, picked))} to {path}, so every later figure and script "
                  "(Python or R) uses them; edit the file to change them.", UserWarning, stacklevel=3)


def _library_palettes():
    """Default category palettes of Matplotlib, seaborn and Scanpy, as drawn (seaborn box and violin plots draw
    them at saturation .75)."""
    from colorsys import hls_to_rgb, rgb_to_hls
    import matplotlib as mpl
    from .colors import OKABE_ITO
    palettes = [mpl.colormaps[name].colors for name in ("tab10", "tab20")] + [OKABE_ITO, PALETTE]
    palettes.append(mpl.rcParamsDefault["axes.prop_cycle"].by_key()["color"])
    try:
        from seaborn.palettes import SEABORN_PALETTES
        palettes += list(SEABORN_PALETTES.values())
    except ImportError:
        pass
    try:
        from scanpy.plotting import palettes as scanpy
        palettes += [scanpy.default_20, scanpy.default_28, scanpy.default_102, scanpy.vega_20, scanpy.godsnot_102]
    except ImportError:
        pass
    palettes = [[to_hex(colour) for colour in palette] for palette in palettes]
    # Scanpy files written before 1.5 store tab10 without its grey.
    palettes += [[c for c in palette if not c[1:3] == c[3:5] == c[5:7]] for palette in palettes]
    faded = [[to_hex(hls_to_rgb(h, l, s * .75)) for h, l, s in (rgb_to_hls(*to_rgb(c)) for c in palette)] for palette in palettes]
    return palettes + faded


def library_default(colours):
    """True when these colours, in drawing order, are the first colours of a library's (or cellstyle's) default
    palette: nobody chose them, so cellstyle may give the groups their project colours."""
    colours = [to_hex(colour) for colour in colours]
    return bool(colours) and any(palette[:len(colours)] == colours for palette in _library_palettes())


def _paint(artist, colour):
    if isinstance(artist, tuple):
        for part in artist:
            if part is not None:
                _paint(part, colour)
    elif hasattr(artist, "set_markerfacecolor"):
        artist.set_color(colour)
    elif hasattr(artist, "get_facecolor") and len(to_rgba_array(artist.get_facecolor())) and to_rgba_array(artist.get_facecolor())[0][-1]:
        artist.set_facecolor(colour)
    elif hasattr(artist, "set_edgecolor"):
        artist.set_edgecolor(colour)


def _look(artist):
    # Error bars drawn with fmt="none" have no data line: look at the first part that exists.
    while isinstance(artist, tuple):
        artist = next((part for part in artist if part is not None and part != ()), None)
    if artist is None:
        return []
    return artist.get_color() if hasattr(artist, "get_color") else artist.get_facecolor()


def _draws_data(handle, ax):
    """True when a legend handle is itself a mark on ax, not a stand-in drawn only for the legend
    (seaborn box and violin plots and Scanpy legends are empty or zero-size stand-ins)."""
    if isinstance(handle, tuple):
        return any(part is not None and _draws_data(part, ax) for part in handle)
    if isinstance(handle, Line2D):
        return handle in ax.lines and len(handle.get_xdata()) > 0
    if isinstance(handle, PathCollection):
        return handle in ax.collections and len(handle.get_offsets()) > 0
    if isinstance(handle, Collection):
        return handle in ax.collections and len(handle.get_paths()) > 0
    if isinstance(handle, Patch):
        box = handle.get_window_extent()
        return handle in ax.patches and box.width * box.height > 0
    return False


def _colours(artist):
    """Every colour a mark is filled with: all bars of a bar container, every point of a collection, a line and its
    markers; for error bars, the data line."""
    if isinstance(artist, BarContainer):
        return set().union(*(_colours(patch) for patch in artist.patches))
    if isinstance(artist, tuple):
        part = next((part for part in artist if part is not None and part != ()), None)
        return set() if part is None else _colours(part)
    if isinstance(artist, Line2D):
        faces = [artist.get_color()] + ([artist.get_markerfacecolor()] if artist.get_marker() not in ("None", "", " ", None) else [])
    elif hasattr(artist, "get_facecolor"):
        faces = artist.get_facecolor()
    else:
        return set()
    return {to_hex(c[:3]) for c in to_rgba_array(faces) if c[-1]}


def _names(axis):
    """(group name, tick position) for each labelled tick: the name the data carries, not the text shown, which
    may be wrapped, abbreviated or carry n (recorded in axis._cellstyle_shown). Empty for a numeric axis."""
    shown = getattr(axis, "_cellstyle_shown", None)
    ticks = [(t.get_text(), p) for t, p in zip(axis.get_ticklabels(), axis.get_ticklocs()) if t.get_text()]
    # Only an axis of groups names groups: categorical, cellstyle's record, or tick labels that are not all numbers.
    # Numeric ticks ("0", "1") are coordinates even when a theme names clusters "0" and "1".
    if shown is None and not isinstance(axis.get_converter() if hasattr(axis, "get_converter") else axis.converter,
                                        StrCategoryConverter) and all(_numeric(text) for text, _ in ticks):
        return []
    return [((shown or {}).get(text, text), p) for text, p in ticks]


def _numeric(text):
    # Thousands separators ("10,000", as cellstyle formats counts) still make a number.
    return text.startswith("$\\mathdefault{") or text.replace("\u2212", "-").replace(",", "").replace(".", "", 1).lstrip("-").isdigit()


def _at_ticks(ax, skip=()):
    """{group name on a categorical tick: colours of the filled marks drawn at that tick} (white ignored)."""
    found = {}
    for i, axis in enumerate((ax.xaxis, ax.yaxis)):
        ticks = _names(axis)
        if not ticks:
            continue
        names, positions = [n for n, _ in ticks], np.array([p for _, p in ticks], dtype=float)
        for name in names:
            found.setdefault(name, set())

        def add(centres, faces):
            centres, faces = np.atleast_1d(centres), np.resize(faces, (len(np.atleast_1d(centres)), 4))
            nearest = abs(centres[:, None] - positions[None, :]).argmin(axis=1)
            near = (abs(positions[nearest] - centres) < .5) & (faces[:, 3] > 0)
            for k, rgb in {(k, tuple(f[:3])) for k, f in zip(nearest[near], faces[near])}:
                if to_hex(rgb) != "#ffffff":
                    found[names[k]].add(to_hex(rgb))
        for artist in ax.collections:
            faces = to_rgba_array(artist.get_facecolor())
            if not len(faces) or artist.get_array() is not None:  # coloured by a value (dot plot), not a group
                continue
            if isinstance(artist, PathCollection) and artist.get_offset_transform() == ax.transData:
                offsets = np.asarray(artist.get_offsets(), dtype=float).reshape(-1, 2)
                if len(offsets):
                    add(offsets[:, i], faces)
            else:
                limits = artist.get_datalim(ax.transData)
                add((limits.min[i] + limits.max[i]) / 2, faces[:1])
        for line in ax.lines:  # markers on lines (seaborn point plots): each marker at its tick
            if line.get_marker() not in ("None", "", " ", None) and line.get_transform() == ax.transData:
                xy = np.asarray(line.get_xydata(), dtype=float).reshape(-1, 2)
                face = line.get_markerfacecolor()
                if len(xy) and not (isinstance(face, str) and face == "none"):
                    add(xy[:, i], to_rgba_array(face))
        for patch in ax.patches:
            box = patch.get_window_extent().transformed(ax.transData.inverted())
            if box.width * box.height and patch not in skip:
                add((box.min[i] + box.max[i]) / 2, to_rgba_array(patch.get_facecolor()))
    return found


def _near(colour, colors, limit=15):
    """Theme names whose colour is this one or a lightened, darkened or desaturated version of it (CIELAB distance
    below limit; seaborn's default saturation=.75 moves Okabe-Ito colours by about 10)."""
    lab = _lab(np.array(to_rgb(colour)))
    return [name for name, theme in colors.items() if np.linalg.norm(_lab(np.array(to_rgb(theme))) - lab) < limit]


def _bar_names(ax, colors):
    """(bar, group name) for unlabelled bars, each named by the tick under its centre, not by drawing order."""
    ticks, named = _names(ax.xaxis), []
    if not ticks:
        return named
    positions = np.array([p for _, p in ticks], dtype=float)
    for container in ax.containers:
        if hasattr(container, "patches") and container.get_label().startswith("_"):
            for patch in container.patches:
                box = patch.get_window_extent().transformed(ax.transData.inverted())
                nearest = np.argmin(abs(positions - (box.x0 + box.x1) / 2))
                if abs(positions[nearest] - (box.x0 + box.x1) / 2) < .5 and ticks[nearest][0] in colors:
                    named.append((patch, ticks[nearest][0]))
    return named


def _highlighted(ax):
    """Grey is context only where cs.plot(highlight=...) drew it; anywhere else it is a colour like any other."""
    return getattr(ax, "_cellstyle_highlight", False) or HIGHLIGHT.get()


def conflicts(figure):
    """Theme colours as drawn, as (conflicts, unverified). conflicts: (axes index, label, colour drawn, theme colour)
    for every mark, and every legend symbol shown, of a theme group drawn in another colour (or, for a symbol, in
    none). unverified: (axes index, label) for theme groups whose marks cannot be read: legend stand-ins with no
    mark behind them (seaborn box and violin, Scanpy) even when another labelled mark of the group can be read,
    groups on ticks whose marks carry several colours or none, and theme colours (or desaturated versions) that
    encode groups no label names. Grey counts as intentional only in cs.plot(highlight=...) panels."""
    colors, found, unverified, everywhere = project().get("colors", {}), [], [], set()
    if not colors:
        return found, unverified
    context, filled = any(_highlighted(ax) for ax in figure.axes), set()

    def judge(index, label, drawn, grey):
        wrong = sorted(drawn - {colors[label]} - ({GREY} if grey else set()))
        if wrong:
            found.append((index, label, wrong[0], colors[label]))
        return bool(drawn)

    def shown(index, legend, grey, filled):
        # A hollow symbol for a group whose marks are filled misreports it as much as a wrong colour.
        if legend is not None and legend.get_visible():
            for handle, text in zip(legend.legend_handles, legend.get_texts()):
                if text.get_text() in colors:
                    edges = to_rgba_array(handle.get_edgecolor()) if hasattr(handle, "get_edgecolor") else []
                    strokes = {to_hex(c[:3]) for c in edges if c[-1]}
                    # Lines and error bars are strokes; only a fillable symbol (patch, marker) can be hollow.
                    hollow = isinstance(handle, (Patch, PathCollection)) and text.get_text() in filled
                    drawn = _colours(handle) or ({"none"} if hollow else strokes)
                    judge(index, text.get_text(), drawn, grey)
        return [text.get_text() for text in legend.get_texts()] if legend is not None else []

    for index, ax in enumerate(figure.axes):
        grey, read, marks, unnamed = _highlighted(ax), set(), set(), []
        handles = [(h, l) for h, l in zip(*ax.get_legend_handles_labels()) if l in colors]
        proxied = {label for handle, label in handles if not _draws_data(handle, ax)}
        for handle, label in handles:
            if _draws_data(handle, ax) and judge(index, label, _colours(handle), grey):
                read.add(label)
        for artist in [*ax.collections, *ax.patches]:
            group = str(getattr(artist, "_cellstyle_group", None))
            if group in colors and judge(index, group, _colours(artist), grey):
                marks.add(group)
        bars = _bar_names(ax, colors)
        for patch, name in bars:
            if judge(index, name, _colours(patch), grey):
                marks.add(name)
        ambiguous, claims = set(), set(colors)
        # Names on both axes: a matrix (dot plot, heatmap) whose colours encode values, not groups.
        matrix = all(_names(axis) for axis in (ax.xaxis, ax.yaxis))
        for name, drawn in ({} if matrix else _at_ticks(ax, skip=[patch for patch, _ in bars])).items():
            if name in colors:
                if len(drawn - {GREY}) <= 1 and drawn and judge(index, name, drawn, grey):
                    marks.add(name)
                elif len(drawn - {GREY}) > 1 and colors[name] in drawn:
                    # Several colours at the tick, one of them this name's: it cannot be read which marks it is.
                    # Several colours none of which is this name's encode something else (donors): no claim.
                    ambiguous.add(name)
                elif len(drawn - {GREY}) > 1:
                    claims.discard(name)
            elif len(drawn) > 1:
                unnamed += [n for colour in drawn for n in _near(colour, colors)]
        # A label is verified by marks cellstyle can attribute, or by labelled marks when no stand-in of it hides
        # others; marks of several colours at its tick keep it unverified, whatever else reads correctly.
        verified = (marks | (read - proxied)) - ambiguous
        # cs.restyle tied these names to their marks by colour (one colour per name, every filled mark one of them).
        keyed = getattr(ax, "_cellstyle_keyed", {})
        fills = set().union(set(), *(_colours(artist) for artist in [*ax.collections, *ax.patches])) if keyed else set()
        verified |= {label for label, colour in keyed.items() if label in colors and colour == colors[label] and colour in fills}
        # Labels of the source handles count too: a legend merged into the figure must not erase them.
        legend = [l for _, l in handles] + shown(index, ax.get_legend(), grey, read | marks)
        ticks = [n for axis in (ax.xaxis, ax.yaxis) for n, _ in _names(axis)]
        ticks = [n for n in ticks if n in claims]
        if matrix:
            ticks = []
        elif any(c.get_array() is not None for c in ax.collections):
            # Marks coloured by a value say nothing about a group's colour: only ticks with group colours count.
            ticks = [n for n in ticks if _at_ticks(ax).get(n)]
        unverified += [(index, label) for label in dict.fromkeys([*legend, *ticks, *unnamed])
                       if label in colors and label not in verified]
        everywhere |= verified
        filled |= read | marks
    named = {label for _, label in unverified}
    unverified += [(None, label) for legend in figure.legends for label in shown(None, legend, context, filled)
                   if label in colors and label not in everywhere | named]
    return found, unverified


def apply_colors(figure):
    """Give every mark labelled with a theme value its theme colour (labelled marks, cellstyle group marks, and bars
    named by the tick under them), and their legend entries with them. A group is repainted only where every one of
    its marks, in every panel, can be repainted (or already shows the theme colour): a legend stand-in, a group
    named on ticks, or a panel drawn with an explicit palette= keeps it as drawn everywhere, so panels and legends
    never disagree. cs.restyle reports what was left."""
    colors = project().get("colors", {})
    if not colors or EXPLICIT.get():
        return
    plan, blocked = [], set()
    for ax in figure.axes:
        explicit = getattr(ax, "_cellstyle_explicit", False)
        groups = [(artist, str(artist._cellstyle_group)) for artist in [*ax.collections, *ax.patches]
                  if str(getattr(artist, "_cellstyle_group", None)) in colors]
        marks = [] if explicit else groups + _bar_names(ax, colors)
        handles = [(h, l) for h, l in zip(*ax.get_legend_handles_labels())
                   if l in colors and not (_highlighted(ax) and _hex(_look(h)) == GREY)]
        covered = {label for _, label in marks}
        unsafe = {l for h, l in handles if explicit or not _draws_data(h, ax)} - covered
        unsafe |= {n for axis in (ax.xaxis, ax.yaxis) for n, _ in _names(axis) if n in colors} - covered
        at_ticks = _at_ticks(ax)
        blocked |= {label for label in unsafe if at_ticks.get(label) != {colors[label]}}
        if not explicit:
            plan.append((ax, marks, handles))
    painted = {}
    for ax, marks, handles in plan:
        painted[ax] = set()
        for artist, label in [*marks, *((h, l) for h, l in handles if _draws_data(h, ax) or l in {m for _, m in marks})]:
            if label not in blocked:
                _paint(artist, colors[label])
                painted[ax].add(label)
    anywhere = set().union(*painted.values())
    for legend, done in [*((ax.get_legend(), painted[ax]) for ax in painted), *((legend, anywhere) for legend in figure.legends)]:
        if legend is not None and not getattr(legend, "_cellstyle_final", False):
            for handle, text in zip(legend.legend_handles, legend.get_texts()):
                if text.get_text() in done:
                    _paint(handle, colors[text.get_text()])
