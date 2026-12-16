import json
import warnings

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest
from scipy import stats as st

import cellstyle as cs
from cellstyle.stats import format_p, holm


@pytest.fixture
def groups():
    rng = np.random.default_rng(0)
    data = pd.DataFrame({"arm": np.repeat(["Vehicle", "Low", "High"], 6),
                         "value": np.concatenate([rng.normal(10, 2, 6), rng.normal(13, 2, 6), rng.normal(20, 2, 6)])})
    data["arm"] = pd.Categorical(data["arm"], ["Vehicle", "Low", "High"])
    return data


def test_exact_p_and_holm():
    assert format_p(.0123) == "P = 0.012"
    assert format_p(.0499) == "P = 0.0499"
    assert format_p(3.2e-5) == "P = 3 × 10$^{-5}$"
    assert np.allclose(holm([.01, .04, .03]), [.03, .06, .06])


def test_compare_draws_adjusted_welch_tests_and_n(groups):
    ax = cs.plot(groups, "arm", "value", compare=True, unit="row")
    table = ax.cellstyle_stats
    a, b = (groups.loc[groups.arm == level, "value"] for level in ("Vehicle", "Low"))
    assert np.isclose(table.p[0], st.ttest_ind(a, b, equal_var=False).pvalue)
    assert np.allclose(table.p_adjusted, holm(table.p))
    assert [tick.get_text() for tick in ax.get_xticklabels()] == ["Vehicle\nn = 6", "Low\nn = 6", "High\nn = 6"]
    assert sum(text.get_text().startswith("P") for text in ax.texts) == 3
    assert cs.caption(ax.figure).startswith("Two-sided Welch's t-test with Holm adjustment for 3 comparisons; n = 6, 6 and 6")
    assert cs.check(ax.figure)["status"] == "PASS"
    plt.close(ax.figure)


def test_reference_comparisons_and_paired_test(groups):
    ax = cs.plot(groups, "arm", "value", compare="Vehicle", unit="row")
    assert list(ax.cellstyle_stats.group_b) == ["Low", "High"]
    plt.close(ax.figure)
    paired = groups.assign(mouse=np.tile(np.arange(6), 3)).query("arm != 'Low'")
    paired["arm"] = paired["arm"].cat.remove_unused_categories()
    ax = cs.plot(paired, "arm", "value", pair="mouse", compare=True)
    wide = paired.pivot(index="mouse", columns="arm", values="value")
    assert np.isclose(ax.cellstyle_stats.p[0], st.ttest_rel(wide["Vehicle"], wide["High"]).pvalue)
    plt.close(ax.figure)


def test_cells_are_not_replicates_without_unit():
    rng = np.random.default_rng(1)
    cells = pd.DataFrame({"condition": np.repeat(["Control", "Treated"], 600), "donor": np.tile(np.repeat(list("abcd"), 150), 2),
                          "score": rng.normal(0, 1, 1200)})
    cells["donor"] = cells["condition"].str[0] + cells["donor"]
    with pytest.warns(UserWarning, match="replicate of condition is not stated"):
        ax = cs.plot(cells, "condition", "score", compare=True)
    assert not any(text.get_text().startswith("P") for text in ax.texts)
    plt.close(ax.figure)
    # 3 donors x 10 cells per arm: few enough rows to look like replicates, still no test without unit=.
    few = cells.groupby("donor").head(10).query("donor.str[1] != 'd'")
    with pytest.warns(UserWarning, match="not stated"):
        ax = cs.plot(few, "condition", "score", compare=True)
    assert not hasattr(ax, "cellstyle_stats") and not any(text.get_text().startswith("P") for text in ax.texts)
    plt.close(ax.figure)
    with pytest.warns(UserWarning, match='although unit="row"'):
        ax = cs.plot(cells, "condition", "score", compare=True, unit="row")
    plt.close(ax.figure)
    ax = cs.plot(cells, "condition", "score", compare=True, unit="donor")
    assert list(ax.cellstyle_stats[["n_a", "n_b"]].iloc[0]) == [4, 4]
    assert len(ax.collections[0].get_offsets()) == 4  # one point per donor, not per cell
    assert "donor" in cs.caption(ax.figure)
    plt.close(ax.figure)


def test_fewer_than_three_replicates_are_not_tested(groups):
    with pytest.warns(UserWarning, match="fewer than three"):
        ax = cs.plot(groups.groupby("arm", observed=True).head(2), "arm", "value", compare=True, unit="row")
    assert ax.cellstyle_stats.empty
    plt.close(ax.figure)


def test_linear_fit_reports_r_squared_and_dose_response_reports_ec50():
    rng = np.random.default_rng(2)
    x = rng.uniform(0, 10, 25)
    data = pd.DataFrame({"time_h": x, "signal": 3 * x + rng.normal(0, 2, 25)})
    ax = cs.plot(data, "time_h", "signal", fit="linear")
    result = st.linregress(data.time_h, data.signal)
    assert np.isclose(ax.cellstyle_stats.r_squared[0], result.rvalue ** 2)
    assert any("R$^2$" in text.get_text() for text in ax.texts) and "slope" in cs.caption(ax.figure)
    plt.close(ax.figure)
    dose = np.repeat(10.0 ** np.arange(-3, 3), 3)
    response = 5 + 90 / (1 + (.5 / dose)) + rng.normal(0, 2, len(dose))
    ax = cs.plot(pd.DataFrame({"dose_uM": dose, "response": response}), "dose_uM", "response", fit="dose-response")
    assert ax.get_xscale() == "log" and .3 < ax.cellstyle_stats.ec50[0] < .8
    plt.close(ax.figure)


def test_pca_labels_variance_and_uses_equal_scaling():
    rng = np.random.default_rng(3)
    matrix = pd.DataFrame(rng.normal(0, 1, (10, 40)), index=[f"S{i}" for i in range(10)])
    matrix.iloc[:5, :10] += 4
    meta = pd.DataFrame({"condition": ["A"] * 5 + ["B"] * 5}, index=matrix.index)
    ax = cs.pl.pca(matrix, meta=meta, color="condition")
    ratio = ax.cellstyle_pca["variance_ratio"]
    centred = matrix - matrix.mean()
    expected = np.linalg.svd(centred, compute_uv=False) ** 2
    assert np.isclose(ratio.iloc[0], expected[0] / expected.sum())
    assert ax.get_xlabel() == f"PC1 ({ratio.iloc[0]:.0%} of variance)" and ax.get_aspect() == 1
    assert "10 samples on 40 features" in cs.caption(ax.figure)
    plt.close(ax.figure)


def test_heatmap_split_tracks_and_marked_rows():
    rng = np.random.default_rng(4)
    matrix = pd.DataFrame(rng.normal(0, 1, (60, 9)), index=[f"G{i}" for i in range(60)], columns=[f"S{i}" for i in range(9)])
    annotation = pd.DataFrame({"subtype": np.repeat(["X", "Y", "Z"], 3), "mutant": [True, False] * 4 + [True],
                               "age": np.arange(9) + 30, "sex": ["F", "M", "F"] * 3}, index=matrix.columns)
    ax = cs.pl.heatmap(matrix, zscore="rows", col_annot=annotation, split="subtype", cluster=True, label_rows=["G3", "G40"])
    assert len(ax.images) == 3  # one block per subtype, no subtype colour track
    assert ax._cellstyle_tracks == 3 and len(ax.get_yticklabels()) == 0
    assert {text.get_text() for text in ax.texts} >= {"X", "Y", "Z", "G3", "G40"}
    legend = [text.get_text() for text in ax.get_legend().get_texts()]
    assert legend == ["Sex", "F", "M"]  # yes/no and numeric tracks need no legend
    assert ax.images[0].norm.vmin == -ax.images[0].norm.vmax
    plt.close(ax.figure)


def test_enrichment_fits_long_terms_and_groups():
    terms = ["positive regulation of T cell activation (GO:0050870)", "ribosome biogenesis (GO:0042254)",
             "antigen processing and presentation of exogenous peptide antigen via MHC class II (GO:0019886)"]
    table = pd.DataFrame({"Description": terms, "GeneRatio": ["12/200", "30/200", "8/200"], "p.adjust": [1e-6, 1e-3, 1e-9],
                          "Count": [12, 30, 8]})
    ax = cs.pl.enrichment(table, "Description", "GeneRatio", p="p.adjust", size="Count")
    assert ax.get_xlabel() == "Gene ratio" and len(ax.get_yticklabels()) == 3
    assert cs.check(ax.figure)["status"] == "PASS"
    plt.close(ax.figure)
    grouped = pd.concat([table.assign(cluster=name) for name in ("NK", "B cell")])
    ax = cs.pl.enrichment(grouped, "Description", "GeneRatio", p="p.adjust", group="cluster")
    assert [tick.get_text() for tick in ax.get_xticklabels()] == ["NK", "B cell"]
    plt.close(ax.figure)


