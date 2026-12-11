import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest

import cellstyle as cs


def test_feature_draws_highest_values_last_with_italic_gene(tmp_path):
    anndata = pytest.importorskip("anndata")
    pytest.importorskip("scanpy")
    rng = np.random.default_rng(0)
    adata = anndata.AnnData(rng.poisson(1, (200, 2)).astype(float), obsm={"X_umap": rng.normal(size=(200, 2))})
    adata.var_names = ["CD3E", "MS4A1"]
    adata.X[:5, 0] = 0
    import scipy.sparse; adata.layers["counts"] = scipy.sparse.csr_matrix(adata.X)
    adata.obs["n_genes"] = rng.integers(100, 900, 200)
    ax = cs.pl.feature(adata, "CD3E", output=tmp_path / "f.pdf")
    values = ax.collections[0].get_array()
    assert np.all(np.diff(values) >= 0) and values.max() == adata[:, "CD3E"].X.max()
    assert ax.get_title() == "CD3E" and ax.title.get_fontstyle() == "italic"
    assert (tmp_path / "f.pdf").stat().st_size
    assert np.array_equal(cs.pl.feature(adata, "CD3E", layer="counts").collections[0].get_array(), values)
    ax = cs.pl.feature(adata, "n_genes", label="Genes detected", vmax=500)
    assert ax.get_title() == "Genes detected" and ax.title.get_fontstyle() == "normal"
    assert ax.collections[0].colorbar.extend == "max"
    adata.X[:, 1] = 0
    norm = cs.pl.feature(adata, "MS4A1").collections[0].norm
    assert norm.vmin == 0 and norm(0) == 0
    plt.close("all")


def test_volcano_counts_thresholds_and_marks_zero_p():
    table = pd.DataFrame({"lfc": [3, -2, .5, 4, -.2], "padj": [1e-10, 1e-3, 1e-8, 0, .5]},
                         index=["A", "B", "C", "D", "E"])
    ax = cs.pl.volcano(table, "lfc", "padj", label=["A"])
    labels = [t.get_text() for t in ax.get_legend().get_texts()]
    assert labels == ["Up (2)", "Down (1)", "Not significant", "adjusted P = 0"]
    triangle = [c for c in ax.collections if len(c.get_offsets()) and c.get_offsets()[0][0] == 4][0]
    assert triangle.get_offsets()[0][1] == 10
    assert [t.get_text() for t in ax.texts if t.get_text()] == ["A"]
    with pytest.raises(ValueError):
        cs.pl.volcano(table.assign(padj=[1.2, 0, 0, 0, 0]), "lfc", "padj")
    plt.close("all")


def test_proportions_sum_to_100_with_counts_and_stack_ordered_legend():
    cells = pd.DataFrame({"sample": ["S2"] * 3 + ["S1"] * 5, "type": list("ABBAAABC")})
    ax = cs.pl.proportions(cells, "sample", "type")
    assert [t.get_text() for t in ax.get_xticklabels()] == ["S1", "S2"]
    heights = np.array([[bar.get_height() for bar in container] for container in ax.containers])
    assert np.allclose(heights.sum(axis=0), 100) and np.allclose(heights[:, 0], [60, 20, 20])
    assert [t.get_text() for t in ax.texts] == ["5", "3"]
    assert [t.get_text() for t in ax.get_legend().get_texts()] == ["C", "B", "A"]
    with pytest.raises(ValueError, match="missing"):
        cs.pl.proportions(cells.assign(type=[None] + list("BBAAABC")), "sample", "type")
    plt.close("all")
