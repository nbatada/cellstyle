"""Validate native legend keys before replacing panel legends."""

import numpy as np
from matplotlib.collections import LineCollection, PathCollection
from matplotlib.colors import to_rgba
from matplotlib.legend import Legend
from matplotlib.lines import Line2D
from matplotlib.offsetbox import DrawingArea
from matplotlib.patches import Rectangle


def _path(path):
    return (path.vertices.tobytes(), None if path.codes is None else path.codes.tobytes())


def _glyph_style(artist):
    """Read the glyph Matplotlib actually draws, including parts of an error bar."""
    if artist.get_path_effects():
        raise ValueError("unsupported legend path effects")
    if isinstance(artist, Line2D):
        marker = artist._marker
        marker_path = marker.get_path().transformed(marker.get_transform())
        return ("line", artist.get_visible(), artist.get_alpha(), artist.get_linewidth(),
                artist._unscaled_dash_pattern, to_rgba(artist.get_color()), _path(marker_path),
                artist.get_fillstyle(), artist.get_markersize(), artist.get_markeredgewidth(),
                to_rgba(artist.get_markerfacecolor()), to_rgba(artist.get_markeredgecolor()),
                to_rgba(artist.get_markerfacecoloralt()), artist.get_linestyle(),
                artist.get_dash_capstyle(), artist.get_solid_capstyle())
    if isinstance(artist, (PathCollection, LineCollection)):
        common = (artist.get_visible(), artist.get_alpha(), artist.get_facecolors().tobytes(),
                  artist.get_edgecolors().tobytes(), artist.get_linewidths().tobytes(),
                  repr(artist.get_linestyles()), artist.get_hatch())
        if isinstance(artist, PathCollection):
            return ("scatter", common, tuple(_path(p) for p in artist.get_paths()),
                    artist.get_sizes().tobytes())
        # The native error-bar handler draws one horizontal or vertical segment per bar.
        directions = tuple(np.sign(np.diff(segment, axis=0)).tobytes()
                           for segment in artist.get_segments())
        return ("segments", common, directions)
    if isinstance(artist, Rectangle):
        return ("patch", artist.get_visible(), artist.get_facecolor(), artist.get_edgecolor(),
                artist.get_linewidth(), artist.get_linestyle(), artist.get_hatch())
    raise ValueError(f"unsupported legend glyph {type(artist).__name__}")


def _keys(legend):
    # Each label has one DrawingArea. Unlike legend_handles it retains every
    # glyph for a composite entry (e.g. the point, caps and bars of an error bar).
    return legend._legend_handle_box.findobj(DrawingArea)


def _key_style(box):
    return tuple(_glyph_style(artist) for artist in box.get_children())


def merge_panel_legends(fig, title, roles):
    entries, styles, owners = {}, {}, {}
    legends = []
    handlers = {}
    for index, ax in enumerate(fig.axes, 1):
        legend = ax.get_legend()
        if legend is None or not ax.get_visible() or not legend.get_visible():
            continue
        labels = [t.get_text() for t in legend.get_texts()]
        if not labels:
            continue
        panel = ax.get_label() or str(index)
        if legends and legend.get_title().get_text() != legends[0].get_title().get_text():
            raise ValueError(f"Legend titles differ between panels {next(iter(owners.values()))} "
                             f"and {panel} for labels {labels!r}")
        handles, original_labels = ax.get_legend_handles_labels(legend._custom_handler_map)
        by_label = dict(zip(original_labels, handles))
        for label, proxy, box in zip(labels, legend.legend_handles, _keys(legend), strict=True):
            where = f"Panel {panel}, label {label!r}"
            if original_labels.count(label) > 1:
                raise ValueError(f"{where}: ambiguous source artists")
            handle = by_label.get(label, proxy)
            if handle is None or (label not in by_label and len(box.get_children()) != 1):
                raise ValueError(f"{where}: cannot recover the original legend symbol")
            if isinstance(handle, PathCollection):
                if (handle.get_array() is not None or len(handle.get_paths()) != 1 or
                        any(len(np.unique(values, axis=0)) > 1 for values in
                            (handle.get_sizes(), handle.get_facecolors(), handle.get_edgecolors()))):
                    raise ValueError(f"{where}: a varying scatter encoding needs an explicit legend key")
            # Rebuild the native key from the current artist. Panel legends can
            # be stale if the caller edited an artist after creating its legend.
            probe = Legend(ax, [handle], [label], fontsize=legend._fontsize,
                           markerscale=legend.markerscale, scatterpoints=legend.scatterpoints,
                           handler_map=legend._custom_handler_map)
            try:
                actual = _key_style(box)
                current = _key_style(_keys(probe)[0])
            except ValueError as exc:
                raise ValueError(f"{where}: {exc}") from exc
            if not actual or actual != current:
                raise ValueError(f"{where}: legend no longer matches its source artist")
            if label in styles and styles[label] != actual:
                raise ValueError(f"Panels {owners[label]} and {panel} disagree on legend label {label!r}")
            if label not in entries:
                entries[label] = handle
                handlers[handle] = legend.get_legend_handler(legend.get_legend_handler_map(), handle)
            styles[label] = actual
            owners.setdefault(label, panel)
        legends.append(legend)
    if not entries:
        return fig
    first = legends[0]
    merged = fig.legend(list(entries.values()), list(entries),
                        title=first.get_title().get_text() if title is None else title,
                        loc="outside right upper", frameon=False, handler_map=handlers,
                        fontsize=roles["legend.fontsize"], title_fontsize=roles["legend.title_fontsize"],
                        markerscale=first.markerscale, scatterpoints=first.scatterpoints,
                        handlelength=1, handletextpad=.4)
    try:
        for label, box in zip(entries, _keys(merged), strict=True):
            if _key_style(box) != styles[label]:
                raise ValueError(f"Shared key cannot reproduce panel {owners[label]}, label {label!r}")
    except Exception:
        merged.remove()
        raise
    # A key copied from colours the caller chose is not repainted by the project theme later.
    merged._cellstyle_final = any(getattr(legend.axes, "_cellstyle_explicit", False) for legend in legends)
    for legend in legends:
        legend.remove()
    return fig