def test_panels_in_a_row_share_the_y_range_and_check_flags_unequal_ranges():
    fig, axes = cs.panels("ab", size=(120, 50))
    axes["a"].plot([0, 1], [0, 10]); axes["b"].plot([0, 1], [5, 40])
    for ax in axes.values():
        ax.set_ylabel("Signal (a.u.)")
    assert "SAME_QUANTITY_DIFFERENT_LIMITS" in {d["code"] for d in cs.check(fig)["diagnostics"]}
    cs.style_plot(fig)
    assert axes["a"].get_ylim() == axes["b"].get_ylim() and axes["b"].get_ylabel() == ""
    assert "SAME_QUANTITY_DIFFERENT_LIMITS" not in {d["code"] for d in cs.check(fig)["diagnostics"]}
    plt.close(fig)


def test_check_flags_rainbow_and_truncated_bars():
    fig, ax = plt.subplots()
    ax.bar(["a", "b"], [10, 12]); ax.set_ylim(9, 13)
    ax.imshow([[0, 1]], cmap="jet")
    codes = {d["code"] for d in cs.check(fig)["diagnostics"]}
    assert {"RAINBOW_COLORMAP", "BAR_NOT_FROM_ZERO"} <= codes
    plt.close(fig)


def test_dotplot_summarises_anndata_with_marker_groups():
    anndata = pytest.importorskip("anndata")
    rng = np.random.default_rng(5)
    adata = anndata.AnnData(rng.poisson(1, (60, 4)).astype(float), obs=pd.DataFrame({"cell_type": ["T", "B", "NK"] * 20},
                            index=[f"c{i}" for i in range(60)]), var=pd.DataFrame(index=["CD3E", "MS4A1", "NKG7", "LYZ"]))
    ax = cs.pl.dotplot(adata, {"Lymphoid": ["CD3E", "MS4A1", "NKG7"], "Myeloid": ["LYZ"]}, groupby="cell_type")
    assert [tick.get_text() for tick in ax.get_xticklabels()] == ["CD3E", "MS4A1", "NKG7", "LYZ"]
    assert ax.get_xticks()[3] - ax.get_xticks()[2] > 1  # gap between marker groups
    assert {"Lymphoid", "Myeloid"} <= {text.get_text() for text in ax.texts}
    plt.close(ax.figure)
    ax = cs.pl.dotplot(adata, {"T": ["CD3E"], "B": ["MS4A1"]}, groupby="cell_type", column_order=["MS4A1", "CD3E"])
    titles = {text.get_text(): text.xy[0] for text in ax.texts}
    assert titles["B"] < titles["T"]  # group names follow their genes when columns are reordered
    plt.close(ax.figure)


def test_constant_groups_are_skipped_and_density_plots_keep_requested_statistics():
    flat = pd.DataFrame({"arm": np.repeat(["A", "B"], 3), "value": 0.0})
    with pytest.warns(UserWarning, match="do not vary"):
        ax = cs.plot(flat, "arm", "value", compare=True, unit="row")
    assert ax.cellstyle_stats.empty
    plt.close(ax.figure)
    same = pd.DataFrame({"arm": np.repeat(["A", "B"], 4), "donor": list("abcd") * 2, "value": [1.0, 2, 3, 4] * 2})
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        ax = cs.plot(same, "arm", "value", compare=True, pair="donor", test="wilcoxon")
    assert ax.cellstyle_stats.p.ge(.99).all()  # identical pairs: skipped (older SciPy raises) or P = 1, never an error
    plt.close(ax.figure)
    rng = np.random.default_rng(6)
    x = rng.normal(0, 1, 6000)
    ax = cs.plot(pd.DataFrame({"x": x, "y": x + rng.normal(0, 1, 6000)}), "x", "y", fit="linear")
    assert ax.cellstyle_stats.n[0] == 6000 and "least-squares" in cs.caption(ax.figure)
    plt.close(ax.figure)


def test_constant_input_skips_fit_and_correlation_with_a_warning():
    fig, ax = plt.subplots()
    for call in (cs.stats.correlation, cs.stats.fit):
        with pytest.warns(UserWarning, match="does not vary"):
            assert call(ax, [1, 2, 3, 4], [5, 5, 5, 5]) is None
    assert not ax.texts
    plt.close(fig)


def test_shared_log_axes_with_brackets_keep_log_ticks():
    rng = np.random.default_rng(0)
    fig, axes = cs.panels("ab")
    for ax, scale in zip(axes.values(), (1, 30)):
        data = pd.DataFrame({"g": np.repeat(["a", "b"], 6), "v": 10 ** rng.normal(1, .3, 12) * scale})
        ax.set_yscale("log")
        cs.plot(data, "g", "v", ax=ax, compare=True, unit="row")
    cs.style_plot(fig)
    ticks = axes["a"].get_yticks()
    assert np.allclose(np.log10(ticks), np.round(np.log10(ticks)))
    plt.close(fig)


def test_fit_and_correlation_notes_take_different_corners():
    rng = np.random.default_rng(0)
    x = rng.normal(size=30)
    fig, ax = plt.subplots()
    cs.stats.fit(ax, x, x + rng.normal(size=30))
    cs.stats.correlation(ax, x, x)
    assert len({text.get_position() for text in ax.texts}) == 2
    plt.close(fig)


def test_enrichment_size_guide_is_valid_for_a_narrow_range():
    table = pd.DataFrame({"term": list("abc") * 2, "group": np.repeat(["u", "v"], 3), "padj": [.01] * 6,
                          "ratio": [.123, .124, .125] * 2})
    ax = cs.pl.enrichment(table, "term", "ratio", p="padj", size="ratio", group="group")
    assert all(np.isfinite(handle.get_markersize()) for handle in ax.get_legend().legend_handles)
    plt.close(ax.figure)


def test_shared_limits_cover_inverted_axes_and_keep_their_direction():
    fig, axes = cs.panels("ab")
    for ax, limits in zip(axes.values(), ((10, 0), (100, 20))):
        ax.plot([0, 1], limits)
        ax.set_ylabel("Depth (m)")
        ax.set_ylim(*limits)
    cs.style_plot(fig)
    assert all(ax.get_ylim() == (100, 0) for ax in axes.values())
    plt.close(fig)


def test_compare_counts_only_measured_replicates():
    data = pd.DataFrame({"g": np.repeat(["a", "b"], 5), "v": [1, 2, 3, 4, np.nan, 5, 6, 7, 8, 9.]})
    fig, ax = plt.subplots()
    cs.plot(data.dropna(), "g", "v", ax=ax)
    table = cs.compare(ax, data, "g", "v", unit="row")
    assert {table.n_a[0], table.n_b[0]} == {4, 5} and np.isfinite(table.p[0])
    plt.close(fig)


def test_cell_type_and_ontology_names_shorten_from_the_obvious_words():
    from cellstyle.labelfit import _shorten, abbreviate, condense
    assert abbreviate("CD4-positive, alpha-beta T cell") == "CD4+ αβ T cell"
    assert abbreviate("plasmacytoid dendritic cell") == "pDC"
    assert abbreviate("Antigen processing and presentation - Homo sapiens (human)") == "Antigen processing & presentation"
    assert condense(["CD4 T cells", "CD8 T cells", "B cells\nn = 3"]) == ["CD4 T", "CD8 T", "B\nn = 3"]
    assert condense(["T cells", "T cell"]) == ["T cells", "T cell"]
    assert _shorten("pos. reg. of T cell activation", 20, len) == "pos. reg. of T cell…"
    assert _shorten("response to interferon gamma", 16, len) == "response…"


def test_user_abbreviations_come_first():
    from cellstyle import labelfit
    saved = list(labelfit.ABBREVIATIONS)
    cs.abbreviations({"tumour-infiltrating lymphocytes": "TIL"})
    assert cs.abbreviate("CD8 tumour-infiltrating lymphocytes") == "CD8 TIL"
    labelfit.ABBREVIATIONS[:] = saved


def test_stacked_panels_share_x_and_repeated_legends_merge():
    fig, axes = cs.panels("a;b", size=(60, 70))
    for ax, top in zip(axes.values(), (5, 10)):
        ax.plot([0, top], [0, 1], label="Control")
        ax.set_xlabel("Time (h)")
        ax.legend()
    cs.style_plot(fig)
    assert axes["a"].get_xlim() == axes["b"].get_xlim() and axes["a"].get_xlabel() == "" and axes["b"].get_xlabel()
    assert all(ax.get_legend() is None for ax in axes.values()) and len(fig.legends) == 1
    plt.close(fig)


def test_theme_text_is_black():
    fig, ax = cs.figure()
    with cs.theme_context():
        assert matplotlib.colors.to_hex(matplotlib.rcParams["text.color"]) == "#000000"
    plt.close(fig)


def test_enrichment_top_ignores_duplicate_index_labels():
    table = pd.DataFrame({"term": list("abcd"), "ratio": [.1, .2, .3, .4], "padj": [.001, .5, .6, .7]}, index=[0, 0, 1, 1])
    ax = cs.pl.enrichment(table, "term", "ratio", p="padj", top=1)
    assert [tick.get_text() for tick in ax.get_yticklabels()] == ["a"]
    plt.close(ax.figure)


