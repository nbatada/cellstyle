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
from matplotlib.colors import to_hex, to_rgb, to_rgba_array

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


def conflicts(figure):
    """(axes index, label, colour drawn, colour in the theme) for every labelled artist that breaks the theme."""
    colors, found = project().get("colors", {}), []
    for index, ax in enumerate(figure.axes):
        for handle, label in zip(*ax.get_legend_handles_labels()):
            if label in colors and _hex(_look(handle)) not in (None, GREY, colors[label]):
                found.append((index, label, _hex(_look(handle)), colors[label]))
        for bars in ax.containers:
            names = [tick.get_text() for tick in ax.get_xticklabels()]
            if hasattr(bars, "patches") and len(bars.patches) == len(names):
                found += [(index, name, _hex(patch.get_facecolor()), colors[name]) for name, patch in zip(names, bars.patches)
                          if name in colors and _hex(patch.get_facecolor()) != colors[name]]
    return found


def apply_colors(figure):
    """Give every artist labelled with a theme value its theme colour (legend entries, and bars named by their ticks)."""
    colors = project().get("colors", {})
    if not colors or EXPLICIT.get():
        return
    explicit = [ax for ax in figure.axes if getattr(ax, "_cellstyle_explicit", False)]
    for ax in figure.axes:
        if ax in explicit:
            continue
        for handle, label in zip(*ax.get_legend_handles_labels()):
            if label in colors and _hex(_look(handle)) != GREY:
                _paint(handle, colors[label])
        # Unlabelled artists drawn for one group (PCA points, ellipses) follow that group's colour.
        for artist in [*ax.collections, *ax.patches]:
            group = getattr(artist, "_cellstyle_group", None)
            if group is not None and str(group) in colors:
                _paint(artist, colors[str(group)])
        names = [tick.get_text() for tick in ax.get_xticklabels()]
        for bars in ax.containers:
            if hasattr(bars, "patches") and len(bars.patches) == len(names) and bars.get_label().startswith("_"):
                for name, patch in zip(names, bars.patches):
                    if name in colors:
                        patch.set_facecolor(colors[name])
    for legend in [*(ax.get_legend() for ax in figure.axes if ax not in explicit), *figure.legends]:
        if legend is not None and not getattr(legend, "_cellstyle_final", False):
            for handle, text in zip(legend.legend_handles, legend.get_texts()):
                if text.get_text() in colors and _hex(_look(handle)) != GREY:
                    _paint(handle, colors[text.get_text()])
