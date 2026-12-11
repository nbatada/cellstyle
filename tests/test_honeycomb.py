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