def test_two_points_get_no_inference_and_units_keep_their_pairing():
    fig, ax = plt.subplots()
    for call in (cs.stats.correlation, cs.stats.fit):
        with pytest.warns(UserWarning, match="fewer than three"):
            assert call(ax, [1, 2], [1, 3]) is None
    plt.close(fig)
    rng = np.random.default_rng(1)
    data = pd.DataFrame({"time": np.tile(np.repeat(["pre", "post"], 3), 4), "donor": np.repeat(list("abcd"), 6),
                         "well": np.tile([1, 2, 3], 8), "v": rng.normal(size=24) + np.tile(np.repeat([0, 2], 3), 4)})
    ax = cs.plot(data, "time", "v", pair="donor", unit="donor", compare=True)
    assert ax.cellstyle_stats.n_a[0] == 4
    plt.close(ax.figure)
    data["sample"] = data.donor + data.time
    ax = cs.plot(data, "time", "v", pair="donor", unit="sample", compare=True)
    assert ax.cellstyle_stats.n_a[0] == 4
    plt.close(ax.figure)


def test_legends_with_different_colours_stay_separate_and_clipped_dots_are_marked():
    fig, axes = cs.panels("ab", size=(120, 50))
    for ax, colours in zip(axes.values(), (("C0", "C1"), ("C1", "C0"))):
        for name, colour in zip("AB", colours):
            ax.plot([0, 1], [0, 1], color=colour, label=name)
        ax.legend()
    cs.style_plot(fig)
    assert not fig.legends
    plt.close(fig)
    means = pd.DataFrame([[0., 5.], [1., 2.]], index=["a", "b"], columns=["g1", "g2"])
    ax = cs.pl.dotplot(means, means / 5, vmax=2, allow_clipping=True)
    assert any(getattr(child, "_colorbar", None) is not None and child._colorbar.extend == "max" for child in ax.child_axes)
    plt.close(ax.figure)


def test_label_styles_full_short_and_lineage():
    from cellstyle.labelfit import condense, lineage
    assert condense(["T cell activation", "T cell receptor signaling", "CD4 T cells"]) == ["T activation", "T cell receptor signaling", "CD4 T"]
    assert lineage("exhausted CD8 T cells") == "CD8 T (exhausted)" and lineage("T cell activation") == "T (activation)"
    assert lineage("regulation of T cell activation") == "regulation of T cell activation"
    names = ["exhausted CD8-positive, alpha-beta T cells", "naive CD4-positive, alpha-beta T cells", "plasmacytoid dendritic cells"]
    data = pd.DataFrame({"type": np.repeat(names, 5), "v": np.arange(15.)})
    shown = {}
    for style in ("full", "short", "lineage"):
        fig, ax = cs.figure((90, 50))
        cs.plot(data, "type", "v", ax=ax)
        cs.style_plot(fig, labels=style)
        ax.figure.canvas.draw()
        shown[style] = {tick.get_text().replace("\n", " ") for tick in ax.get_yticklabels()}
        plt.close(ax.figure)
    assert shown["full"] == set(names)
    assert "pDC" in shown["short"] and "pDC" in shown["lineage"]
    assert any(label.endswith("(exhausted)") for label in shown["lineage"])
    with pytest.raises(ValueError):
        cs.label_style("tiny")
    cs.label_style("full")
    ax = cs.plot(data, "type", "v")
    ax.figure.canvas.draw()
    cs.label_style("short")
    assert {tick.get_text().replace("\n", " ") for tick in ax.get_yticklabels()} == set(names)
    plt.close(ax.figure)


def test_dose_response_needs_residual_degrees_of_freedom():
    fig, ax = plt.subplots()
    with pytest.raises(ValueError, match="at least five"):
        cs.stats.fit(ax, [1, 10, 100, 1000], [0, 1, 3, 4], "dose-response")
    plt.close(fig)


@pytest.fixture
def response_theme(tmp_path, monkeypatch):
    (tmp_path / "cellstyle.json").write_text(json.dumps({
        "colors": {"PR": "#009E73", "SD": "#CC79A7", "PD": "#E69F00"},
        "order": {"response": ["CR", "PR", "SD", "PD"]},
        "names": {"pfs_months": "Progression-free survival (months)"},
        "abbreviations": {"tumour-infiltrating lymphocytes": "TIL"}, "labels": "short"}))
    (tmp_path / "analysis").mkdir()
    monkeypatch.chdir(tmp_path / "analysis")


def test_project_theme_sets_colours_order_names_and_abbreviations(response_theme):
    data = pd.DataFrame({"response": np.repeat(["PD", "SD", "PR"], 6), "pfs_months": np.arange(18.)})
    ax = cs.plot(data, "response", "pfs_months")
    assert [tick.get_text() for tick in ax.get_xticklabels()] == ["PR", "SD", "PD"]
    assert ax.get_ylabel() == "Progression-free survival (months)"
    drawn = {matplotlib.colors.to_hex(collection.get_facecolor()[0]) for collection in ax.collections if len(collection.get_facecolor())}
    assert {"#009e73", "#cc79a7", "#e69f00"} <= drawn
    assert cs.abbreviate("tumour-infiltrating lymphocytes") == "TIL"
    plt.close(ax.figure)


def test_check_flags_and_restyle_fixes_colours_that_break_the_theme(response_theme):
    fig, ax = plt.subplots()
    for name in ("PR", "SD", "PD"):
        ax.plot([0, 1], [0, 1], label=name)
    ax.bar(["PR", "PD"], [3, 1])
    ax.legend()
    # 3 lines, their 3 legend symbols and 2 bars
    assert sum(d["code"] == "THEME_COLOUR_CONFLICT" for d in cs.check(fig)["diagnostics"]) == 8
    cs.restyle(fig)
    report = cs.check(fig)
    assert not [d for d in report["diagnostics"] if d["code"] == "THEME_COLOUR_CONFLICT"] and report["status"] == "PASS"
    assert matplotlib.colors.to_hex(ax.get_legend().legend_handles[0].get_color()) == "#009e73"
    plt.close(fig)


def _faces(ax):
    return {matplotlib.colors.to_hex(c) for artist in ax.collections for c in artist.get_facecolor()} | {
        matplotlib.colors.to_hex(p.get_facecolor()) for p in ax.patches if p.get_window_extent().width}


@pytest.mark.parametrize("kind", ["boxplot", "violinplot"])
def test_restyle_repaints_seaborn_marks_tied_to_their_legend_by_colour(response_theme, kind):
    sns = pytest.importorskip("seaborn")
    data = pd.DataFrame({"arm": np.repeat(["PR", "SD", "PD"], 20), "g": np.tile(["a", "b"], 30),
                         "y": np.random.default_rng(0).normal(size=60)})
    fig, ax = plt.subplots()
    getattr(sns, kind)(data, x="g", y="y", hue="arm", ax=ax)
    cs.restyle(fig)
    legend = fig.legends[0] if fig.legends else ax.get_legend()
    keys = {t.get_text(): matplotlib.colors.to_hex(h.get_facecolor()) for h, t in zip(legend.legend_handles, legend.get_texts())}
    assert keys == {"PR": "#009e73", "SD": "#cc79a7", "PD": "#e69f00"} and set(keys.values()) <= _faces(ax)
    assert cs.check(fig)["status"] == "PASS"
    plt.close(fig)


def test_restyle_never_repaints_seaborn_marks_whose_colours_are_ambiguous(response_theme):
    sns = pytest.importorskip("seaborn")
    data = pd.DataFrame({"arm": np.repeat(["PR", "SD", "PD"], 20), "g": np.tile(["a", "b"], 30),
                         "y": np.random.default_rng(0).normal(size=60)})
    fig, ax = plt.subplots()
    sns.boxplot(data, x="g", y="y", hue="arm", ax=ax)
    ax.fill_between([-.4, .4], 2, 2.2, color="#8a2be2")  # a filled mark no legend entry names
    before = _faces(ax)
    with pytest.warns(UserWarning, match="cs.restyle left PR, SD, PD"):
        cs.restyle(fig)
    assert _faces(ax) == before and cs.check(fig)["status"] != "PASS"
    plt.close(fig)


def test_restyle_repaints_scanpy_points_tied_to_their_legend_by_colour(response_theme):
    sc = pytest.importorskip("scanpy")
    import anndata
    rng = np.random.default_rng(0)
    adata = anndata.AnnData(rng.normal(size=(60, 3)))
    adata.obs["arm"] = pd.Categorical(np.repeat(["PR", "SD", "PD"], 20))
    adata.obsm["X_umap"] = rng.normal(size=(60, 2))
    ax = sc.pl.umap(adata, color="arm", show=False)
    cs.restyle(ax.figure)
    points = {matplotlib.colors.to_hex(c) for c in ax.collections[0].get_facecolor()}
    assert points == {"#009e73", "#cc79a7", "#e69f00"} and not ax.get_xticks().size
    assert cs.check(ax.figure)["status"] == "PASS"
    plt.close(ax.figure)


