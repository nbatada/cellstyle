import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest

import cellstyle as cs


def _no_overlap(fig):
    return not [d for d in cs.check(fig)["diagnostics"] if d["code"] == "TEXT_OVERLAP"]


def test_heatmap_nests_column_groups_and_brackets_row_groups():
    rng = np.random.default_rng(0)
    matrix = pd.DataFrame(rng.normal(size=(5, 5)), index=list("abcde"), columns=[f"S{i}" for i in range(5)])
    cols = pd.DataFrame({"Cohort": ["X", "X", "X", "Y", "Y"], "Arm": ["p", "q", "r", "p", "q"]}, index=matrix.columns)
    rows = pd.DataFrame({"Set": ["One", "One", "Two", "Two", "Two"]}, index=matrix.index)
    ax = cs.pl.heatmap(matrix, col_annot=cols, split=["Cohort", "Arm"], row_annot=rows, row_split="Set")
    texts = {t.get_text(): t for t in ax.texts}
    assert {"X", "Y", "p", "q", "r", "One", "Two"} <= set(texts)
    assert texts["X"].get_fontweight() == "bold" and texts["One"].get_fontweight() == "bold"
    assert len(ax.get_xticks()) == 0  # one column per inner group: the inner names label the columns
    ax.figure.canvas.draw()
    assert texts["One"].get_window_extent().x1 < min(t.get_window_extent().x0 for t in ax.get_yticklabels())
    assert _no_overlap(ax.figure)
    replicated = cs.pl.heatmap(matrix, col_annot=cols.assign(Arm="p"), split=["Cohort", "Arm"])
    assert len(replicated.get_xticks()) == 5  # several samples per group keep their names
    with pytest.raises(ValueError, match="missing"):
        cs.pl.heatmap(matrix, col_annot=cols.astype(object).assign(Cohort=["X", None, "X", "Y", "Y"]), split=["Cohort", "Arm"])
    with pytest.raises(ValueError, match="two columns"):
        cs.pl.heatmap(matrix, col_annot=cols, split=["Cohort", "missing"])
    plt.close("all")


def test_box_dodges_hue_counts_subjects_and_keeps_empty_slots():
    data = pd.DataFrame({"group": ["A"] * 6 + ["B"] * 3, "arm": ["u", "u", "u", "v", "v", "v", "u", "u", "u"],
                         "id": list("abcdefghi"), "y": np.arange(9.)})
    ax = cs.pl.box(data, "group", "y", hue="arm", unit="id")
    assert [t.get_text() for t in ax.get_legend().get_texts()] == ["u (n=6)", "v (n=3)"]
    plain = cs.pl.box(data.assign(id=list("aaabbbccc")), "group", "y", hue="arm")
    assert [t.get_text() for t in plain.get_legend().get_texts()] == ["u (n=6)", "v (n=3)"]
    assert len([p for p in ax.patches if p.get_label() != "_nolegend_"]) >= 3
    assert [t.get_text() for t in ax.get_xticklabels()] == ["A", "B"]
    plt.close("all")


def test_forest_writes_estimates_inside_the_axis(tmp_path):
    table = pd.DataFrame({"name": ["a", "b"], "OR": [1.8, 1.6], "lo": [1.05, 1.18], "hi": [3.21, 2.22]})
    ax = cs.pl.forest(table, "name", "OR", "lo", "hi", interval_label="95% CI", reference=1)
    shown = [t.get_text() for t in ax.texts]
    assert shown == ["OR = 1.80", "[95% CI 1.05–3.21]", "OR = 1.60", "[95% CI 1.18–2.22]"]
    renderer = ax.figure.canvas.get_renderer()
    assert max(t.get_window_extent(renderer).x1 for t in ax.texts) <= ax.bbox.x1 + 1
    assert _no_overlap(ax.figure)
    outside = cs.pl.forest(table.assign(OR=[0.9, 1.6]), "name", "OR", "lo", "hi", interval_label="95% CI")
    assert outside.texts[0].get_text() == "OR = 0.90"
    fig, own = plt.subplots()
    cs.pl.forest(table, "name", "OR", "lo", "hi", interval_label="95% CI", ax=own, output=str(tmp_path / "f.png"))
    assert (tmp_path / "f.png").exists()
    plt.close("all")


def test_oncoprint_orders_genes_groups_and_frequency():
    events = pd.DataFrame([[1, 0, 0, 0], [1, 1, 1, 0]], index=["RARE", "COMMON"], columns=list("abcd"))
    groups = pd.Series(pd.Categorical(["R", "N", "R", "N"], ["R", "N"]), index=events.columns)
    ax = cs.pl.oncoprint(events, groups=groups)
    assert [t.get_text() for t in ax.get_yticklabels()] == ["COMMON", "RARE"]
    assert [t.get_text() for t in ax.texts] == ["R", "N"]
    bar = ax.child_axes[0]
    assert [round(p.get_width()) for p in bar.patches] == [75, 25]
    assert _no_overlap(ax.figure)
    plt.close("all")
    with pytest.raises(ValueError, match="missing"):
        cs.pl.oncoprint(events.astype(float).where(events == 1))
    plt.close("all")


def test_volcano_outline_keeps_the_zero_p_triangle():
    table = pd.DataFrame({"lfc": [3, -2, .1], "padj": [0, 1e-5, .5]}, index=["A", "B", "C"])
    ax = cs.pl.volcano(table, "lfc", "padj", label=["A"])
    outlined = [c for c in ax.collections if len(c.get_offsets()) == 1 and np.allclose(c.get_offsets()[0], [3, 5])]
    assert outlined and outlined[-1].get_paths()[0].vertices.shape[0] < 10  # a triangle, not a circle
    plt.close("all")


def test_row_group_names_clear_selectively_named_rows():
    rng = np.random.default_rng(1)
    matrix = pd.DataFrame(rng.normal(size=(6, 3)), index=[f"GENE{i}" for i in range(6)], columns=list("xyz"))
    rows = pd.DataFrame({"Set": ["Alpha"] * 3 + ["Beta"] * 3}, index=matrix.index)
    ax = cs.pl.heatmap(matrix, row_annot=rows, row_split="Set", label_rows=["GENE1", "GENE4"])
    ax.figure.canvas.draw()
    names = [t for t in ax.texts if t.get_text().startswith("GENE")]
    group = [t for t in ax.texts if t.get_text() == "Alpha"][0]
    assert group.get_window_extent().x1 < min(t.get_window_extent().x0 for t in names)
    plt.close("all")
