import json
import re
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest
from matplotlib.colors import to_hex

import cellstyle as cs
import importlib
theme = importlib.import_module("cellstyle.project")


@pytest.fixture(autouse=True)
def fresh_session(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(theme, "_session", {})
    yield
    plt.close("all")


def _adata(groups, n=40):
    anndata = pytest.importorskip("anndata")
    rng = np.random.default_rng(0)
    adata = anndata.AnnData(rng.normal(size=(n * len(groups), 3)), var=pd.DataFrame(index=["g1", "g2", "g3"]))
    adata.obs["cell"] = pd.Categorical(np.repeat(groups, n))
    adata.obsm["X_umap"] = rng.normal(size=(adata.n_obs, 2)) + np.repeat(np.arange(len(groups)) * 5, n)[:, None]
    return adata


def test_palette_matches_r():
    source = (Path(__file__).parents[1] / "r/cellstyle/R/project.R").read_text()
    r = re.findall(r'"(#[0-9A-F]{6})"', source[source.index(".palette <-"):source.index("group_colours <-")])
    assert r == theme.PALETTE


def test_group_keeps_its_colour_in_every_figure_and_cellstyle_json_wins(tmp_path):
    (tmp_path / "cellstyle.json").write_text(json.dumps({"colors": {"NK": "#0072B2"}}))
    first = cs.group_colours(["B", "T", "NK"])
    assert first["NK"] == "#0072b2" and "#0072b2" not in (first["B"], first["T"])
    assert cs.group_colours(["T", "Mono"])["T"] == first["T"]


def test_scanpy_umap_and_violin_get_the_same_colour_per_group():
    sc = pytest.importorskip("scanpy")
    adata = _adata(["B", "NK", "T"])
    ax = sc.pl.umap(adata, color="cell", show=False)
    cs.restyle(ax.figure)
    points = matplotlib.colors.to_rgba_array(ax.collections[0].get_facecolor())
    umap = {name: to_hex(points[np.flatnonzero(adata.obs.cell == name)[0]][:3]) for name in ("B", "NK", "T")}
    assert umap == cs.group_colours(["B", "NK", "T"]) and not len(ax.get_xticks())
    sub = adata[adata.obs.cell != "NK"].copy()
    sub.obs["cell"] = sub.obs.cell.cat.remove_unused_categories()
    sub.uns.pop("cell_colors", None)
    sc.pl.violin(sub, "g1", groupby="cell", show=False)
    fig = plt.gcf()
    cs.restyle(fig)
    fills = {to_hex(c.get_facecolor()[0][:3]) for c in fig.axes[0].collections if len(c.get_facecolor()) == 1}
    assert {umap["B"], umap["T"]} <= fills
    assert "TEXT_OUTSIDE_CANVAS" not in {d["code"] for d in cs.check(fig)["diagnostics"]}


def test_chosen_palette_is_kept():
    sns = pytest.importorskip("seaborn")
    data = pd.DataFrame({"x": np.arange(6.), "y": np.arange(6.), "arm": ["a", "b"] * 3})
    fig, ax = plt.subplots()
    sns.scatterplot(data, x="x", y="y", hue="arm", palette={"a": "#123456", "b": "#abcdef"}, ax=ax)
    cs.restyle(fig)
    assert {to_hex(c) for c in ax.collections[0].get_facecolor()} == {"#123456", "#abcdef"}


def test_on_data_names_are_moved_apart_at_annotation_size():
    sc = pytest.importorskip("scanpy")
    adata = _adata(["CD4 T cells", "CD8 T cells", "NK cells", "B cells"])
    adata.obsm["X_umap"] = adata.obsm["X_umap"] / 20  # groups on top of one another
    fig = sc.pl.umap(adata, color="cell", legend_loc="on data", return_fig=True)
    cs.restyle(fig)
    ax = fig.axes[0]
    names = [t for t in ax.texts if t.get_text() in set(adata.obs.cell)]
    assert {t.get_fontsize() for t in names} == {cs.theme.text_sizes()["annotation"]} and not ax.axison
    assert ax.collections[0].get_sizes().min() >= 4  # clusters read as filled shapes, not sparse dots
    assert "TEXT_OVERLAP" not in {d["code"] for d in cs.check(fig)["diagnostics"]}


def test_print_size_draws_text_for_the_printed_width():
    fig, ax = plt.subplots(figsize=(8, 6))
    ax.plot([0, 1], [0, 1])
    ax.set_xlabel("dose_mg")
    cs.restyle(fig, size_mm=(180, 120), print_mm=90)
    assert ax.xaxis.label.get_fontsize() == 16 and ax.spines["left"].get_linewidth() == pytest.approx(1.6)
    assert tuple(np.round(fig.get_size_inches() * 25.4)) == (180, 120)


def test_slide_target_sets_slide_size_and_text():
    fig, ax = plt.subplots()
    ax.bar(["a", "b"], [1, 2])
    cs.restyle(fig, target="slide")
    assert tuple(np.round(fig.get_size_inches() * 25.4)) == (300, 150)
    assert ax.get_xticklabels()[0].get_fontsize() == cs.theme.text_sizes(18)["xtick.labelsize"]
    with pytest.raises(ValueError):
        cs.restyle(fig, target="poster")


def test_tick_labels_rotate_only_when_they_collide():
    fig, ax = plt.subplots()
    ax.bar(["A", "B", "C"], [1, 2, 3])
    ax.tick_params(axis="x", rotation=90)
    cs.restyle(fig)
    assert {t.get_rotation() for t in ax.get_xticklabels()} == {0}
    fig, ax = plt.subplots()
    names = [f"Very long cell type name {i}" for i in range(12)]
    ax.bar(names, np.arange(12))
    cs.restyle(fig)
    assert "TICK_LABEL_OVERLAP" not in {d["code"] for d in cs.check(fig)["diagnostics"]}


def test_legend_repeating_the_axis_is_dropped():
    sns = pytest.importorskip("seaborn")
    data = pd.DataFrame({"arm": ["a", "b", "c"], "y": [1, 2, 3]})
    fig, ax = plt.subplots()
    sns.barplot(data, x="arm", y="y", hue="arm", legend=True, ax=ax)
    cs.restyle(fig)
    assert ax.get_legend() is None and not fig.legends


def test_wide_legend_goes_below_in_one_row_per_key():
    sns = pytest.importorskip("seaborn")
    rng = np.random.default_rng(1)
    data = pd.DataFrame({"gene": np.tile(list("ABCDEFGHIJ"), 6), "cluster": np.repeat([f"cluster {i}" for i in range(6)], 10),
                         "Mean expression": rng.uniform(0, 8, 60), "Fraction expressing": rng.uniform(0, 1, 60)})
    fig, ax = plt.subplots()
    sns.scatterplot(data, x="gene", y="cluster", hue="Mean expression", size="Fraction expressing", palette="Reds", ax=ax)
    cs.restyle(fig)
    fig.canvas.draw()
    legend = fig.legends[0]
    assert legend.get_window_extent().y1 < ax.get_window_extent().y0
    texts = [t.get_text() for t in legend.get_texts()]
    assert texts[:2] == ["Mean expression", "Fraction expressing"]  # each key's name starts its own row
    assert len(texts) <= 2 * 4 + 2 and {t.get_fontsize() for t in legend.get_texts()} == {cs.theme.text_sizes()["annotation"]}
    assert not {"TEXT_OVERLAP", "TEXT_OUTSIDE_CANVAS"} & {d["code"] for d in cs.check(fig)["diagnostics"]}


def test_chosen_palette_wins_over_cellstyle_json_as_in_r(tmp_path):
    sns = pytest.importorskip("seaborn")
    (tmp_path / "cellstyle.json").write_text(json.dumps({"colors": {"a": "#009E73"}}))
    data = pd.DataFrame({"x": np.arange(6.), "y": np.arange(6.), "arm": ["a", "b"] * 3})
    fig, ax = plt.subplots()
    sns.scatterplot(data, x="x", y="y", hue="arm", palette={"a": "#123456", "b": "#abcdef"}, ax=ax)
    with pytest.warns(UserWarning, match="cs.restyle left a"):
        cs.restyle(fig)
    assert {to_hex(c) for c in ax.collections[0].get_facecolor()} == {"#123456", "#abcdef"}
    assert cs.check(fig)["status"] == "WARN"


def test_colour_bar_is_small():
    sc = pytest.importorskip("scanpy")
    adata = _adata(["B", "T"])
    sc.pl.umap(adata, color="g1", show=False)
    fig = plt.gcf()
    cs.restyle(fig)
    bar = next(ax for ax in fig.axes if getattr(ax, "_colorbar", None) is not None)
    box = bar.get_position()
    assert max(box.width * fig.get_figwidth(), box.height * fig.get_figheight()) * 25.4 <= 15.5


def test_session_colours_never_repeat_past_the_list():
    colours = [cs.group_colours([f"g{i}"])[f"g{i}"] for i in range(30)]
    assert len(set(colours)) == 30


def test_colour_mapped_points_keep_legend_and_points_together():
    fig, ax = plt.subplots()
    points = ax.scatter([0, 1], [0, 1], c=[0, 1], cmap="tab10", vmin=0, vmax=9)
    ax.legend(*points.legend_elements())
    before = [to_hex(h.get_color()) for h in ax.get_legend().legend_handles]
    cs.restyle(fig)
    assert [to_hex(h.get_color()) for h in ax.get_legend().legend_handles] == before


def test_line_markers_follow_their_own_group():
    theme.group_colours(["B", "A"])
    fig, ax = plt.subplots()
    for name in ("A", "B"):
        ax.plot([0, 1], [0, 1], marker="o", label=name)
    fig.legend()
    cs.restyle(fig)
    wanted = cs.group_colours(["A", "B"])
    for line, name in zip(ax.lines, ("A", "B")):
        assert to_hex(line.get_color()) == to_hex(line.get_markerfacecolor()) == wanted[name]
    assert [to_hex(h.get_color()) for h in fig.legends[0].legend_handles] == [wanted["A"], wanted["B"]]


def test_bars_named_by_legend_and_ticks_are_repainted_once():
    theme.group_colours(["B", "A"])
    okabe = cs.OKABE_ITO
    fig, ax = plt.subplots()
    ax.bar(["A", "B"], [1, 2], color=okabe[:2], label=["A", "B"])
    ax.legend()
    cs.restyle(fig)
    wanted = cs.group_colours(["A", "B"])
    assert [to_hex(p.get_facecolor()) for p in ax.patches] == [wanted["A"], wanted["B"]]


def test_figure_legend_of_another_panel_keeps_its_own_colours():
    fig, (left, right) = plt.subplots(1, 2)
    for name in ("A", "B"):
        left.plot([0, 1], [0, 1], label=name)
    left.legend()
    lines = [right.plot([0, 1], [1, 0], label=name)[0] for name in ("C", "D")]
    fig.legend(lines, ["C", "D"])
    cs.restyle(fig)
    assert [to_hex(h.get_color()) for h in fig.legends[0].legend_handles] == [to_hex(line.get_color()) for line in lines]


def test_each_figure_legend_repaints_only_its_own_panel():
    fig, (left, right) = plt.subplots(1, 2)
    pairs = [(ax, [ax.plot([0, 1], [i, 1 - i], label=name)[0] for i, name in enumerate(names)]) for ax, names in ((left, "AB"), (right, "CD"))]
    for (_, lines), loc in zip(pairs, ("upper left", "lower right")):
        fig.legend(lines, [line.get_label() for line in lines], loc=loc)
    cs.restyle(fig)
    for legend, (_, lines) in zip(fig.legends, pairs):
        assert [to_hex(h.get_color()) for h in legend.legend_handles] == [to_hex(line.get_color()) for line in lines]


def test_embedding_sizes_that_encode_a_value_are_kept():
    fig, ax = plt.subplots()
    sizes = np.linspace(1, 50, 100)
    ax.scatter(np.random.default_rng(0).normal(size=100), np.random.default_rng(1).normal(size=100), s=sizes)
    ax.set(xlabel="UMAP1", ylabel="UMAP2")
    cs.restyle(fig)
    assert np.allclose(ax.collections[0].get_sizes(), sizes)


def test_hue_legend_with_axis_names_is_kept_when_it_encodes_something_else():
    sns = pytest.importorskip("seaborn")
    data = pd.DataFrame({"source": ["A", "A", "B", "B"], "target": ["A", "B", "A", "B"], "n": [1, 2, 3, 4]})
    fig, ax = plt.subplots()
    sns.barplot(data, x="source", y="n", hue="target", ax=ax)
    cs.restyle(fig)
    assert ax.get_legend() is not None or fig.legends


def test_scatter_edges_follow_their_own_face():
    theme.group_colours(["B", "A"])
    fig, ax = plt.subplots()
    for name, colour in zip(("A", "B"), cs.OKABE_ITO):
        ax.scatter([0, 1], [0, 1], color=colour, label=name)
    ax.legend()
    cs.restyle(fig)
    wanted = cs.group_colours(["A", "B"])
    for points, name in zip(ax.collections, ("A", "B")):
        assert to_hex(points.get_facecolor()[0]) == to_hex(points.get_edgecolor()[0]) == wanted[name]


def test_lone_embedding_drops_its_title_and_links_far_names_to_their_group():
    sc = pytest.importorskip("scanpy")
    adata = _adata(["CD4 T cells", "B cells", "Megakaryocytes"])
    far = np.where(adata.obs.cell == "Megakaryocytes")[0]
    adata.obsm["X_umap"][far] = adata.obsm["X_umap"][far] * .02 + np.repeat([[-20, 0], [-20, 30]], len(far) // 2, axis=0)  # two clumps, name between
    fig = sc.pl.umap(adata, color="cell", legend_loc="on data", return_fig=True)
    cs.restyle(fig)
    ax = fig.axes[0]
    assert ax.get_title() == ""
    fig.canvas.draw()
    name = next(t for t in ax.texts if t.get_text() == "Megakaryocytes")
    own = ax.transData.transform(adata.obsm["X_umap"][far])
    box = name.get_window_extent().padded(fig.dpi / 25.4)
    assert not box.count_contains(own)
    ends = [np.asarray(line.get_xydata())[-1] for line in ax.lines if line.get_color() == "#777777"]
    assert len(ends) == 1 and np.hypot(*(adata.obsm["X_umap"][far] - ends[0]).T).min() < 1e-6


def test_scanpy_dot_plot_guides_read_as_one_row_with_three_keys():
    sc = pytest.importorskip("scanpy")
    adata = _adata(["B", "T", "NK"])
    adata.X = np.abs(adata.X)
    dp = sc.pl.dotplot(adata, ["g1", "g2", "g3"], groupby="cell", return_fig=True)
    dp.make_figure()
    fig = dp.fig
    cs.restyle(fig)
    size = next(ax for ax in fig.axes if any(len(c.get_offsets()) == 3 for c in ax.collections if hasattr(c, "get_offsets")) and ax.get_ylabel())
    assert len(size.get_xticks()) == 3 and size.get_title() == "" and "\n" not in size.get_ylabel()
    assert all("\n" not in ax.get_ylabel() + ax.get_title() for ax in fig.axes)
    assert not {"TEXT_OVERLAP", "TEXT_OUTSIDE_CANVAS"} & {d["code"] for d in cs.check(fig)["diagnostics"]}


def test_small_data_panel_keeps_every_point():
    fig = plt.figure()
    big, small = fig.add_axes([.1, .1, .6, .8]), fig.add_axes([.75, .1, .15, .2])
    big.scatter(range(50), range(50))
    small.scatter(range(5), [1] * 5, s=[10, 20, 30, 40, 50])
    small.set_xticks(range(5), ["a", "b", "c", "d", "e"])
    small.set_title("Five samples")
    small.set_yticks([])
    cs.restyle(fig)
    assert len(small.collections[0].get_offsets()) == 5


def test_small_cluster_name_goes_with_its_own_points():
    sc = pytest.importorskip("scanpy")
    adata = _adata(["A", "B"], n=40)[35:].copy()  # 5 A points, 40 B points
    adata.obs["cell"] = adata.obs["cell"].cat.remove_unused_categories()
    fig = sc.pl.umap(adata, color="cell", legend_loc="on data", return_fig=True)
    pairs = dict((t.get_text(), c) for t, c in importlib.import_module("cellstyle.restyle")._on_data(fig.axes[0]))
    assert len(set(pairs.values())) == 2
    cs.restyle(fig)
    assert not [line for line in fig.axes[0].lines if line.get_color() == "#777777"]


def test_mark_named_only_by_figure_legend_still_follows_it():
    fig, ax = plt.subplots()
    a, b = ax.plot([0, 1], [0, 1])[0], ax.plot([0, 1], [1, 0])[0]
    ax.legend([a], ["A"])
    fig.legend([a, b], ["A", "B"], loc="lower left")
    cs.restyle(fig)
    handles = {t.get_text(): to_hex(h.get_color()) for h, t in zip(fig.legends[0].legend_handles, fig.legends[0].get_texts())}
    assert handles == {"A": to_hex(a.get_color()), "B": to_hex(b.get_color())}


def test_embedding_sizes_spread_over_collections_are_kept():
    fig, ax = plt.subplots()
    rng = np.random.default_rng(0)
    for s in (10, 100):
        ax.scatter(*rng.normal(size=(2, 30)), s=s)
    ax.set(xlabel="UMAP1", ylabel="UMAP2")
    cs.restyle(fig)
    assert [c.get_sizes()[0] for c in ax.collections] == [10, 100]


def test_paper_then_slide_thickens_marks_like_a_direct_slide():
    def lines():
        fig, ax = plt.subplots()
        ax.plot([0, 1], [0, 1])
        return fig, ax
    direct, ax_direct = lines()
    cs.restyle(direct, "slide")
    twice, ax_twice = lines()
    cs.restyle(twice, "paper")
    cs.restyle(twice, "slide")
    assert ax_twice.lines[0].get_linewidth() == ax_direct.lines[0].get_linewidth()


def test_embedding_drawn_with_plot_is_restyled():
    fig, ax = plt.subplots()
    ax.plot(*np.random.default_rng(0).normal(size=(2, 50)), "o")
    ax.set(xlabel="UMAP1", ylabel="UMAP2")
    cs.restyle(fig)
    assert not ax.axison


def test_black_group_colour_leaves_reference_lines_black():
    fig, ax = plt.subplots()
    for i, colour in enumerate(cs.OKABE_ITO[:8]):
        ax.plot([0, 1], [i, i + 1], color=colour, label=f"G{i}")
    ax.legend()
    ref = ax.axhline(0, color="black")
    cs.restyle(fig)
    assert to_hex(ref.get_color()) == "#000000"


def test_legend_stays_with_marks_that_cannot_be_repainted():
    fig, ax = plt.subplots()
    tab = plt.get_cmap("tab10").colors
    for i, name in enumerate("AB"):
        ax.scatter([i], [i], color=tab[i], edgecolors="#aa3377")
    proxies = [matplotlib.lines.Line2D([], [], marker="o", ls="", color=tab[i]) for i in range(2)]
    ax.legend(proxies, ["A", "B"])
    cs.restyle(fig)
    assert [to_hex(h.get_color()) for h in ax.get_legend().legend_handles] == [to_hex(c.get_facecolor()[0]) for c in ax.collections]


def test_reordered_error_bar_legend_keeps_its_markers_and_bars(tmp_path):
    (tmp_path / "cellstyle.json").write_text(json.dumps({"order": {"arm": ["B", "A"]}}))
    fig, ax = plt.subplots()
    for i, name in enumerate("AB"):
        ax.errorbar([0, 1], [i, i + 1], yerr=.2, marker="o", label=name)
    ax.legend()
    cs.restyle(fig)
    legend = ax.get_legend() or fig.legends[0]
    assert [t.get_text() for t in legend.get_texts() if t.get_text()] == ["B", "A"]
    assert len([l for l in legend.findobj(matplotlib.lines.Line2D) if l.get_marker() == "o"]) >= 2


def test_colourless_line_does_not_block_restyle():
    fig, ax = plt.subplots()
    for name in "AB":
        ax.plot([0, 1], [0, 1], label=name)
    ax.plot([0, 1], [1, 0], color="none")
    ax.legend()
    cs.restyle(fig)
    assert [to_hex(h.get_color()) for h in ax.get_legend().legend_handles] == [to_hex(l.get_color()) for l in ax.lines[:2]]


def test_notes_on_an_ordinary_scatter_are_not_group_names():
    fig, ax = plt.subplots()
    rng = np.random.default_rng(0)
    xy = np.r_[rng.normal(size=(20, 2)), rng.normal(size=(20, 2)) + 6]
    tab = plt.get_cmap("tab10").colors
    points = ax.scatter(*xy.T, color=[tab[0]] * 20 + [tab[1]] * 20)
    ax.text(0, 0, "S1"); ax.text(6, 6, "S2")
    ax.set(xlabel="Dose", ylabel="Response")
    before = points.get_facecolor().copy()
    cs.restyle(fig)
    assert np.allclose(points.get_facecolor(), before)


def test_figure_legend_error_bar_keys_follow_their_data():
    fig, ax = plt.subplots()
    bars = [ax.errorbar([0, 1], [i, i + 1], yerr=.2, marker="o", label=name) for i, name in enumerate("AB")]
    fig.legend(loc="lower left")
    cs.restyle(fig)
    data = {to_hex(b.lines[0].get_color()) for b in bars}
    keys = {to_hex(l.get_color()) for l in fig.legends[0].findobj(matplotlib.lines.Line2D) if l.get_marker() == "o"}
    assert keys == data


def test_lone_embedding_coloured_by_a_gene_keeps_its_title():
    sc = pytest.importorskip("scanpy")
    adata = _adata(["B", "T"])
    fig = sc.pl.umap(adata, color="g1", return_fig=True)
    cs.restyle(fig)
    assert fig.axes[0].get_title() == "g1"