def test_merged_panel_legends_keep_unverified_scanpy_groups(response_theme):
    sc = pytest.importorskip("scanpy")
    import anndata
    rng = np.random.default_rng(0)
    adata = anndata.AnnData(rng.normal(size=(60, 3)))
    adata.obs["arm"] = pd.Categorical(np.repeat(["PR", "SD", "PD"], 20))
    adata.uns["arm_colors"] = ["#e69f00", "#009e73", "#cc79a7"]  # theme colours on Scanpy's empty legend stand-ins
    adata.obsm["X_umap"] = rng.normal(size=(60, 2))
    fig, axes = plt.subplots(1, 2)
    for ax in axes:
        sc.pl.umap(adata, color="arm", ax=ax, show=False)
    with pytest.warns(UserWarning, match="cs.restyle left"):
        cs.restyle(fig)
    report = cs.check(fig)
    # The names move onto the data (Scanpy's legend_loc="on data"); colours still unread stay unverified.
    assert {t.get_text() for t in axes[0].texts} == {"PR", "SD", "PD"}
    assert report["status"] == "PARTIAL" and {c["label"] for c in report["unverified_colours"]} == {"PR", "SD", "PD"}
    plt.close(fig)


def test_check_never_passes_theme_colours_it_cannot_read_or_that_differ(response_theme):
    sns = pytest.importorskip("seaborn")
    data = pd.DataFrame({"arm": np.repeat(["PR", "SD", "PD"], 20), "g": np.tile(["a", "b"], 30),
                         "y": np.random.default_rng(0).normal(size=60)})
    theme = cs.project()["colors"]
    fig, ax = plt.subplots()
    sns.boxplot(data, x="arm", y="y", hue="arm", palette=theme, saturation=1, ax=ax)
    assert cs.check(fig)["status"] == "PASS"
    ax.patches[0].set_facecolor("black")  # one box repainted after drawing with the right palette
    report = cs.check(fig)
    assert report["status"] == "WARN" and '"PR" is drawn in #000000' in report["diagnostics"][0]["message"]
    plt.close(fig)
    fig, ax = plt.subplots()
    sns.boxplot(data, x="arm", y="y", hue="arm", palette=theme, ax=ax)  # seaborn's saturation=.75 changes the colours
    assert sum(d["code"] == "THEME_COLOUR_CONFLICT" for d in cs.check(fig)["diagnostics"]) == 3
    plt.close(fig)
    fig, ax = plt.subplots()
    sns.boxplot(data, x="g", y="y", hue="arm", palette=theme, saturation=1, ax=ax)  # legend stand-ins only
    report = cs.check(fig)
    assert report["status"] == "PARTIAL" and [c["label"] for c in report["unverified_colours"]] == ["PR", "SD", "PD"]
    plt.close(fig)


def test_project_theme_warns_about_confusable_colours_and_rejects_unknown_keys(tmp_path):
    path = tmp_path / "cellstyle.json"
    path.write_text(json.dumps({"colors": {"A": "#d62728", "B": "#2ca02c"}}))
    cs.use_project(path)
    with pytest.warns(UserWarning, match="hard to tell apart for A and B"):
        cs.project()
    other = tmp_path / "other.json"
    other.write_text(json.dumps({"colours": {}}))
    cs.use_project(other)
    with pytest.raises(ValueError, match="unknown keys"):
        cs.project()
    cs.use_project(None)


def test_fit_and_correlation_keep_both_tables_and_guard_log_and_inverted_axes():
    rng = np.random.default_rng(0)
    x = rng.uniform(1, 10, 20)
    fig, ax = plt.subplots()
    cs.stats.fit(ax, x, 2 * x + rng.normal(size=20))
    cs.stats.correlation(ax, x, x ** 2)
    assert len(ax.cellstyle_stats) == 2 and np.isfinite(ax.cellstyle_stats.slope[0])
    ax.set_yscale("log")
    with pytest.raises(ValueError, match="positive"):
        cs.stats.fit(ax, x, x - 5)
    plt.close(fig)
    data = pd.DataFrame({"g": np.repeat(["a", "b"], 3), "v": [1, 2, 3, 11, 12, 13.]})
    fig, ax = plt.subplots()
    ax.scatter(data.g, data.v)
    ax.invert_yaxis()
    with pytest.raises(ValueError, match="upright"):
        cs.compare(ax, data, "g", "v", unit="row")
    plt.close(fig)


def test_theme_handles_error_bars_and_keeps_highlight_grey(response_theme):
    fig, ax = plt.subplots()
    ax.errorbar([0, 1], [1, 2], yerr=.2, label="PR")
    assert [d["code"] for d in cs.check(fig)["diagnostics"]].count("THEME_COLOUR_CONFLICT") == 1
    ax.legend()  # an error-bar legend symbol is strokes (a LineCollection), never "hollow"
    cs.restyle(fig)
    assert matplotlib.colors.to_hex(ax.lines[0].get_color()) == "#009e73" and cs.check(fig)["status"] == "PASS"
    plt.close(fig)
    rng = np.random.default_rng(0)
    data = pd.DataFrame({"x": rng.normal(size=30), "y": rng.normal(size=30), "response": np.tile(["PR", "SD", "PD"], 10)})
    ax = cs.plot(data, "x", "y", hue="response", highlight=["PR"])
    drawn = {matplotlib.colors.to_hex(collection.get_facecolor()[0]) for collection in ax.collections}
    assert "#bdbdbd" in drawn and "#cc79a7" not in drawn
    plt.close(ax.figure)


def test_groups_are_packed_and_axes_are_thicker():
    data = pd.DataFrame({"g": np.repeat(["a", "b", "c"], 6), "v": np.arange(18.)})
    ax = cs.plot(data, "g", "v")
    assert np.isclose(ax.figure.get_figwidth() * 25.4, 25 + 12 * 3) and ax.spines["left"].get_linewidth() == .8
    plt.close(ax.figure)
    fig, axes = cs.panels("ab", size=(180, 60))
    cs.plot(data, "g", "v", ax=axes["a"])
    axes["b"].plot([0, 1], [0, 1])
    cs.style_plot(fig)
    fig.canvas.draw()
    widths = {name: ax.get_position().width * fig.get_figwidth() * 25.4 for name, ax in axes.items()}
    assert widths["a"] < 45 < widths["b"]
    plt.close(fig)


def test_pca_uses_theme_colours_and_heatmap_takes_an_index_of_row_names(response_theme):
    rng = np.random.default_rng(0)
    samples = pd.DataFrame(rng.normal(size=(6, 40)), index=[f"s{i}" for i in range(6)])
    meta = pd.DataFrame({"response": ["PR", "SD", "PD"] * 2}, index=samples.index)
    ax = cs.pl.pca(samples, meta=meta, color="response")
    drawn = {matplotlib.colors.to_hex(colour) for collection in ax.collections for colour in collection.get_facecolor()}
    assert {"#009e73", "#cc79a7", "#e69f00"} <= drawn
    plt.close(ax.figure)
    matrix = pd.DataFrame(rng.normal(size=(8, 4)), index=[f"g{i}" for i in range(8)], columns=list("abcd"))
    ax = cs.pl.heatmap(matrix, label_rows=matrix.index[:2])
    plt.close(ax.figure)


def test_pca_refuses_missing_group_metadata():
    matrix = pd.DataFrame(np.random.default_rng(3).normal(0, 1, (6, 20)), index=[f"S{i}" for i in range(6)])
    meta = pd.DataFrame({"condition": ["A", "A", "A", "B", "B", None]}, index=matrix.index)
    with pytest.raises(ValueError, match="missing values"):
        cs.pl.pca(matrix, meta=meta, color="condition")
    plt.close("all")


def test_compare_finds_groups_whose_names_hold_line_breaks_or_were_wrapped():
    rng = np.random.default_rng(5)
    for names in (["Control\n(day 1)", "Treated\n(day 1)"],
                  ["Vehicle control after one week", "Treated with compound after one week"]):
        frame = pd.DataFrame({"group": np.repeat(names, 6), "value": rng.normal(0, 1, 12)})
        ax = cs.plot(frame, x="group", y="value", compare=True, unit="row")
        assert set(ax.cellstyle_stats[["group_a", "group_b"]].iloc[0]) == set(names)
        plt.close(ax.figure)


def test_dotplot_fraction_counts_only_measured_cells():
    anndata = pytest.importorskip("anndata")
    from cellstyle.matrices import _summarise
    adata = anndata.AnnData(np.array([[2.], [np.nan], [0.], [3.]]), obs=pd.DataFrame({"g": ["a", "a", "b", "b"]}, index=list("wxyz")),
                            var=pd.DataFrame(index=["CD3E"]))
    mean, fraction, _ = _summarise(adata, ["CD3E"], "g", None)
    assert mean.loc["a", "CD3E"] == 2 and fraction.loc["a", "CD3E"] == 1 and fraction.loc["b", "CD3E"] == .5


