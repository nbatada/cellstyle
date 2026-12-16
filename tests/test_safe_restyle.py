import json
import sys
import warnings

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest
from matplotlib.colors import to_hex

import cellstyle as cs

project = sys.modules["cellstyle.project"]


def test_picked_colours_are_saved_and_reused_by_a_later_script(tmp_path):
    with pytest.warns(UserWarning, match="saved colours for B, NK"):
        first = cs.group_colours(["B", "NK"])
    assert json.loads((tmp_path / "cellstyle.json").read_text())["colors"]["NK"].lower() == first["NK"]
    project._session.clear()  # a new script: only the file remembers
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert cs.group_colours(["NK", "B"]) == {"NK": first["NK"], "B": first["B"]}


def test_backdrop_groups_are_grey():
    with pytest.warns(UserWarning):
        colours = cs.group_colours(["Up", "NS", "Other", "Down"])
    assert colours["NS"] == colours["Other"] == "#bdbdbd" and colours["Up"] != "#bdbdbd"


def _embedding(n=8, legend=True):
    rng = np.random.default_rng(0)
    fig, ax = plt.subplots()
    tab = plt.get_cmap("tab10").colors
    groups = np.repeat(np.arange(n), 40)
    xy = rng.normal(size=(len(groups), 2)) * .3 + np.c_[groups % 4, groups // 4] * 3
    ax.scatter(*xy.T, c=[tab[g] for g in groups], s=4)
    if legend:
        for g in range(n):
            ax.scatter([], [], color=tab[g], label=f"G{g}")
        ax.legend(loc="center left", bbox_to_anchor=(1, .5))
    ax.set_xlabel("UMAP1")
    ax.set_ylabel("UMAP2")
    return fig, ax, xy, groups


def test_embedding_legend_becomes_names_on_the_data_and_tab10_grey_is_recoloured():
    fig, ax, xy, groups = _embedding()
    with pytest.warns(UserWarning, match="saved colours"):
        cs.restyle(fig)
    assert ax.get_legend() is None and {t.get_text() for t in ax.texts} == {f"G{g}" for g in range(8)}
    faces = {to_hex(c[:3]) for c in ax.collections[0].get_facecolor()}
    assert "#7f7f7f" not in faces and len(faces) == 8  # the seventh group's tab10 grey took its project colour
    assert cs.check(fig)["status"] == "PASS"


def test_compare_tests_the_same_donors_in_both_groups_as_paired():
    rng = np.random.default_rng(1)
    data = pd.DataFrame({"tissue": np.tile(["Blood", "Lung"], 40), "patient": np.repeat([f"P{i}" for i in range(4)], 20),
                         "v": rng.normal(size=80)})
    fig, ax = plt.subplots()
    ax.scatter(data.tissue, data.v)
    with pytest.warns(UserWarning, match="tested as paired"):
        cs.stats.compare(ax, data, "tissue", "v", unit="patient")
    assert "paired t-test" in cs.caption(fig)
    with pytest.warns(UserWarning, match="treats the groups as independent"):
        other = plt.subplots()[1]
        other.scatter(data.tissue, data.v)
        cs.stats.compare(other, data, "tissue", "v", unit="patient", test="welch")


def test_hand_drawn_p_over_a_violin_is_flagged_and_elsewhere_unverified():
    rng = np.random.default_rng(2)
    fig, ax = plt.subplots()
    ax.violinplot([rng.normal(size=500), rng.normal(size=500)], positions=[0, 1])
    ax.set_xticks([0, 1], ["Blood", "Lung"])
    ax.text(.5, 3, "P = 5.8e-03")
    assert "P_VALUE_FROM_CELLS" in {d["code"] for d in cs.check(fig)["diagnostics"]}
    fig, ax = plt.subplots()
    ax.scatter(["a"] * 4 + ["b"] * 4, range(8))
    ax.text(.5, 8, "P = 0.03")
    report = cs.check(fig)
    assert report["status"] == "PARTIAL" and any("P values drawn by hand" in l for l in report["coverage"]["limitations"])
    fig, ax = plt.subplots()  # a fitted curve's confidence band is not many observations
    t = np.linspace(0, 10, 50)
    ax.plot(t, t)
    ax.fill_between(t, t - 1, t + 1, alpha=.3)
    ax.text(1, 9, "P = 0.03")
    assert "P_VALUE_FROM_CELLS" not in {d["code"] for d in cs.check(fig)["diagnostics"]}


def test_no_false_alarms_on_a_side_legend_a_dot_matrix_or_points_coloured_by_donor(tmp_path):
    fig, ax, *_ = _embedding()
    report = cs.check(fig)  # a side legend is not an error, but a fixed-canvas save crops it: never PASS
    assert "TEXT_OUTSIDE_CANVAS" not in {d["code"] for d in report["diagnostics"]} and report["status"] == "PARTIAL"
    (tmp_path / "cellstyle.json").write_text(json.dumps({"colors": {"Blood": "#D55E00", "Lung": "#0072B2"}}))
    fig, ax = plt.subplots()
    ax.scatter(np.tile([0, 1], 3), np.repeat([0, 1, 2], 2), c=plt.get_cmap("Reds")(np.linspace(0, 1, 6)))
    ax.set_xticks([0, 1], ["Blood", "Lung"])
    ax.set_yticks([0, 1, 2], ["CD3E", "LYZ", "NKG7"])
    assert cs.check(fig)["unverified_colours"] == []
    fig, ax = plt.subplots()
    for i, colour in enumerate(["#1f77b4", "#ff7f0e", "#2ca02c"]):
        ax.plot(["Blood", "Lung"], [i, i + 1], marker="o", color=colour)
    assert cs.check(fig)["status"] == "PASS"


def test_points_on_an_expression_embedding_grow_with_scanpy_dot_markers():
    rng = np.random.default_rng(3)
    fig, ax = plt.subplots()
    ax.scatter(*rng.normal(size=(2, 500)), c=rng.random(500), marker=".", s=4)
    ax.set_xlabel("UMAP1")
    ax.set_ylabel("UMAP2")
    cs.restyle(fig, size_mm=(60, 60))
    assert ax.collections[0].get_sizes()[0] > 16  # a "." is drawn half as wide as "o": it needs four times the size


def test_a_tall_legend_in_a_multi_panel_figure_wraps_into_columns():
    fig, axes = plt.subplots(1, 2, figsize=(7, 2))
    for i in range(18):
        axes[1].bar([0], [1], bottom=i, label=f"C{i}")
    axes[0].plot([0, 1], [0, 1])
    axes[1].legend(loc="upper left", bbox_to_anchor=(1, 1))
    cs.restyle(fig, size_mm=(180, 50))
    legend = axes[1].get_legend()
    assert legend._ncols > 1
    fig.canvas.draw()
    assert fig.bbox.overlaps(legend.get_window_extent())  # still on the canvas


def test_gene_names_written_on_a_volcano_never_overlap_and_raw_titles_become_words():
    rng = np.random.default_rng(1)
    fig, ax = plt.subplots()
    x, y = rng.normal(0, 2, 300), rng.exponential(20, 300)
    ax.scatter(x, y, s=3)
    for i in range(12):
        ax.text(3 + rng.normal(0, .1), 100 + rng.normal(0, 2), f"GENE{i}", fontsize=10)
    ax.set_xlabel("log2FoldChange")
    ax.set_ylabel("-log10(pvalue)")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        cs.restyle(fig, size_mm=(80, 70))
    assert "TEXT_OVERLAP" not in {d["code"] for d in cs.check(fig)["diagnostics"]}
    assert ax.get_ylabel() == "$-$log$_{10}$ P"


def test_a_colour_first_kept_for_the_session_is_saved_by_a_later_saving_call(tmp_path):
    first = cs.group_colours(["B"], save=False)
    assert not (tmp_path / "cellstyle.json").exists()
    with pytest.warns(UserWarning, match="saved colours for B"):
        cs.group_colours(["B"])
    assert json.loads((tmp_path / "cellstyle.json").read_text())["colors"]["B"].lower() == first["B"]
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        cs.group_colours(["B"])


def test_donors_shared_by_other_groups_do_not_pair_the_groups_compared():
    rng = np.random.default_rng(3)
    rows = [("A", f"s{i}") for i in range(5)] + [("B", f"s{i}") for i in range(5)] + \
           [("C", f"c{i}") for i in range(5)] + [("D", f"d{i}") for i in range(5)]
    data = pd.DataFrame(rows, columns=["group", "donor"]).assign(value=rng.normal(size=20))
    fig, ax = plt.subplots()
    ax.scatter(data.group, data.value)
    with warnings.catch_warnings(record=True) as said:
        warnings.simplefilter("always")
        table = cs.compare(ax, data, "group", "value", unit="donor", pairs=[("C", "D")])
    assert not any("paired" in str(w.message) for w in said) and len(table) == 1 and table["test"].iloc[0] == "Welch's t-test"


def test_numeric_cluster_ids_keep_their_saved_colours_in_a_later_script():
    with pytest.warns(UserWarning):
        first = cs.group_colours([0, 1])
    project._session.clear()
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert cs.group_colours([0, 1]) == first


def test_an_empty_legend_proxy_does_not_break_the_check():
    fig, ax = plt.subplots()
    ax.bar(["a", "b"], [1, 2])
    ax.scatter([], [], label="proxy")
    ax.text(.5, 2, "P = 0.03")
    assert cs.check(fig)["status"] == "PARTIAL"


def test_a_cell_with_a_missing_coordinate_does_not_lose_its_group_name():
    fig, ax, xy, groups = _embedding()
    offsets = np.asarray(ax.collections[0].get_offsets(), dtype=float).copy()
    offsets[0, 0] = np.nan
    ax.collections[0].set_offsets(np.ma.masked_invalid(offsets))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        cs.restyle(fig)
    assert all(np.isfinite(t.get_position()).all() for t in ax.texts)


def test_groups_sharing_a_centre_keep_their_legend():
    fig, ax = plt.subplots()
    tab = plt.get_cmap("tab10").colors
    angle = np.linspace(0, 2 * np.pi, 40, endpoint=False)
    ring = np.round(np.c_[np.cos(angle), np.sin(angle)], 9)
    ax.scatter(*np.r_[ring, 2 * ring].T, c=[tab[0]] * 40 + [tab[1]] * 40, s=4)
    for g in range(2):
        ax.scatter([], [], color=tab[g], label=f"G{g}")
    ax.legend()
    ax.set_xlabel("UMAP1")
    ax.set_ylabel("UMAP2")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        cs.restyle(fig)
    assert ax.get_legend() is not None or len({t.get_position() for t in ax.texts}) == len(ax.texts)
