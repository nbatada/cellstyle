from __future__ import annotations

from collections.abc import Sequence
from adjustText import adjust_text
from matplotlib.axes import Axes
from matplotlib.text import Text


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