def test_panels_are_sized_by_their_groups_and_repeated_panels_match():
    rng = np.random.default_rng(2)
    sets = ["IFN", "Hypoxia", "EMT", "MYC", "E2F"]
    fig, axes = cs.panels("abc", size=(183, 55))
    for name in "abc":
        cs.plot(pd.DataFrame({"gene set": np.repeat(sets, 5), "Score": rng.normal(0, 1, 25)}), "gene set", "Score", ax=axes[name])
    cs.style_plot(fig)
    fig.canvas.draw()
    boxes = [ax.get_position() for ax in axes.values()]
    assert np.allclose([box.width for box in boxes], boxes[0].width, atol=.002) and len({ax.get_ylim() for ax in axes.values()}) == 1
    assert len({tuple(tick.get_text() for tick in ax.get_xticklabels()) for ax in axes.values()}) == 1
    plt.close(fig)
    widths = {}
    for mode in ("content", "equal"):
        fig, axes = cs.panels("abc", size=(183, 55), widths=mode)
        cs.plot(pd.DataFrame({"arm": np.repeat(["Vehicle", "Drug"], 6), "Volume": rng.normal(5, 1, 12)}), "arm", "Volume", ax=axes["a"])
        cs.plot(pd.DataFrame({"gene set": np.repeat(sets, 5), "Score": rng.normal(0, 1, 25)}), "gene set", "Score", ax=axes["b"])
        axes["c"].scatter(rng.normal(0, 1, 30), rng.normal(0, 1, 30))
        cs.style_plot(fig)
        fig.canvas.draw()
        widths[mode] = [ax.get_position().width * fig.get_figwidth() for ax in axes.values()]
        plt.close(fig)
    assert widths["content"][1] > 2 * widths["content"][0]
    with pytest.raises(ValueError, match="widths"):
        cs.style_plot(plt.figure(), widths="wide")
    plt.close("all")


def test_text_sizes_keep_one_hierarchy_in_every_preset():
    from cellstyle.theme import text_sizes
    assert text_sizes() == {"letter": 10, "axes.titlesize": 9, "axes.labelsize": 8, "xtick.labelsize": 7, "ytick.labelsize": 7,
                            "legend.fontsize": 6.5, "legend.title_fontsize": 6.5, "annotation": 6}
    for size in (89, "nature-single", "slide"):
        fig, ax = cs.figure(size)
        roles = fig._cellstyle_roles
        ranked = [roles[key] for key in ("letter", "axes.titlesize", "axes.labelsize", "xtick.labelsize", "legend.fontsize", "annotation")]
        assert ranked == sorted(ranked, reverse=True) and ax.xaxis.label.get_fontsize() == roles["axes.labelsize"]
        plt.close(fig)
    fig, _ = cs.figure("nature-single")
    assert max(v for k, v in fig._cellstyle_roles.items() if k not in ("letter", "scale", "mode")) == 7 and fig._cellstyle_roles["annotation"] == 5
    plt.close(fig)


def test_rotated_group_labels_keep_their_counts():
    names = ["Control", "Low dose", "Mid dose", "High dose", "Recovery", "Washout", "Vehicle", "Naive"]
    data = pd.DataFrame({"g": pd.Categorical(np.repeat(names, 6), names), "v": np.random.default_rng(0).normal(0, 1, 48)})
    fig, ax = cs.figure((60, 50))
    cs.plot(data, "g", "v", ax=ax, compare="Control", unit="row")
    cs.style_plot(fig)
    fig.canvas.draw()
    assert all("n = 6" in tick.get_text() for tick in ax.get_xticklabels())
    plt.close(fig)


def test_axes_in_separate_nested_grids_keep_their_own_scales():
    fig = plt.figure()
    outer = fig.add_gridspec(2, 1)
    axes = [fig.add_subplot(outer[i].subgridspec(1, 1)[0]) for i in range(2)]
    for ax, top in zip(axes, (1, 100)):
        ax.plot([0, 1], [0, top])
        ax.set_ylabel("Signal")
    cs.style_plot(fig)
    assert axes[1].get_ylabel() == "Signal" and axes[0].get_ylim() != axes[1].get_ylim()
    plt.close(fig)


def test_standalone_compare_caption_does_not_claim_points_are_means():
    data = pd.DataFrame({"g": np.repeat(["a", "b"], 12), "donor": np.tile(np.repeat(list("pqrs"), 3), 2), "v": np.arange(24.)})
    data["donor"] = data["g"] + data["donor"]
    fig, ax = plt.subplots()
    ax.scatter(data["g"], data["v"])
    cs.compare(ax, data, "g", "v", unit="donor")
    assert "tested on the mean of each" in cs.caption(fig) and "points are" not in cs.caption(fig)
    plt.close(fig)


def test_check_reports_overlapping_text_and_notes_avoid_data():
    fig, ax = plt.subplots()
    ax.text(.5, .5, "first label", transform=ax.transAxes)
    ax.text(.52, .5, "second label", transform=ax.transAxes)
    assert "TEXT_OVERLAP" in {item["code"] for item in cs.check(fig)["diagnostics"]}
    plt.close(fig)
    rng = np.random.default_rng(1)
    x = rng.uniform(0, 1, 400)
    data = pd.DataFrame({"x": x, "y": rng.uniform(0, 1, 400)})
    fig, axes = cs.panels("ab", size=(70, 40))
    for name in "ab":
        cs.plot(data, "x", "y", ax=axes[name], fit="linear")
    cs.style_plot(fig)
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    for ax in axes.values():
        note = next(text for text in ax.texts if hasattr(text, "_cellstyle_points"))
        box, points = note.get_window_extent(renderer), ax.transData.transform(note._cellstyle_points)
        assert not ((points[:, 0] > box.x0) & (points[:, 0] < box.x1) & (points[:, 1] > box.y0) & (points[:, 1] < box.y1)).any()
    assert "TEXT_OVERLAP" not in {item["code"] for item in cs.check(fig)["diagnostics"]}
    plt.close(fig)


def test_crowded_examples_have_no_overlapping_text():
    rng = np.random.default_rng(1)
    frame = lambda names, n: pd.DataFrame({"group": np.repeat(names, n), "Value": rng.normal(0, 1, n * len(names)) + np.repeat(np.arange(len(names)), n)})
    x = rng.normal(5, 2, 60)
    scatter = pd.DataFrame({"IFNG score": x, "CXCL9 (log2 TPM)": 1.2 * x + rng.normal(0, 1.5, 60)})
    figures = [cs.plot(frame(["PR", "SD", "PD"], 8), "group", "Value", compare=True, unit="row").figure,
               cs.plot(frame(["A", "B", "C", "D"], 10), "group", "Value", compare=True, unit="row").figure,
               cs.plot(scatter, "IFNG score", "CXCL9 (log2 TPM)", fit="linear", corr="spearman").figure]
    fig, axes = cs.panels("abcd", size=(183, 55))
    cs.plot(frame(["PR", "SD", "PD"], 8), "group", "Value", ax=axes["a"], compare=True, unit="row")
    cs.plot(frame(["Vehicle", "Drug"], 8), "group", "Value", ax=axes["b"], compare=True, unit="row")
    cs.plot(scatter, "IFNG score", "CXCL9 (log2 TPM)", ax=axes["c"], fit="linear")
    cs.plot(frame(["CD4 T", "CD8 T", "NK", "B", "Monocyte", "DC", "Treg"], 6), "group", "Value", ax=axes["d"])
    cs.style_plot(fig)
    fig2, ax = cs.figure("slide-half")
    cs.plot(frame(["PR", "SD", "PD"], 8), "group", "Value", ax=ax, compare=True, unit="row")
    cs.style_plot(fig2)
    for figure in [*figures, fig, fig2]:
        codes = {item["code"] for item in cs.check(figure)["diagnostics"]}
        assert not codes & {"TEXT_OVERLAP", "TICK_LABEL_OVERLAP"}
    plt.close("all")


def test_heatmap_tracks_use_theme_colours_like_their_legend(response_theme):
    rng = np.random.default_rng(0)
    matrix = pd.DataFrame(rng.normal(size=(8, 6)), index=[f"g{i}" for i in range(8)], columns=[f"s{i}" for i in range(6)])
    samples = pd.DataFrame({"response": ["PR", "SD", "PD"] * 2}, index=matrix.columns)
    ax = cs.pl.heatmap(matrix, col_annot=samples)
    track = {matplotlib.colors.to_hex(patch.get_facecolor()) for child in ax.child_axes for patch in child.patches}
    assert track == {"#009e73", "#cc79a7", "#e69f00"}
    plt.close(ax.figure)


