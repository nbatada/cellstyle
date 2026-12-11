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
    assert legend.get_texts()[0].get_fontsize() == 8.5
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
