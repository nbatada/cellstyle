import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest

import cellstyle as cs

TERMS = ["positive regulation of T cell activation (GO:0050870)",
         "antigen processing and presentation of exogenous peptide antigen via MHC class II (GO:0019886)",
         "HALLMARK_TNFA_SIGNALING_VIA_NFKB", "neutrophil degranulation (R-HSA-6798695)"]


def test_abbreviate_go_and_msigdb_names():
    assert cs.abbreviate(TERMS[0]) == "pos. reg. of T cell activation"
    assert cs.abbreviate(TERMS[2]) == "TNFA SIGNALING VIA NFKB"
    assert cs.abbreviate("negative regulation of intrinsic apoptotic signaling pathway") == \
        "neg. reg. of intrinsic apoptotic signaling"


def test_long_category_labels_fit_and_are_listed():
    fig, ax = cs.figure("nature-single", 60)
    ax.barh(range(len(TERMS)), [3, 5, 2, 4])
    ax.set_yticks(range(len(TERMS)), TERMS)
    cs.style_plot(fig)
    renderer = fig.canvas.get_renderer()
    assert all(label.get_window_extent(renderer).x0 >= 0 for label in ax.get_yticklabels())
    table = cs.label_map(fig)
    assert set(table["original"]) <= set(TERMS) and len(table)
    assert all(label.get_text().count("\n") <= 2 for label in ax.get_yticklabels())
    plt.close(fig)


def test_plot_orders_by_value_flips_long_names_and_highlights():
    data = pd.DataFrame({"cell": np.repeat(["Plasmacytoid dendritic cells", "Classical monocytes", "B"], 40),
                         "score": np.repeat([0., 2., 1.], 40) + np.random.default_rng(0).normal(0, .1, 120)})
    ax = cs.plot(data, "cell", "score", highlight=["Classical monocytes"])
    labels = [t.get_text().replace("\n", " ") for t in ax.get_yticklabels()]
    assert labels == ["Classical monocytes", "B", "Plasmacytoid dendritic cells"]
    colours = {tuple(np.round(c.get_facecolor()[0][:3], 2)) for c in ax.collections if len(c.get_offsets())}
    assert (.74, .74, .74) in colours and len(colours) == 2
    with pytest.raises(ValueError, match="highlight"):
        cs.plot(data, "cell", "score", highlight=["T cells"])
    plt.close("all")


def test_slide_sizes_thicken_marks_name_lines_and_headline():
    fig, ax = cs.figure("slide-half")
    for name in ("Donor 1", "Donor 2"):
        ax.plot([0, 1, 2], np.arange(3) + len(ax.lines), marker="o", label=name)
    ax.legend()
    cs.headline(fig, "Response rises with dose", note="n = 2 donors")
    cs.style_plot(fig)
    assert ax.get_legend() is None and [t.get_text() for t in ax.texts] == ["Donor 1", "Donor 2"]
    assert ax.lines[0].get_linewidth() == pytest.approx(2.5 * matplotlib.rcParamsDefault["lines.linewidth"])
    assert ax.xaxis.label.get_fontsize() == 18 and not ax.spines["left"].get_visible()
    assert fig._suptitle.get_text() == "Response rises with dose"
    plt.close(fig)


def test_check_flags_bars_of_means_and_styles_load():
    fig, ax = plt.subplots()
    ax.bar(["A", "B"], [1, 2], yerr=[.1, .2])
    assert "BARS_HIDE_OBSERVATIONS" in {d["code"] for d in cs.check_plot(fig)["diagnostics"]}
    plt.close(fig)
    with plt.style.context("cellstyle.presentation"):
        assert matplotlib.rcParams["axes.labelsize"] == 18


def test_slides_handle_line_collections_and_categorical_lines():
    fig, ax = cs.figure("slide-half")
    ax.errorbar([0, 1], [1, 2], yerr=[.1, .2])
    ax.plot(["before", "after"], [1, 2], label="Treatment")
    ax.plot(["before", "after"], [2, 3], label="Control")
    ax.legend()
    cs.style_plot(fig)
    assert {t.get_text() for t in ax.texts} == {"Treatment", "Control"}
    plt.close(fig)