def test_shared_ticks_reach_the_tallest_panel_and_nested_pairs_use_unit_means():
    rng = np.random.default_rng(4)
    small = pd.DataFrame({"g": np.repeat(["a", "b"], 6), "Signal": rng.uniform(2, 10, 12)})
    fig, axes = cs.panels("ab", size=(120, 50))
    cs.plot(small, "g", "Signal", ax=axes["a"], compare=True, unit="row")
    axes["b"].plot([0, 1], [0, 100])
    axes["b"].set_ylabel("Signal")
    cs.style_plot(fig)
    assert max(axes["a"].get_yticks()) >= 80 and len(axes["a"].get_yticks()) < 12
    plt.close(fig)
    wells = pd.DataFrame({"time": np.tile(["pre", "post"], 30), "donor": np.repeat(list("abc"), 20),
                          "well": np.repeat(np.arange(30), 2), "v": rng.normal(size=60) + np.tile([0, 1], 30)})
    fig, ax = plt.subplots()
    ax.scatter(wells["time"], wells["v"])
    table = cs.compare(ax, wells, "time", "v", unit="donor", pair="well")
    assert table.n_a[0] == 3
    plt.close(fig)


def test_volcano_margin_lists_are_ordered_and_clear_of_the_data():
    names = [f"G{i}" for i in range(60)]
    lfc = np.r_[np.linspace(-4, -1.5, 20), np.linspace(1.5, 4, 20), np.linspace(-.5, .5, 20)]
    table = pd.DataFrame({"lfc": lfc, "padj": np.r_[np.logspace(-30, -3, 20), np.logspace(-3, -30, 20), np.full(20, .5)]}, index=names)
    ax = cs.pl.volcano(table, "lfc", "padj", label=12, margin=True)
    lists = cs.label_map(ax.figure)
    assert list(lists.loc[lists.side == "down", "shown"]) == names[:12] and list(lists.loc[lists.side == "up", "shown"]) == names[39:27:-1]
    assert list(lists["rank"]) == [*range(1, 13)] * 2
    ax.figure.canvas.draw()
    texts = {text.get_text(): text.get_window_extent() for text in ax.texts}
    points = ax.transData.transform(np.c_[lfc, -np.log10(table.padj)])
    assert max(texts[name].x1 for name in names[:12]) < points[:, 0].min() and min(texts[name].x0 for name in names[28:40]) > points[:, 0].max()
    assert texts["G0"].y0 > texts["G11"].y1 and min(box.x0 for box in texts.values()) > ax.bbox.x0
    assert not [d for d in cs.check(ax.figure)["diagnostics"] if d["code"] == "TEXT_OVERLAP"]
    plt.close(ax.figure)
    ax = cs.pl.volcano(table, "lfc", "padj", label=["G0", "G39", "G50"], margin=True)
    assert list(cs.label_map(ax.figure)["shown"]) == ["G0", "G39", "G50"]
    plt.close(ax.figure)
    fig, axes = cs.panels("ab")
    for ax in axes.values():
        cs.pl.volcano(table, "lfc", "padj", label=3, margin=True, ax=ax)
    cs.style_plot(fig)
    assert cs.label_map(fig).groupby("panel").size().to_dict() == {"a": 6, "b": 6}
    plt.close(fig)
    fig, ax = cs.figure((40, 40))
    with pytest.warns(UserWarning, match="label lists need"):
        cs.pl.volcano(table.rename(index=lambda name: name + "-a-very-long-gene-name"), "lfc", "padj", margin=True, ax=ax)
    assert ax.get_xlim()[0] < lfc.min() and ax.get_xlim()[1] > lfc.max()
    plt.close(fig)


def test_group_axis_titles_are_hidden_unless_asked_for():
    data = pd.DataFrame({"arm": np.repeat(["Vehicle", "Drug"], 5), "visit": np.tile([1, 2, 3, 4, 5], 2), "IL-6 (pg/mL)": np.arange(10.0)})
    ax = cs.plot(data, "arm", "IL-6 (pg/mL)")
    assert not ax.xaxis.label.get_visible() and ax.yaxis.label.get_visible()
    cs.style_plot(ax, group_titles=True)
    assert ax.xaxis.label.get_visible()
    plt.close(ax.figure)
    ax = cs.plot(data, "visit", "IL-6 (pg/mL)")
    assert ax.xaxis.label.get_visible()  # numbered groups still need their title
    plt.close(ax.figure)
    fig, ax = cs.figure()
    cs.plot(data.assign(**{"IL-6 (pg/mL)": 10.0 ** np.arange(10)}), "arm", "IL-6 (pg/mL)", ax=ax)
    ax.set_yscale("log")
    ax.set_yticks([1, 1e3, 1e6, 1e9])
    cs.style_plot(fig)
    assert ax.yaxis.label.get_visible() and not ax.xaxis.label.get_visible()
    plt.close(fig)


def test_compare_keeps_the_explicit_palette():
    from matplotlib.colors import to_hex
    data = pd.DataFrame({"arm": np.repeat(["T", "C"], 6), "score": np.r_[np.linspace(2, 3, 6), np.linspace(6, 7, 6)]})
    ax = cs.plot(data, "arm", "score", palette={"T": "#a100ff", "C": "#245577"}, compare=True, unit="row")
    assert {"#a100ff", "#245577"} <= {to_hex(color) for points in ax.collections for color in points.get_facecolors()}
    plt.close(ax.figure)
    ax = cs.plot(data, "arm", "score", palette={"T": "#a100ff", "C": "#245577"}, highlight=["T"])
    colours = {to_hex(color) for points in ax.collections for color in points.get_facecolors()}
    assert "#a100ff" in colours and "#bdbdbd" in colours and "#245577" not in colours
    plt.close(ax.figure)


def test_theme_handles_bare_error_bars_and_keeps_explicit_heatmap_keys(tmp_path):
    from matplotlib.colors import to_hex
    path = tmp_path / "cellstyle.json"
    path.write_text(json.dumps({"colors": {"Treated": "#d55e00", "Control": "#0072b2"}}))
    cs.use_project(path)
    try:
        fig, ax = plt.subplots()
        ax.errorbar([0, 1], [1, 2], yerr=.2, fmt="none", label="Treated")
        ax.legend()
        cs.style_plot(fig)
        assert cs.check(fig)["status"]
        plt.close(fig)
        fig, axes = cs.panels("ab")
        for ax in axes.values():
            ax.plot([0, 1], [0, 1], color="#000000", label="Treated")
        fig.legend(*axes["a"].get_legend_handles_labels())
        cs.restyle(fig)
        assert to_hex(fig.legends[0].legend_handles[0].get_color()) == to_hex(axes["a"].lines[0].get_color()) == "#d55e00"
        plt.close(fig)
        matrix = pd.DataFrame(np.arange(12.0).reshape(3, 4), index=list("abc"), columns=list("wxyz"))
        arms = pd.DataFrame({"arm": ["Treated", "Control"] * 2}, index=matrix.columns)
        ax = cs.pl.heatmap(matrix, scale_label="Expression", col_annot=arms, palette={"Treated": "#009e73", "Control": "#cc79a7"})
        legend = ax.get_legend()
        keys = {text.get_text(): to_hex(handle.get_facecolor()) for handle, text in zip(legend.legend_handles, legend.get_texts())}
        assert keys["Treated"] == "#009e73" and keys["Control"] == "#cc79a7"
        plt.close(ax.figure)
    finally:
        cs.use_project(None)


def test_shared_log_panels_get_ticks_across_every_decade():
    rng = np.random.default_rng(2)
    fig, axes = cs.panels("ab")
    for ax, scale in zip(axes.values(), (1, 1e4)):
        data = pd.DataFrame({"arm": np.repeat(["A", "B"], 6), "Titre": scale * np.r_[rng.uniform(1, 5, 6), rng.uniform(20, 90, 6)]})
        ax.set_yscale("log")
        cs.plot(data, "arm", "Titre", compare=True, unit="row", ax=ax)
    cs.style_plot(fig)
    ticks = axes["a"].get_yticks()
    assert list(ticks) == list(axes["b"].get_yticks()) and ticks.min() <= 10 and ticks.max() >= 1e5
    plt.close(fig)


def test_caption_reports_complete_pairs_when_pairing_is_incomplete():
    data = pd.DataFrame({"arm": np.repeat(["A", "B"], 5), "subject": [1, 2, 3, 4, 5, 3, 4, 5, 6, 7],
                         "value": [1.0, 2, 3, 4, 5, 4, 6, 9, 8, 9]})
    ax = cs.plot(data, "arm", "value", compare=True, pair="subject")
    assert ax.cellstyle_stats.n_a[0] == 3 and "complete pairs tested: 3 for A vs B" in cs.caption(ax.figure)
    plt.close(ax.figure)
    full = data.assign(subject=[1, 2, 3, 4, 5] * 2)
    ax = cs.plot(full, "arm", "value", compare=True, pair="subject")
    assert "complete pairs" not in cs.caption(ax.figure)
    plt.close(ax.figure)


