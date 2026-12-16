import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.text import Text

import cellstyle as cs


def _boxes(fig, texts):
    fig.canvas.draw()
    return [Text.get_window_extent(t, fig.canvas.get_renderer()) for t in texts]  # the name, not its leader


def test_direct_labels_spread_crowded_line_ends_and_draw_leaders():
    fig, ax = plt.subplots(figsize=(3, 2), layout="constrained")
    for name, end in [("Low", 1.0), ("Mid", 1.02), ("High", 1.04), ("Top", 3)]:
        ax.plot([0, 1, 2], [0, end / 2, end], label=name)
    ax.legend()
    cs.direct_labels(ax)
    assert ax.get_legend() is None and [t.get_text() for t in ax.texts] == ["Low", "Mid", "High", "Top"]
    boxes = _boxes(fig, ax.texts)
    assert not any(a.overlaps(b) for i, a in enumerate(boxes) for b in boxes[i + 1:])
    assert [t.arrow_patch.get_visible() for t in ax.texts] == [True, True, True, False]
    assert cs.check(fig)["status"] == "PASS"
    plt.close(fig)


def test_direct_labels_name_stacked_segments_beside_last_bar():
    fig, ax = plt.subplots(figsize=(3, 2), layout="constrained")
    bottom = np.zeros(3)
    for name, values in [("G1", [60, 50, 70]), ("S", [30, 30, 20]), ("G2M", [10, 20, 10])]:
        ax.bar(["A", "B", "C"], values, bottom=bottom, label=name)
        bottom += values
    ax.legend()
    cs.direct_labels(ax)
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    last = ax.patches[2].get_window_extent(renderer)
    for text, middle in zip(ax.texts, [35, 80, 95]):
        box = text.get_window_extent(renderer)
        assert box.x0 > last.x1 and abs(ax.transData.inverted().transform((0, (box.y0 + box.y1) / 2))[1] - middle) < 8
    plt.close(fig)


def test_counts_under_line_up_with_ticks_below_axis_title_and_follow_restyle():
    fig, ax = plt.subplots(figsize=(3, 2), layout="constrained")
    ax.step([0, 6, 12], [100, 70, 40], label="Arm A")
    ax.set(xticks=[0, 6, 12], xlabel="Months")
    cs.counts_under(ax, pd.DataFrame({0: [100], 6: [70], 12: [1234]}, index=["Arm A"]), title="No. at risk")
    cs.restyle(fig, size_mm=(80, 60))
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    numbers = [t for t in ax.texts if t.get_text() in ("100", "70", "1,234")]
    title = ax.xaxis.label.get_window_extent(renderer)
    for text, tick in zip(numbers, [0, 6, 12]):
        box = text.get_window_extent(renderer)
        assert box.y1 < title.y0 and abs((box.x0 + box.x1) / 2 - ax.transData.transform((tick, 0))[0]) < 1
        assert text.get_fontsize() == fig._cellstyle_roles["xtick.labelsize"]
    names = [t for t in ax.texts if t.get_text() in ("No. at risk", "Arm A")]
    assert all(t.get_window_extent(renderer).x1 < min(n.get_window_extent(renderer).x0 for n in numbers) for t in names)
    assert cs.check(fig)["status"] == "PASS"
    plt.close(fig)


def test_group_axis_spans_ticks_and_moves_axis_title_below():
    fig, ax = plt.subplots(figsize=(3, 2), layout="constrained")
    ax.bar(["CD4 T", "CD8 T", "NK", "B", "Mono"], [1, 2, 3, 4, 5])
    ax.set_xlabel("Cell type")
    cs.group_axis(ax, ["T and NK", "T and NK", "T and NK", "B", "Myeloid"])
    cs.counts_under(ax, {"CD4 T": 10, "CD8 T": 20, "NK": 30, "B": 40, "Mono": 50})
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    names = {t.get_text(): t.get_window_extent(renderer) for t in ax.texts}
    ticks = [t.get_window_extent(renderer) for t in ax.get_xticklabels()]
    title = ax.xaxis.label.get_window_extent(renderer)
    assert all(names[g].y1 < min(b.y0 for b in ticks) and names[g].y0 > title.y1 for g in ("T and NK", "B", "Myeloid"))
    assert abs((names["T and NK"].x0 + names["T and NK"].x1) / 2 - ax.transData.transform((1, 0))[0]) < 1
    assert names["10"].y1 < title.y0
    assert cs.check(fig)["status"] == "PASS"
    plt.close(fig)


def test_new_groups_take_colours_in_sorted_order_whatever_the_plot_order():
    from cellstyle.project import _session
    _session.clear()
    first = cs.group_colours(["S", "G2M", "G1"])
    _session.clear()
    assert cs.group_colours(["G1", "G2M", "S"]) == {k: first[k] for k in ["G1", "G2M", "S"]}
    _session.clear()


def test_missing_stack_level_is_named_in_the_column_on_a_leader():
    fig, ax = plt.subplots(figsize=(3, 2), layout="constrained")
    bottom = np.zeros(2)
    for name, values in [("G1", [60, 80]), ("G2M", [40, 0])]:
        ax.bar(["A", "B"], values, bottom=bottom, label=name)
        bottom += values
    ax.legend()
    cs.direct_labels(ax)
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    last = ax.patches[1].get_window_extent(renderer)
    g2m = ax.texts[1]
    assert Text.get_window_extent(g2m, renderer).x0 > last.x1 and g2m.arrow_patch.get_visible()
    plt.close(fig)


