from __future__ import annotations

import warnings
from collections.abc import Sequence
from adjustText import adjust_text
from matplotlib.axes import Axes
from matplotlib.text import Text

from .theme import roles


def repel_labels(
    texts: Sequence[Text],
    ax: Axes,
    *,
    expand=(1.15, 1.25),
    force_text=(0.5, 0.7),
    force_points=(0.2, 0.3),
    leader_color="#777777",
    leader_width=0.6,
    leader_alpha=0.65,
):
    """Minimally repel existing Matplotlib text labels; cs.style_plot repeats it once the layout is final."""
    texts = list(texts)
    ax._cellstyle_repel = dict(texts=texts, home=[text.get_position() for text in texts], leaders=[],
                               options=dict(expand=expand, force_text=force_text, force_points=force_points,
                                            arrowprops=dict(arrowstyle="-", color=leader_color, lw=leader_width,
                                                            alpha=leader_alpha)))
    return _repel(ax)


def _repel(ax):
    record = ax._cellstyle_repel
    for leader in record["leaders"]:
        leader.remove()
    for text, home in zip(record["texts"], record["home"]):
        text.set_position(home)
    before = {*ax.texts, *ax.patches}
    legend = [ax.get_legend()] if ax.get_legend() is not None else []
    result = adjust_text(record["texts"], ax=ax, objects=legend or None, **record["options"])
    record["leaders"] = [artist for artist in (*ax.texts, *ax.patches) if artist not in before]
    return result


def margin_labels(ax, sides, span, rule=None):
    """List labels in the empty margins left and right of the data, each joined to its point by an elbow leader.

    sides: {"down": [(name, x, y), ...], "up": [...]} in reading order; span: the x range the data keeps;
    rule: a horizontal line kept out of the lists. cs.style_plot places them again once the layout is final.
    """
    ax._cellstyle_margin = dict(sides=sides, span=span, rule=rule, drawn=[])
    return _margin(ax)


def _margin(ax):
    record = ax._cellstyle_margin
    for artist in record["drawn"]:
        artist.remove()
    figure = ax.figure
    renderer = figure.canvas.get_renderer()
    size = roles(figure)["annotation"]
    pitch = 1.2 * renderer.points_to_pixels(size) / ax.bbox.height
    gap = renderer.points_to_pixels(3) / ax.bbox.width
    columns = {}
    for side, genes in record["sides"].items():
        genes = genes[:min(15, int(1 / pitch))]
        texts = [ax.text(0, 0, name, transform=ax.transAxes, fontsize=size, fontstyle="italic", color="#000000",
                         va="center", ha="right" if side == "down" else "left") for name, _, _ in genes]
        for text in texts:
            text._cellstyle_final = True
        columns[side] = (genes, texts, max((text.get_window_extent(renderer).width for text in texts), default=0) / ax.bbox.width)
    # The data keeps the middle; each list takes the width of its longest name plus the leader's stub.
    left, right = (width + 4 * gap if width else gap for width in (columns["down"][2], columns["up"][2]))
    if left + right > .6:
        warnings.warn(f"The label lists need about {(left + right) / .6 * ax.bbox.width / figure.dpi * 25.4:.0f} mm of panel width and "
                      f"this panel has {ax.bbox.width / figure.dpi * 25.4:.0f} mm, so they reach into the data. Use a wider panel or fewer labels.",
                      UserWarning, stacklevel=2)
        left, right = (.6 * side / (left + right) for side in (left, right))
    low, high = record["span"]
    unit = (high - low) / (1 - left - right)
    ax.set_xlim(low - left * unit, high + right * unit)
    if record["rule"] is not None:
        record["rule"].set_xdata([left, 1 - right])
    record["drawn"], record["shown"] = [], []
    to_axes = ax.transData + ax.transAxes.inverted()
    for side, (genes, texts, width) in columns.items():
        points = to_axes.transform([(x, y) for _, x, y in genes]) if genes else []
        edge, sign = (gap + width, 1) if side == "down" else (1 - gap - width, -1)
        height = 1 - pitch / 2
        heights = []
        for _, y in points:  # most significant first: each label at its point's height, or just below the one above
            height = min(y, height)
            heights.append(height)
            height -= pitch
        floor = pitch / 2
        for index in reversed(range(len(heights))):  # lift a column that ran past the x axis
            heights[index] = floor = max(heights[index], floor)
            floor += pitch
        for (name, _, _), text, point, height in zip(genes, texts, points, heights):
            text.set_position((edge, height))
            record["drawn"] += [text, *ax.plot([edge + sign * gap, edge + sign * 3 * gap, point[0]], [height, height, point[1]],
                                               transform=ax.transAxes, color="#909090", lw=.4, zorder=.5, solid_joinstyle="miter")]
            record["shown"].append({"shown": name, "original": name, "side": side, "rank": len(record["shown"]) + 1 - (len(columns["down"][0]) if side == "up" else 0)})