def test_explicit_palette_survives_the_theme_and_narrow_log_ranges_share(tmp_path):
    from matplotlib.colors import to_hex
    path = tmp_path / "cellstyle.json"
    path.write_text(json.dumps({"colors": {"Treated": "#d55e00"}}))
    cs.use_project(path)
    try:
        data = pd.DataFrame({"dose": np.arange(10.0), "score": np.arange(10.0), "arm": ["Treated", "Control"] * 5})
        ax = cs.plot(data, "dose", "score", hue="arm", palette={"Treated": "#0000ff", "Control": "#808000"})
        cs.style_plot(ax.figure)
        assert "#0000ff" in {to_hex(c.get_facecolor()[0]) for c in ax.collections}
        assert "#0000ff" in {to_hex(h.get_facecolor()[0]) for h in ax.get_legend().legend_handles if hasattr(h, "get_facecolor")}
        plt.close(ax.figure)
        fig, axes = cs.panels("ab")
        for panel in axes.values():
            cs.plot(data, "dose", "score", hue="arm", palette={"Treated": "#0000ff", "Control": "#808000"}, ax=panel)
        cs.style_plot(fig)
        cs.restyle(fig)
        assert fig.legends and "#0000ff" in {to_hex(h.get_facecolor()[0]) for h in fig.legends[0].legend_handles}
        plt.close(fig)
        cells = pd.DataFrame({"sample": ["s1"] * 4 + ["s2"] * 4, "arm": ["Treated", "Control"] * 4})
        ax = cs.pl.proportions(cells, "sample", "arm", palette={"Treated": "#0000ff", "Control": "#808000"})
        cs.restyle(ax.figure)
        assert "#0000ff" in {to_hex(bar.get_facecolor()) for bar in ax.patches}
        assert "#0000ff" in {to_hex(h.get_facecolor()) for h in ax.get_legend().legend_handles}
        plt.close(ax.figure)
        ax = cs.plot(data.assign(dose=data.arm), "dose", "score")
        assert not getattr(ax, "_cellstyle_explicit", False)  # cs.plot's own colours still follow the theme
        plt.close(ax.figure)
    finally:
        cs.use_project(None)
    fig, axes = cs.panels("ab")
    for ax in axes.values():
        ax.set_yscale("log")
        ax.plot([0, 1], [2, 8])
        ax.set_ylim(2, 8)
        ax.set_yticks([2, 4, 8])
        ax.spines["left"].set_bounds(2, 8)
        ax.set_ylabel("Titre")
    cs.style_plot(fig)
    assert list(axes["b"].get_yticks()) == [2, 4, 8]
    plt.close(fig)


def test_panels_running_in_opposite_directions_keep_their_own_scales():
    fig, axes = cs.panels("ab;cd")
    for ax in axes.values():
        ax.plot([0, 1], [0, 1])
        ax.set(ylabel="Depth (m)", xlabel="Time (h)")
    axes["b"].invert_yaxis()
    axes["c"].invert_xaxis()
    cs.style_plot(fig)
    assert all(label.get_text() for label in axes["b"].get_yticklabels())
    assert all(label.get_text() for label in axes["a"].get_xticklabels())
    plt.close(fig)


def test_stacked_panels_with_fixed_ticks_are_labelled_across_the_shared_range():
    fig, axes = cs.panels("a;b")
    axes["a"].plot([0, 48], [0, 1])
    axes["a"].set_xticks([0, 24, 48])
    axes["b"].plot([0, 2], [0, 1])
    axes["b"].set_xticks([0, 1, 2])
    for ax in axes.values():
        ax.set(xlabel="Time (h)", ylabel="Signal")
    cs.style_plot(fig)
    assert max(axes["b"].get_xticks()) >= 40 and list(axes["a"].get_xticks()) == list(axes["b"].get_xticks())
    plt.close(fig)


def test_compare_on_many_numeric_doses_draws_the_comparison():
    data = pd.DataFrame({"dose": np.repeat(np.arange(10.0), 3), "response": np.arange(30.0)})
    ax = cs.plot(data, "dose", "response", compare=0.0, unit="row", palette={dose: "#000000" for dose in np.arange(10.0)})
    assert len(ax.cellstyle_stats) == 9
    plt.close(ax.figure)
    with pytest.raises(ValueError, match="choose one"):
        cs.plot(data, "dose", "response", compare=True, unit="row", fit="linear")


def test_side_by_side_panels_with_fixed_ticks_are_labelled_across_the_shared_range():
    fig, axes = cs.panels("ab")
    axes["a"].plot([0, 1], [0, 2])
    axes["a"].set_yticks([0, 1, 2])
    axes["b"].plot([0, 1], [0, 100])
    axes["b"].set_yticks([0, 50, 100])
    for ax in axes.values():
        ax.set(ylabel="Signal", xlabel="Time (h)")
    cs.style_plot(fig)
    assert max(axes["a"].get_yticks()) >= 80 and list(axes["a"].get_yticks()) == list(axes["b"].get_yticks())
    plt.close(fig)


def test_pca_points_and_ellipses_follow_a_theme_loaded_later(tmp_path):
    from matplotlib.colors import to_hex
    rng = np.random.default_rng(3)
    matrix = pd.DataFrame(rng.normal(size=(12, 20)), index=[f"s{i}" for i in range(12)])
    meta = pd.DataFrame({"arm": ["Treated", "Control"] * 6}, index=matrix.index)
    ax = cs.pl.pca(matrix, meta=meta, color="arm", ellipse=True)
    path = tmp_path / "cellstyle.json"
    path.write_text(json.dumps({"colors": {"Treated": "#009e73"}}))
    cs.use_project(path)
    try:
        cs.restyle(ax.figure)
        points = [c for c in ax.collections if getattr(c, "_cellstyle_group", None) == "Treated"]
        ellipses = [p for p in ax.patches if getattr(p, "_cellstyle_group", None) == "Treated"]
        assert points and all(to_hex(c.get_facecolor()[0]) == "#009e73" for c in points)
        assert ellipses and all(to_hex(p.get_edgecolor()) == "#009e73" for p in ellipses)
    finally:
        cs.use_project(None)
        plt.close(ax.figure)


def test_pca_scaled_drops_constant_features():
    rng = np.random.default_rng(4)
    matrix = pd.DataFrame(rng.normal(0, 1, (8, 6)), index=[f"S{i}" for i in range(8)], columns=list("abcdef"))
    matrix["z"] = 0.0
    ax = cs.pl.pca(matrix, scale=True)
    assert "z" not in ax.cellstyle_pca["loadings"].index and np.isfinite(ax.cellstyle_pca["loadings"]).all().all()
    assert "1 constant features dropped" in cs.caption(ax.figure)
    plt.close(ax.figure)


@pytest.fixture
def arm_theme(tmp_path, monkeypatch):
    (tmp_path / "cellstyle.json").write_text(json.dumps({"colors": {"Treated": "#009E73", "Control": "#CC79A7"}}))
    monkeypatch.chdir(tmp_path)


def test_check_reads_groups_behind_annotated_and_wrapped_ticks(arm_theme):
    rng = np.random.default_rng(0)
    cells = pd.DataFrame({"arm": np.repeat(["Treated", "Control"], 30), "donor": np.repeat(list("abcdef"), 10),
                          "y": rng.normal(size=60)})
    ax = cs.plot(cells, "arm", "y", compare=True, unit="donor")
    assert "Treated\nn = 3" in [t.get_text() for t in ax.get_xticklabels()] and cs.check(ax.figure)["status"] == "PASS"
    next(c for c in ax.collections if len(c.get_offsets()) > 1).set_facecolor("black")
    assert cs.check(ax.figure)["status"] == "WARN"
    plt.close(ax.figure)
    fig, ax = plt.subplots()
    ax.bar(["Treated", "Control"], [1, 2], color=["#009E73", "#000000"])
    ax.set_xticks([0, 1], ["Treat-\ned", "Ctrl"])
    ax.xaxis._cellstyle_shown = {"Treat-\ned": "Treated", "Ctrl": "Control"}  # as labelfit records a wrapped or short name
    assert [d for d in cs.check(fig)["diagnostics"] if d["code"] == "THEME_COLOUR_CONFLICT"][0]["message"].startswith('"Control"')
    plt.close(fig)


def test_check_reads_the_legend_symbols_shown(arm_theme):
    fig, ax = plt.subplots()
    ax.scatter([1, 2], [1, 2], label="Treated", color="#009E73")
    legend = ax.legend(loc="upper left")
    assert cs.check(fig)["status"] == "PASS"
    legend.legend_handles[0].set_facecolor("black")
    assert cs.check(fig)["status"] == "WARN"
    plt.close(fig)


def test_check_reads_every_bar_of_a_labelled_container(arm_theme):
    fig, ax = plt.subplots()
    bars = ax.bar(["x", "y", "z"], [1, 2, 3], color="#009E73", label="Treated")
    ax.legend()
    assert cs.check(fig)["status"] == "PASS"
    bars.patches[1].set_facecolor("black")
    assert cs.check(fig)["status"] == "WARN"
    plt.close(fig)


