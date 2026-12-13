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


def project():
    """The project theme in force, as a dict ({} when there is no cellstyle.json)."""
    path = _explicit or next((folder / NAME for folder in [Path.cwd(), *Path.cwd().parents] if (folder / NAME).is_file()), None)
    if path is None:
        return {}
    modified = path.stat().st_mtime
    if _loaded.get(path, (None,))[0] != modified:
        theme = json.loads(path.read_text(encoding="utf-8"))
        if set(theme) - KEYS:
            raise ValueError(f"{path}: unknown keys {sorted(set(theme) - KEYS)}; allowed are {sorted(KEYS)}")
        theme["colors"] = {str(name): to_hex(colour) for name, colour in theme.get("colors", {}).items()}
        pairs = _confusable(theme["colors"])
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
    return text.replace("\u2212", "-").replace(".", "", 1).lstrip("-").isdigit()


def _at_ticks(ax):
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
            if not len(faces):
                continue
            if isinstance(artist, PathCollection) and artist.get_offset_transform() == ax.transData:
                offsets = np.asarray(artist.get_offsets(), dtype=float).reshape(-1, 2)
                if len(offsets):
                    add(offsets[:, i], faces)
            else:
                limits = artist.get_datalim(ax.transData)
                add((limits.min[i] + limits.max[i]) / 2, faces[:1])
        for patch in ax.patches:
            box = patch.get_window_extent().transformed(ax.transData.inverted())
            if box.width * box.height:
                add((box.min[i] + box.max[i]) / 2, to_rgba_array(patch.get_facecolor()))
    return found


def conflicts(figure):
    """Theme colours as drawn, as (conflicts, unverified). conflicts: (axes index, label, colour drawn, theme colour)
    for every mark, and every legend symbol shown, of a theme group drawn in another colour. unverified: (axes index,
    label) for theme groups whose marks cannot be read: legend stand-ins with no mark behind them (seaborn box and
    violin, Scanpy), groups on ticks whose marks carry several colours or none, and theme colours that encode
    groups no label names (dodged hue without a legend). Highlight grey is intentional and never a conflict."""
    colors, found, unverified, everywhere = project().get("colors", {}), [], [], set()
    if not colors:
        return found, unverified
    by_colour = {}
    for name, colour in colors.items():
        by_colour.setdefault(colour, []).append(name)

    def judge(index, label, drawn):
        wrong = sorted(drawn - {colors[label], GREY})
        if wrong:
            found.append((index, label, wrong[0], colors[label]))
        return bool(drawn)

    def shown(index, legend):
        if legend is not None and legend.get_visible():
            for handle, text in zip(legend.legend_handles, legend.get_texts()):
                if text.get_text() in colors:
                    judge(index, text.get_text(), _colours(handle))
        return [text.get_text() for text in legend.get_texts()] if legend is not None else []

    for index, ax in enumerate(figure.axes):
        verified, unnamed = set(), []
        handles = [(h, l) for h, l in zip(*ax.get_legend_handles_labels()) if l in colors]
        for handle, label in handles:
            if _draws_data(handle, ax) and judge(index, label, _colours(handle)):
                verified.add(label)
        for artist in [*ax.collections, *ax.patches]:
            group = str(getattr(artist, "_cellstyle_group", None))
            if group in colors and judge(index, group, _colours(artist)):
                verified.add(group)
        for name, drawn in _at_ticks(ax).items():
            if name in colors:
                if len(drawn - {GREY}) <= 1 and drawn and judge(index, name, drawn):
                    verified.add(name)
            elif len(drawn) > 1 and not _numeric(name):
                unnamed += [n for colour in drawn for n in by_colour.get(colour, [])]
        # Labels of the source handles count too: a legend merged into the figure must not erase them.
        legend = [l for _, l in handles] + shown(index, ax.get_legend())
        ticks = [n for axis in (ax.xaxis, ax.yaxis) for n, _ in _names(axis)]
        unverified += [(index, label) for label in dict.fromkeys([*legend, *ticks, *unnamed])
                       if label in colors and label not in verified]
        everywhere |= verified
    named = {label for _, label in unverified}
    unverified += [(None, label) for legend in figure.legends for label in shown(None, legend)
                   if label in colors and label not in everywhere | named]
    return found, unverified


def apply_colors(figure):
    """Give every mark labelled with a theme value its theme colour (labelled marks, cellstyle group marks, and bars
    named by their ticks), and their legend entries with them. A group is repainted only where every panel's marks
    of it can be repainted (or already show the theme colour): otherwise it keeps its drawn colours everywhere, so
    panels and legends never disagree. cs.restyle reports what was left."""
    colors = project().get("colors", {})
    if not colors or EXPLICIT.get():
        return
    plan, blocked = [], set()
    for ax in figure.axes:
        if getattr(ax, "_cellstyle_explicit", False):
            continue
        groups = [(artist, str(artist._cellstyle_group)) for artist in [*ax.collections, *ax.patches]
                  if str(getattr(artist, "_cellstyle_group", None)) in colors]
        names = [name for name, _ in _names(ax.xaxis)]
        bars = [(patch, name) for container in ax.containers
                if hasattr(container, "patches") and len(container.patches) == len(names) and container.get_label().startswith("_")
                for name, patch in zip(names, container.patches) if name in colors]
        handles = [(h, l) for h, l in zip(*ax.get_legend_handles_labels()) if l in colors and _hex(_look(h)) != GREY]
        safe = {g for _, g in groups} | {n for _, n in bars} | {l for h, l in handles if _draws_data(h, ax)}
        at_ticks = _at_ticks(ax)
        present = {l for _, l in handles} | {n for axis in (ax.xaxis, ax.yaxis) for n, _ in _names(axis) if n in colors}
        blocked |= {label for label in present - safe if at_ticks.get(label) != {colors[label]}}
        plan.append((ax, groups + bars, handles, safe))
    painted = {}
    for ax, marks, handles, safe in plan:
        painted[ax] = safe - blocked
        for artist, label in marks:
            if label in painted[ax]:
                _paint(artist, colors[label])
        for handle, label in handles:
            if label in painted[ax]:
                _paint(handle, colors[label])
    anywhere = set().union(*painted.values())
    for legend, done in [*((ax.get_legend(), painted[ax]) for ax in painted), *((legend, anywhere) for legend in figure.legends)]:
        if legend is not None and not getattr(legend, "_cellstyle_final", False):
            for handle, text in zip(legend.legend_handles, legend.get_texts()):
                if text.get_text() in done and _hex(_look(handle)) != GREY:
                    _paint(handle, colors[text.get_text()])
