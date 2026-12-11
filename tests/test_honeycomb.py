import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest

import cellstyle as cs
from cellstyle.honeycomb import _lattice, _pack


def test_lattice_fills_rings_and_packing_never_overlaps():
    points = _lattice(7)
    assert np.allclose(np.sort(np.hypot(*points.T)), [0] + [1] * 6) and np.all(np.diff(points[:, 0]) >= 0)
    radii = np.array([5, 3, 3, 2, 1, 1, .5])
    centres = _pack(radii)
    assert np.allclose(centres[0], 0)
    gaps = np.hypot(*(centres[:, None] - centres).transpose(2, 0, 1)) - radii[:, None] - radii
    assert gaps[~np.eye(7, dtype=bool)].min() > -1e-6


def test_honeycomb_balances_depth_and_keeps_colour_blocks():
    cells = pd.DataFrame({"type": ["A"] * 30 + ["B"] * 12 + ["C"], "arm": ["ctrl"] * 20 + ["stim"] * 10 + ["ctrl"] * 6 + ["stim"] * 6 + ["ctrl"]})
    ax = cs.pl.honeycomb(cells, "type", "arm")
    dots = ax.collections[0]
    assert len(dots.get_offsets()) == 12 + 10 + 4 + 6
    assert [t.get_text() for t in ax.get_legend().get_texts()] == ["ctrl (27)", "stim (16)"]
    colours = [tuple(c) for c in dots.get_facecolor()[:22]]
    assert colours[:12].count(colours[0]) == 12 and len(set(colours[12:])) == 1 and colours[12] != colours[0]
    assert {t.get_text() for t in ax.texts} >= {"A", "B", "1 smaller groups not shown"}
    assert "Scaled to 16 cells each" in cs.caption(ax.figure) and "descriptive only" in cs.caption(ax.figure)
    drawn = cs.pl.honeycomb(cells, "type", "arm", balance="downsample", min_size=1).collections[0].get_offsets()
    assert len(drawn) == 32 and np.array_equal(drawn, cs.pl.honeycomb(cells, "type", "arm", balance="downsample", min_size=1).collections[0].get_offsets())
    assert len(cs.pl.honeycomb(cells, "type", "arm", balance=None, per=2, label=0).collections[0].get_offsets()) == 21
    filtered = cells.astype({"arm": pd.CategoricalDtype(["ctrl", "stim", "unused"])})
    assert len(cs.pl.honeycomb(filtered, "type", "arm").collections[0].get_offsets()) == 32
    with pytest.raises(ValueError, match="min_size"):
        cs.pl.honeycomb(cells, "type", "arm", min_size=100)
    with pytest.raises(ValueError, match="missing"):
        cs.pl.honeycomb(cells.assign(arm=None), "type", "arm")
    plt.close("all")


def test_honeycomb_numeric_colour_and_dots_per_cells():
    rng = np.random.default_rng(0)
    cells = pd.DataFrame({"type": rng.choice(list("ABCD"), 12000), "score": rng.normal(size=12000)})
    ax = cs.pl.honeycomb(cells, "type", "score", label=["A"])
    values = ax.collections[0].get_array()
    assert abs(len(values) - 2400) <= 4 and ax.collections[0].colorbar is not None
    assert "1 dot = 5 cells" in [t.get_text() for t in ax.texts] and "A" in [t.get_text() for t in ax.texts]
    assert cs.check(ax.figure)["status"] == "PASS"
    plt.close("all")


def test_honeycomb_options_replicates_arrangement_outline_facets_marks():
    cells = pd.DataFrame({"clone": list("AAAAAAAABBBBBBCCCCDD"), "arm": list("xxxxxxyyyyyyxxyyxyxy"),
                          "donor": list("pqpqpqpqpqpqpqpqpqpq"), "time": ["d0", "d7"] * 10,
                          "cdr3": list("aaaaaaaabbbbbbccccdd"), "solo": [True] + [False] * 19})
    ax = cs.pl.honeycomb(cells, "clone", "arm", replicate="donor", outline="solo", balance=None, label_by="cdr3", mark={"Known": ["B"]})
    assert [t.get_text() for t in ax.get_legend().get_texts()] == ["x (10)", "y (10)", "p", "q", "Solo", "Known"]
    dots = ax.collections[0]
    assert len({tuple(c) for c in dots.get_facecolor()}) == 4 and sorted(dots.get_linewidths())[-2:] == [0, .4]
    assert {"a", "b"} <= {t.get_text() for t in ax.texts} and len(ax.patches) == 1
    assert "Shades within a colour: Donor p, q" in cs.caption(ax.figure)
    by = cs.pl.honeycomb(cells, "clone", "arm", arrange="bias", label=0, balance=None).collections[0].get_offsets()
    assert by[:8, 0].mean() < by[14:20, 0].mean()
    with pytest.raises(ValueError, match="two colour"):
        cs.pl.honeycomb(cells.assign(arm=list("xyz" * 6 + "xy")), "clone", "arm", arrange="bias")
    assert cs.pl.honeycomb(cells, "clone", "arm", arrange={"A": "one", "B": "two"}, label=0)
    axes = cs.pl.honeycomb(cells, "clone", "arm", facet="time", label=0)
    assert [a.get_title() for a in axes] == ["d0", "d7"]
    assert np.allclose(axes[0].collections[0].get_offsets()[:1], axes[1].collections[0].get_offsets()[:1], atol=3)
    plt.close("all")


def test_honeycomb_numeric_outline_and_empty_facet():
    cells = pd.DataFrame({"g": ["A", "A"] + ["B"] * 100 + ["C"] * 2, "v": [0, 10] + [1] * 102, "o": [True, False] + [False] * 102,
                          "t": ["x", "x"] + ["x"] * 100 + ["y"] * 2})
    ax = cs.pl.honeycomb(cells.iloc[:2], "g", "v", outline="o", min_size=1)
    dots = ax.collections[0]
    assert list(dots.get_array()[np.asarray(dots.get_linewidths()) > 0]) == [0]
    axes = cs.pl.honeycomb(cells, "g", "t", facet="t", balance=None, top=1, label=0)
    assert len(axes[1].collections[0].get_offsets()) == 0
    plt.close("all")


def test_honeycomb_numeric_facets_are_not_balanced():
    cells = pd.DataFrame({"g": ["A"] * 110, "v": np.arange(110.), "t": ["x"] * 100 + ["y"] * 10})
    axes = cs.pl.honeycomb(cells, "g", "v", facet="t", label=0)
    assert [len(ax.collections[0].get_offsets()) for ax in axes] == [100, 10]
    plt.close("all")


def test_honeycomb_drops_unused_facet_categories():
    cells = pd.DataFrame({"g": ["A"] * 6, "arm": list("xxyyxy"), "t": pd.Categorical(["d7"] * 6, ["d0", "d7"])})
    assert [ax.get_title() for ax in cs.pl.honeycomb(cells, "g", "arm", facet="t", label=0)] == ["d7"]
    plt.close("all")


def test_honeycomb_needs_one_axis_per_facet():
    cells = pd.DataFrame({"g": ["A"] * 4, "arm": list("xyxy"), "t": list("aabb")})
    with pytest.raises(ValueError, match="2 panels"):
        cs.pl.honeycomb(cells, "g", "arm", facet="t", ax=plt.subplots()[1])
    plt.close("all")