def test_dodged_theme_colours_without_names_are_unverified(response_theme):
    sns = pytest.importorskip("seaborn")
    data = pd.DataFrame({"arm": np.repeat(["PR", "SD", "PD"], 20), "g": np.tile(["a", "b"], 30),
                         "y": np.random.default_rng(0).normal(size=60)})
    fig, ax = plt.subplots()
    sns.boxplot(data, x="g", y="y", hue="arm", palette=cs.project()["colors"], saturation=1, legend=False, ax=ax)
    ax.patches[0].set_facecolor("black")
    report = cs.check(fig)
    assert report["status"] == "PARTIAL" and {c["label"] for c in report["unverified_colours"]} == {"PR", "SD", "PD"}
    plt.close(fig)


def test_restyle_leaves_a_shared_identity_unless_every_panel_can_follow(response_theme):
    sns = pytest.importorskip("seaborn")
    rng = np.random.default_rng(0)
    data = pd.DataFrame({"arm": np.repeat(["PR", "SD", "PD"], 20), "g": np.tile(["a", "b"], 30), "y": rng.normal(size=60)})
    original = {"PR": "#3366aa", "SD": "#ee8833", "PD": "#33aa55"}  # chosen colours, not a library default
    fig, (boxes, lines) = plt.subplots(1, 2)
    sns.boxplot(data, x="g", y="y", hue="arm", palette=original, saturation=1, ax=boxes)
    for name, colour in original.items():
        lines.plot([0, 1], rng.normal(size=2), color=colour, label=name)
    handles, labels = boxes.get_legend_handles_labels()
    boxes.get_legend().remove()
    fig.legend(handles, labels)
    with pytest.warns(UserWarning, match="cs.restyle left"):
        cs.restyle(fig)
    hexes = matplotlib.colors.to_hex
    assert [hexes(line.get_color()) for line in lines.lines] == list(original.values())
    assert [hexes(h.get_facecolor()) for h in fig.legends[0].legend_handles] == list(original.values())
    assert cs.check(fig)["status"] == "WARN"
    plt.close(fig)


def test_highlight_keeps_the_theme_colour(response_theme):
    data = pd.DataFrame({"arm": np.repeat(["PR", "SD", "PD"], 8), "y": np.random.default_rng(0).normal(size=24)})
    ax = cs.plot(data, "arm", "y", highlight=["PR"])
    assert cs.check(ax.figure)["status"] == "PASS"
    plt.close(ax.figure)


def test_numeric_ticks_are_coordinates_not_theme_clusters(tmp_path, monkeypatch):
    (tmp_path / "cellstyle.json").write_text(json.dumps({"colors": {"0": "#009E73", "1": "#CC79A7"}}))
    monkeypatch.chdir(tmp_path)
    rng = np.random.default_rng(0)
    fig, (scatter, series) = plt.subplots(1, 2)
    scatter.scatter(rng.uniform(0, 1, 50), rng.uniform(0, 1, 50), color="#444444")
    scatter.set_xticks([0, 1])
    for name in ("0", "1"):
        series.plot([0, 1], rng.normal(size=2), label=name)
    series.legend()
    assert not cs.check(fig)["unverified_colours"]
    cs.restyle(fig)
    assert [matplotlib.colors.to_hex(line.get_color()) for line in series.lines] == ["#009e73", "#cc79a7"]
    assert cs.check(fig)["status"] == "PASS"
    plt.close(fig)


def test_names_set_with_set_xticks_are_groups(response_theme):
    fig, ax = plt.subplots()
    ax.bar([0, 1], [1, 2])
    ax.set_xticks([0, 1], ["PR", "SD"])
    assert sum(d["code"] == "THEME_COLOUR_CONFLICT" for d in cs.check(fig)["diagnostics"]) == 2
    plt.close(fig)


@pytest.fixture
def ab_theme(tmp_path, monkeypatch):
    (tmp_path / "cellstyle.json").write_text(json.dumps({"colors": {"A": "#009e73", "B": "#cc79a7"}}))
    monkeypatch.chdir(tmp_path)


def test_restyle_leaves_a_group_whose_boxes_cannot_follow_its_line(ab_theme):
    sns = pytest.importorskip("seaborn")
    fig, ax = plt.subplots()
    sns.boxplot(x=["x"] * 4 + ["y"] * 4, y=[1, 4, 2, 3, 3, 6, 4, 5], hue=["A"] * 8, palette={"A": "#112233"},
                saturation=1, legend=True, ax=ax)
    ax.plot([0, 1], [2.5, 4.5], color="#112233", label="A")
    with pytest.warns(UserWarning, match="cs.restyle left A"):
        cs.restyle(fig)
    assert matplotlib.colors.to_hex(ax.lines[-1].get_color()) == "#112233"
    assert matplotlib.colors.to_hex(ax.get_legend().legend_handles[0].get_facecolor()) == "#112233"
    assert cs.check(fig)["status"] == "WARN"
    plt.close(fig)


@pytest.mark.parametrize("symbol", ["#bdbdbd", "none"])
def test_grey_or_hollow_legend_symbols_are_conflicts_outside_highlight(ab_theme, symbol):
    fig, ax = plt.subplots()
    ax.scatter([1, 2], [1, 2], color="#009e73", label="A")
    ax.legend().legend_handles[0].set_facecolor(symbol)
    assert cs.check(fig)["status"] == "WARN"
    plt.close(fig)
    fig, ax = plt.subplots()
    bars = ax.bar(["x", "y", "z"], [1, 2, 3], color="#009e73", label="A")
    bars.patches[1].set_facecolor("#bdbdbd")
    ax.legend()
    assert cs.check(fig)["status"] == "WARN"
    plt.close(fig)


@pytest.mark.parametrize("groups", [["x", "y"], ["0", "1"]])
@pytest.mark.parametrize("saturation", [1, .75])
def test_unnamed_dodged_theme_colours_are_unverified(ab_theme, groups, saturation):
    sns = pytest.importorskip("seaborn")
    data = pd.DataFrame({"g": np.tile(groups, 20), "arm": np.repeat(["A", "B"], 20),
                         "y": np.random.default_rng(0).normal(size=40)})
    fig, ax = plt.subplots()
    sns.boxplot(data=data, x="g", y="y", hue="arm", palette=cs.project()["colors"], saturation=saturation,
                legend=False, ax=ax)
    ax.patches[0].set_facecolor("black")
    report = cs.check(fig)
    assert report["status"] == "PARTIAL" and {c["label"] for c in report["unverified_colours"]} == {"A", "B"}
    plt.close(fig)


def test_shared_legend_keeps_an_explicit_palette(ab_theme):
    rng = np.random.default_rng(0)
    palette = {"A": "#1f77b4", "B": "#ff7f0e"}
    fig, (explicit, other) = plt.subplots(1, 2)
    cs.plot(pd.DataFrame({"arm": np.repeat(["A", "B"], 8), "y": rng.normal(size=16)}), "arm", "y", palette=palette, ax=explicit)
    for name, colour in palette.items():
        other.scatter(rng.normal(size=3), rng.normal(size=3), color=colour, label=name)
    fig.legend([matplotlib.patches.Patch(color=c) for c in palette.values()], list(palette))
    with pytest.warns(UserWarning, match="cs.restyle left"):
        cs.restyle(fig)
    hexes = matplotlib.colors.to_hex
    assert [hexes(c.get_facecolor()[0]) for c in other.collections] == list(palette.values())
    assert [hexes(h.get_facecolor()) for h in fig.legends[0].legend_handles] == list(palette.values())
    plt.close(fig)


def test_restyle_names_bars_by_the_tick_under_them(ab_theme):
    fig, ax = plt.subplots()
    ax.bar([1, 0], [2, 1], color=["#cc79a7", "#009e73"])
    ax.set_xticks([0, 1], ["A", "B"])
    assert cs.check(fig)["status"] == "PASS"
    cs.restyle(fig)
    assert cs.check(fig)["status"] == "PASS"
    assert [matplotlib.colors.to_hex(p.get_facecolor()) for p in ax.patches] == ["#cc79a7", "#009e73"]
    plt.close(fig)


def test_unit_row_is_refused_when_a_row_column_exists():
    data = pd.DataFrame({"arm": ["A"] * 6 + ["B"] * 6, "y": [1, 2, 4, 6, 8, 9, 2, 5, 4, 10, 9, 13.]})
    ax = cs.plot(data, "arm", "y", compare=True, unit="row")
    assert list(ax.cellstyle_stats[["n_a", "n_b"]].iloc[0]) == [6, 6]
    plt.close(ax.figure)
    with pytest.raises(ValueError, match='column named "row"'):
        cs.plot(data.assign(row=[1, 1, 2, 2, 3, 3] * 2), "arm", "y", compare=True, unit="row")
    plt.close("all")


def test_a_readable_labelled_point_does_not_hide_a_wrong_bar(ab_theme):
    fig, ax = plt.subplots()
    ax.bar(["A", "B"], [1, 2], color=["#000000", "#cc79a7"])
    ax.scatter(["A"], [1.5], color="#009e73", label="A")
    report = cs.check(fig)
    assert report["status"] == "WARN" and any('"A" is drawn in #000000' in d["message"] for d in report["diagnostics"])
    plt.close(fig)