def test_label_map_keeps_every_original_when_shortened_labels_collide():
    names = [f"antigen processing and presentation of exogenous peptide antigen via MHC class {n}" for n in ("I", "II")]
    fig, ax = cs.figure((40, 15))
    ax.barh([0, 1], [1, 2])
    ax.set_yticks([0, 1], names)
    cs.style_plot(fig)
    table = cs.label_map(fig)
    assert set(table["original"]) == set(names) and table["shown"].nunique() == 1
    plt.close(fig)


def test_empty_series_keeps_legend_and_large_ticks_keep_precision():
    fig, ax = cs.figure("slide-half")
    ax.plot([], [], label="Treatment")
    ax.legend()
    cs.style_plot(fig)
    assert ax.get_legend() is not None
    plt.close(fig)
    fig, ax = plt.subplots()
    ax.plot([10000.002, 10000.006], [0, 1])
    cs.style_plot(fig)
    fig.canvas.draw()
    labels = [t.get_text() for t in ax.get_xticklabels() if t.get_text()]
    assert len(set(labels)) == len(labels)
    fig, ax = plt.subplots()
    ax.plot([0, 50000], [0, 1])
    cs.style_plot(fig)
    fig.canvas.draw()
    assert "50,000" in [t.get_text() for t in ax.get_xticklabels()]
    plt.close("all")


def test_slide_dot_size_guide_matches_scaled_dots():
    fig, ax = cs.figure("slide-half")
    cs.pl.dotplot(pd.DataFrame([[1.]]), pd.DataFrame([[1.]]), colour_label="Mean", size_label="Fraction", ax=ax)
    cs.style_plot(fig)
    largest = ax.get_legend().legend_handles[3]
    assert largest.get_markersize() ** 2 == pytest.approx(ax.collections[0].get_sizes()[0])
    plt.close(fig)


def test_hollow_markers_are_named_in_their_edge_colour():
    fig, ax = cs.figure("slide-half")
    ax.scatter([0, 1], [0, 1], facecolors="none", edgecolors="#D55E00", label="Hollow")
    ax.legend()
    cs.style_plot(fig)
    assert [t.get_text() for t in ax.texts] == ["Hollow"]
    plt.close(fig)


def test_reference_line_label_stays_on_the_axes():
    fig, ax = cs.figure("slide-half")
    ax.plot([2020, 2025], [0, 2], label="Trend")
    ax.axhline(1, label="Threshold")
    ax.legend()
    cs.style_plot(fig)
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    threshold = [t for t in ax.texts if t.get_text() == "Threshold"][0]
    assert fig.bbox.contains(*threshold.get_window_extent(renderer).p0)
    plt.close(fig)


def test_restyling_a_slide_keeps_its_gridlines():
    fig, ax = cs.figure("slide-half")
    ax.plot([0, 1, 2], [0, 5, 3])
    cs.style_plot(fig)
    cs.style_plot(fig)
    assert any(line.get_visible() for line in ax.yaxis.get_gridlines())
    plt.close(fig)


def test_slide_panel_letters_keep_their_size_and_colorbars_keep_precision():
    fig, axes = cs.panels("ab", size="slide")
    image = axes["a"].imshow([[10000.001, 10000.003]])
    bar = cs.colorbar(image, axes["a"], "Score")
    cs.style_plot(fig)
    assert [t.get_fontsize() for t in axes["a"].texts] == [fig._cellstyle_roles["letter"]]
    fig.canvas.draw()
    labels = [t.get_text() for t in bar.ax.get_yticklabels()]
    assert len(set(labels)) == len(labels)
    plt.close(fig)


def test_direct_labels_use_slide_size_and_stay_on_the_visible_data():
    fig, ax = cs.figure("slide-half")
    ax.plot(np.arange(101), np.arange(101), label="Visible")
    ax.set_xlim(0, 10)
    ax.legend()
    cs.style_plot(fig)
    label = [t for t in ax.texts if t.get_text() == "Visible"][0]
    assert label.xy[0] <= 10
    assert label.get_fontsize() == fig._cellstyle_roles["legend.fontsize"]
    plt.close(fig)