def test_counts_under_take_hollow_point_colours():
    fig, ax = plt.subplots(figsize=(3, 2), layout="constrained")
    ax.scatter([0, 1], [1, 2], facecolors="none", edgecolors="red", label="Arm A")
    ax.errorbar([0, 1], [1, 2], yerr=.1)
    ax.set_xticks([0, 1])
    cs.counts_under(ax, pd.DataFrame({0: [5], 1: [3]}, index=["Arm A"]))
    assert [t for t in ax.texts if t.get_text() == "Arm A"][0].get_color() is not None
    plt.close(fig)


def test_direct_labels_keep_the_legend_when_stacks_are_zoomed_out_of_view():
    fig, ax = plt.subplots(figsize=(3, 2), layout="constrained")
    ax.bar(["A", "B"], [1, 2], label="x")
    ax.bar(["A", "B"], [1, 1], bottom=[1, 2], label="y")
    ax.set_xlim(5, 6)
    ax.legend()
    cs.direct_labels(ax)
    assert ax.get_legend() is not None and not ax.texts
    plt.close(fig)


def test_group_title_clear_on_first_draw_and_in_a_deep_copy():
    import copy
    fig, ax = plt.subplots(figsize=(3, 2.5))
    # Ticks named by hand: a categorical axis cannot be deep-copied on Python 3.14 (matplotlib's itertools.count).
    ax.bar(range(4), [1, 2, 3, 4])
    ax.set_xticks(range(4), ["a", "b", "c", "d"])
    ax.set_xlabel("cell type")
    cs.group_axis(ax, ["L1", "L1", "L2", "L2"])
    cs.counts_under(ax, {"a": 10, "b": 20, "c": 30, "d": 40})
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    group = next(t for t in ax.texts if t.get_text() == "L1").get_window_extent(renderer)
    assert ax.xaxis.label.get_window_extent(renderer).y1 <= group.y0
    work = copy.deepcopy(fig)
    work.set_size_inches(6, 5)
    work.canvas.draw()
    renderer, wax = work.canvas.get_renderer(), work.axes[0]
    tick = wax.xaxis.get_ticklabels()[0].get_window_extent(renderer)
    count = next(t for t in wax.texts if t.get_text() == "10").get_window_extent(renderer)
    assert abs((tick.x0 + tick.x1) - (count.x0 + count.x1)) < 2


def test_count_row_names_follow_series_recoloured_later():
    from matplotlib.colors import to_hex
    fig, ax = plt.subplots(figsize=(3, 2.5))
    line, = ax.plot([0, 1, 2], [1, .8, .6], label="Arm A")
    ax.plot([0, 1, 2], [1, .7, .5], label="Arm B")
    ax.legend()
    cs.counts_under(ax, pd.DataFrame({0: [10, 12], 1: [8, 9], 2: [5, 7]}, index=["Arm A", "Arm B"]), colours={"Arm B": "#123456"})
    cs.restyle(fig)
    line.set_color("#cc0000")
    fig.canvas.draw()
    names = {t.get_text(): to_hex(t.get_color()) for t in ax.texts}
    assert names["Arm A"] == "#cc0000" and names["Arm B"] == "#123456"


def test_bar_series_ending_in_nan_is_named_at_its_last_drawn_bar():
    fig, ax = plt.subplots(figsize=(3, 2.5))
    ax.bar([0, 1, 2], [1, 2, np.nan], label="A")
    ax.bar([0, 1, 2], [1, 1, 1], bottom=[1, 2, 0], label="B")
    ax.legend()
    cs.direct_labels(ax)
    fig.canvas.draw()
    name = next(t for t in ax.texts if t.get_text() == "A")
    assert np.isfinite(name.xy).all() and name.xy[1] == 1


def test_stack_zoomed_vertically_keeps_legend_when_a_level_is_hidden():
    fig, ax = plt.subplots(figsize=(3, 2.5))
    ax.bar([0, 1], [10, 10], label="low")
    ax.bar([0, 1], [10, 10], bottom=[10, 10], label="high")
    ax.legend()
    ax.set_ylim(0, 5)
    cs.direct_labels(ax)
    assert ax.get_legend() is not None
    ax.set_ylim(0, 15)
    cs.direct_labels(ax)
    fig.canvas.draw()
    high = next(t for t in ax.texts if t.get_text() == "high")
    assert high.xy[1] == 12.5


def test_reversed_x_axis_keeps_legend():
    fig, ax = plt.subplots()
    ax.bar([0, 1], [1, 1], label="low")
    ax.bar([0, 1], [1, 1], bottom=[1, 1], label="high")
    ax.legend()
    ax.invert_xaxis()
    cs.direct_labels(ax)
    assert ax.get_legend() is not None and not ax.texts


def test_counts_under_thousands_formatted_numeric_ticks():
    from matplotlib.ticker import StrMethodFormatter
    fig, ax = plt.subplots()
    ax.plot([0, 20000], [1, 0])
    ax.set_xticks([0, 10000, 20000])
    ax.xaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
    cs.counts_under(ax, {0: 100, 10000: 80, 20000: 60})
    assert {"100", "80", "60"} <= {t.get_text() for t in ax.texts}


def test_direct_labels_says_why_it_keeps_the_legend():
    import warnings
    import matplotlib.pyplot as plt
    import pytest
    import cellstyle as cs
    fig, ax = plt.subplots()
    for i in range(7):
        ax.plot([0, 1], [i, i + 1], label=f"S{i}")
    ax.legend()
    with pytest.warns(UserWarning, match="7 series, more than max_series=6"):
        cs.direct_labels(ax)
    assert ax.get_legend() is not None
    plt.close(fig)
