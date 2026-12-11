import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest

import cellstyle as cs
from cellstyle.styling import _readable


def test_figure_uses_printed_size_and_journal_text():
    fig, ax = cs.figure("nature-single", 60)
    np.testing.assert_allclose(fig.get_size_inches() * 25.4, [89, 60])
    ax.set_xlabel("dose_ug_ml", fontsize=12)
    cs.style_plot(fig)
    assert ax.xaxis.label.get_text() == "Dose (µg/mL)" and ax.xaxis.label.get_fontsize() == 6.5
    np.testing.assert_allclose(fig.get_size_inches() * 25.4, [89, 60])
    with pytest.raises(ValueError, match="170"):
        cs.figure("nature-double", 200)
    plt.close("all")


def test_panels_letter_every_panel_and_merge_legends():
    fig, axes = cs.panels("ab")
    for ax in axes.values():
        ax.scatter([0, 1], [0, 1], label="Observed")
        ax.legend()
    cs.merge_legends(fig)
    assert [t.get_text() for ax in axes.values() for t in ax.texts] == ["a", "b"]
    assert all(ax.get_legend() is None for ax in axes.values()) and len(fig.legends) == 1
    plt.close(fig)


def test_plot_chooses_display_from_group_size():
    rng = np.random.default_rng(0)
    small = pd.DataFrame({"g": np.repeat(["A", "B"], 10), "v": rng.normal(size=20)})
    large = pd.DataFrame({"g": np.repeat(["A", "B"], 300), "v": rng.normal(size=600)})
    assert not cs.plot(small, "g", "v").patches
    assert len(cs.plot(large, "g", "v").collections) > 2
    dense = pd.DataFrame({"x": rng.normal(size=6000), "y": rng.normal(size=6000)})
    assert cs.plot(dense, "x", "y").collections[0].colorbar is not None
    with pytest.raises(ValueError, match="finite"):
        cs.plot(dense.assign(y=np.r_[np.nan, dense.y[1:]]), "x", "y")
    with pytest.raises(ValueError, match="pair and hue"):
        cs.plot(small.assign(d=np.tile(range(10), 2), h="x"), "g", "v", pair="d", hue="h")
    plt.close("all")


def test_readable_labels():
    assert [_readable(t) for t in ("il6_pg_ml", "time_h", "n_genes", "Extra sleep (h)", "dose_uM", "length_mm",
                                   "logfoldchanges", "cd8_frequency_pct", "x")] == [
        "il6 (pg/mL)", "Time (h)", "Genes detected", "Extra sleep (h)", "Dose (µM)", "Length (mm)",
        "log$_2$ fold change", "cd8 frequency (%)", "x"]


def test_plot_continuous_keeps_hue_and_labels_supplied_axes():
    data = pd.DataFrame({"dose": np.arange(20.), "response": np.arange(20.) ** .5,
                         "condition": pd.Categorical(["a", "b"] * 10, categories=["a", "b", "unused"])})
    fig, ax = cs.figure((90, 60))
    cs.plot(data, "dose", "response", hue="condition", ax=ax)
    assert (ax.get_xlabel(), ax.get_ylabel()) == ("dose", "response")
    assert [t.get_text() for t in ax.get_legend().get_texts()] == ["a", "b"]
    with pytest.raises(ValueError, match="pools"):
        cs.plot(pd.concat([data] * 300), "dose", "response", hue="condition")
    plt.close("all")


def test_resized_legend_keeps_errorbar_symbol():
    from matplotlib.container import ErrorbarContainer
    fig, ax = plt.subplots()
    ax.errorbar([0, 1], [1, 2], yerr=[.1, .2], label="Mean ± SD")
    ax.legend(fontsize=12)
    cs.style_plot(ax)
    legend = ax.get_legend()
    assert legend.get_texts()[0].get_fontsize() == 6.5
    assert isinstance(ax.get_legend_handles_labels()[0][0], ErrorbarContainer) and len(legend.legend_handles) == 1
    ax.legend(fontsize=12).set_visible(False)
    cs.style_plot(ax)
    assert not ax.get_legend().get_visible()
    with pytest.raises(ValueError, match="missing"):
        cs.plot(pd.DataFrame({"x": np.arange(20.), "y": np.arange(20.), "g": [None] * 20}), "x", "y", hue="g")
    plt.close("all")


def test_resized_anchored_legend_stays_put_and_merge_keeps_errorbars():
    from matplotlib.container import ErrorbarContainer
    fig, ax = plt.subplots()
    ax.plot([0, 1], [0, 1], label="Observed")
    ax.legend(fontsize=12, loc="upper left", bbox_to_anchor=(1.02, 1))
    cs.style_plot(ax)
    box = ax.get_legend().get_window_extent(fig.canvas.get_renderer())
    assert fig.bbox.contains(box.x0, box.y0) and box.x0 > ax.get_window_extent().x1
    fig, axes = cs.panels("ab")
    for panel in axes.values():
        panel.errorbar([0, 1], [1, 2], yerr=.1, fmt="o", label="Mean ± SD")
        panel.legend()
    cs.merge_legends(fig)
    from matplotlib.collections import LineCollection
    from matplotlib.lines import Line2D
    box = fig.legends[0]._legend_handle_box
    assert box.findobj(LineCollection) and any(line.get_marker() == "o" for line in box.findobj(Line2D))
    plt.close("all")


@pytest.mark.parametrize("visits", [8, 9])
def test_auto_pair_preserves_donor_edges(visits):
    data = pd.DataFrame({"donor": np.repeat(["A", "B"], visits),
                         "visit": np.tile(np.arange(visits), 2),
                         "score": np.arange(2 * visits)})
    for frame in (data, data.drop(index=3)):
        fig, ax = cs.figure()
        assert cs.plot(frame, "visit", "score", pair="donor", ax=ax) is ax
        observed = [tuple(map(tuple, line.get_xydata())) for line in ax.lines]
        expected = []
        for _, donor in frame.groupby("donor"):
            points = list(zip(donor.visit, donor.score))
            expected.extend((a, b) for a, b in zip(points, points[1:]) if b[0] == a[0] + 1)
        assert sorted(observed) == sorted(expected)
        plt.close(fig)
    with pytest.raises(ValueError, match="Duplicate"):
        cs.plot(pd.concat([data, data.iloc[:1]]), "visit", "score", pair="donor")
    with pytest.raises(ValueError, match="pair and hue"):
        cs.plot(data, "visit", "score", pair="donor", hue="donor")
    if visits == 9:
        ax = cs.plot(data, "visit", "score")
        assert not ax.lines and len(ax.collections[0].get_offsets()) == len(data)
        plt.close(ax.figure)


def test_auto_scatter_identity_order_and_registry():
    from matplotlib.colors import to_hex
    data = pd.DataFrame({"dose": np.arange(20), "score": np.arange(20),
                         "arm": ["T", "C"] * 10})
    fig, axes = cs.panels("ab")
    mappings = []
    for ax, frame in zip(axes.values(), (data, data.iloc[::-1])):
        cs.plot(frame, "dose", "score", hue="arm", ax=ax)
        mappings.append({c.get_label(): to_hex(c.get_facecolor()[0]) for c in ax.collections})
        assert list(mappings[-1]) == list(frame.arm.unique())
    assert mappings[0] == mappings[1]
    cs.merge_legends(fig)
    legend = fig.legends[0]
    assert {t.get_text(): to_hex(h.get_facecolor()[0]) for t, h in
            zip(legend.get_texts(), legend.legend_handles)} == mappings[0]
    plt.close(fig)
    registry = cs.ColorRegistry()
    registry.register("T", "#ab35c0")
    ax = cs.plot(data[data.arm == "T"], "dose", "score", hue="arm", palette=registry)
    assert to_hex(ax.collections[0].get_facecolor()[0]) == registry["T"]
    plt.close(ax.figure)


@pytest.mark.parametrize("conflict", ["color", "marker", "linestyle", "title", "live color"])
def test_conflicting_legends_preserve_figure(conflict):
    fig, axes = cs.panels("ab")
    legends = []
    for panel, ax in axes.items():
        line, = ax.plot([0, 1], [0, 1], color="red" if panel == "b" and conflict == "color" else "blue",
                        marker="x" if panel == "b" and conflict == "marker" else "o",
                        linestyle="--" if panel == "b" and conflict == "linestyle" else "-", label="control")
        legends.append(ax.legend(title="visit" if panel == "b" and conflict == "title" else "arm"))
    if conflict == "live color":
        line.set_color("red")
    with pytest.raises(ValueError, match="control"):
        cs.merge_legends(fig)
    assert [ax.get_legend() for ax in axes.values()] == legends
    assert not fig.legends
    plt.close(fig)


@pytest.mark.parametrize("count", [6, 32, 202])
def test_group_dispatch_keeps_palette_on_observed_points(count):
    from matplotlib.colors import to_hex
    from matplotlib.collections import PathCollection
    colors = {"T": "#a100ff", "C": "#245577"}
    data = pd.DataFrame({"arm": np.repeat(["T", "C"], count), "group": "all",
                         "score": np.r_[np.linspace(2, 3, count), np.linspace(6, 7, count)]})
    ax = cs.plot(data, "group", "score", hue="arm", palette=colors)
    totals = {"T": 0, "C": 0}
    for points in ax.collections:
        if not isinstance(points, PathCollection) or points.get_zorder() not in (3, 4):
            continue
        values = points.get_offsets()[:, 1]
        if not len(values):
            continue
        identity = "T" if values[0] < 4 else "C"
        assert to_hex(points.get_facecolors()[0]) == colors[identity]
        totals[identity] += len(values)
    assert totals == {"T": count, "C": count}
    plt.close(ax.figure)


def test_errorbar_direction_and_hidden_legends():
    fig, axes = cs.panels("abc")
    for panel, ax in axes.items():
        error = {"xerr": .1} if panel == "b" else {"yerr": .1}
        ax.errorbar([0, 1], [1, 2], **error, label="estimate")
        ax.legend()
    axes["c"].get_legend().set_visible(False)
    with pytest.raises(ValueError, match="estimate"):
        cs.merge_legends(fig)
    axes["b"].set_visible(False)
    cs.merge_legends(fig)
    assert axes["b"].get_legend() is not None
    assert not axes["c"].get_legend().get_visible()
    plt.close(fig)


def test_variable_scatter_key_is_rejected_before_removing_legends():
    fig, axes = cs.panels("ab")
    for ax in axes.values():
        ax.scatter([0, 1], [0, 1], c=[0, 1], label="expression")
        ax.legend()
    with pytest.raises(ValueError, match="expression.*varying"):
        cs.merge_legends(fig)
    assert not fig.legends and all(ax.legend_ is not None for ax in axes.values())
    plt.close(fig)
