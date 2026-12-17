import cellstyle as cs
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import PathCollection
import numpy as np
import pandas as pd
import pytest

from cellstyle import pl, shapes


@pytest.mark.parametrize("plot", [shapes.boxplot, shapes.violin])
def test_grouped_shapes_keep_every_observation_and_align(plot):
    data = pd.DataFrame({"site": ["A"] * 4 + ["B"] * 4,
                         "group": ["U", "U", "V", "V"] * 2, "value": range(8)})
    ax = plot(data, "site", "value", hue="group")
    ax.figure.canvas.draw()
    points = np.vstack([item.get_offsets() for item in ax.collections
                        if isinstance(item, PathCollection) and len(item.get_offsets())])
    np.testing.assert_array_equal(np.sort(points[:, 1]), data.value)
    np.testing.assert_allclose(points[:, 0], np.repeat([-.2, .2, .8, 1.2], 2), atol=.01)
    assert [s.get_text() for s in ax.get_legend().get_texts()] == ["U", "V"]
    assert ax.get_legend().get_bbox_to_anchor()._bbox.x0 > 1
    plt.close(ax.figure)


def test_shape_geometry_matches_r_reference_widths_and_light_outlines():
    data = pd.DataFrame({"group": ["A"] * 4 + ["B"] * 4, "value": range(8)})
    ax = shapes.boxplot(data, "group", "value")
    # Seaborn box paths are retained in data coordinates before the axes transform.
    assert np.isclose(np.ptp(ax.patches[0].get_path().vertices[:, 0]), .6)
    assert np.isclose(ax.patches[0].get_facecolor()[-1], .25)
    assert np.isclose(ax.patches[0].get_edgecolor()[-1], 1)
    plt.close(ax.figure)
    ax = shapes.violin(data, "group", "value")
    body = next(item for item in ax.collections if hasattr(item, "get_facecolor") and len(item.get_facecolor()))
    assert np.isclose(body.get_facecolor()[0, -1], .25)
    assert np.isclose(body.get_linewidths()[0], .4)
    assert np.isclose(body.get_edgecolor()[0, -1], 1)
    plt.close(ax.figure)


@pytest.mark.parametrize("values", [[1.3, 2.9, 8.8], [.013, .019, .027], [3., 3., 3.]])
def test_distribution_defaults_use_readable_low_count_data_derived_ticks(values):
    data = pd.DataFrame({"group": ["A"] * len(values), "value": values})
    ax = shapes.boxplot(data, "group", "value")
    ax.figure.canvas.draw()
    labels = [tick.get_text() for tick in ax.get_yticklabels() if tick.get_text()]
    assert 2 <= len(labels) <= 4
    plt.close(ax.figure)


@pytest.mark.parametrize("plot", [shapes.violin, shapes.boxplot])
def test_singleton_and_missing(plot):
    data = pd.DataFrame({"type": ["A"], "score": [3.]})
    ax = plot(data, "type", "score")
    assert any(isinstance(a, PathCollection) and 3. in a.get_offsets()[:,1] for a in ax.collections)
    plt.close(ax.figure)
    with pytest.raises(ValueError, match="finite"):
        plot(data.assign(score=np.nan), "type", "score")


def test_forest_uses_supplied_bounds_order_and_reference():
    d = pd.DataFrame({"contrast": ["B","A"], "ratio": [2.,1.], "lo": [1.2,.8], "hi": [3.,1.4]})
    ax = pl.forest(d, "contrast", "ratio", "lo", "hi", interval_label="95% CI",
                   reference=1, log_scale=True)
    np.testing.assert_allclose(ax.collections[0].get_segments(),
                               [[[1.2,0],[3.,0]], [[.8,1],[1.4,1]]])
    assert ax.get_xscale() == "log" and [t.get_text() for t in ax.get_yticklabels()] == ["B","A"]
    ax.figure.canvas.draw()
    assert all("×" not in tick.get_text() and "^" not in tick.get_text() and "$" not in tick.get_text()
               for tick in ax.get_xticklabels(minor=False) + ax.get_xticklabels(minor=True) if tick.get_text())
    plt.close(ax.figure)
    with pytest.raises(ValueError, match="positive"):
        pl.forest(d.assign(lo=0), "contrast","ratio","lo","hi",interval_label="95% CI",log_scale=True)


def test_forest_colours_by_hue_writes_notes_and_sizes_minor_labels_alike():
    d = pd.DataFrame({"state": ["A", "B"], "or": [.5, 1.8], "lo": [.35, 1.2], "hi": [.7, 2.6], "q": ["***", "**"]})
    fig, ax = cs.figure("nature-single", height_mm=40)
    pl.forest(d, "state", "or", "lo", "hi", interval_label="95% CI", reference=1, log_scale=True,
              hue="state", note="q", ax=ax)
    cs.style_plot(fig)
    colours = [tuple(c) for c in ax.collections[-1].get_facecolors()]
    assert len(set(colours)) == 2
    assert [t.get_text() for t in ax.texts if t.get_text() in ("***", "**")] == ["***", "**"]
    sizes = {t.get_fontsize() for t in ax.get_xticklabels(which="both") if t.get_text()}
    assert len(sizes) == 1
    plt.close(fig)


def test_forest_preserves_explicit_caller_y_axis():
    d = pd.DataFrame({"contrast": ["B", "A"], "ratio": [2., 1.], "lo": [1.2, .8], "hi": [3., 1.4]})
    fig, ax = plt.subplots()
    ax.set(yticks=(-1, 3), yticklabels=("Caller low", "Caller high"), ylim=(-2, 4),
           xlabel="Caller x label")
    pl.forest(d, "contrast", "ratio", "lo", "hi", interval_label="95% CI", ax=ax)
    assert [tick.get_text() for tick in ax.get_yticklabels()] == ["Caller low", "Caller high"]
    assert ax.get_ylim() == (-2, 4)
    assert ax.get_xlabel() == "Caller x label"
    plt.close(fig)


def test_forest_uses_displayed_rows_and_boxplot_preserves_prior_patch():
    from matplotlib.patches import Rectangle
    fig, ax = plt.subplots()
    ax.set_yticks([0,1], ["B","A"])
    d = pd.DataFrame({"id":["A","B"],"value":[1.,4.],"lo":[.9,3.],"hi":[1.5,5.]})
    pl.forest(d,"id","value","lo","hi",interval_label="95% CI",ax=ax)
    np.testing.assert_allclose(ax.collections[-1].get_offsets(), [[1,1],[4,0]])
    plt.close(fig)
    fig,ax = plt.subplots()
    patch = Rectangle((0,0), 1, 1, facecolor=(1,0,0,.85))
    ax.add_patch(patch)
    shapes.boxplot(d,"id","value",ax=ax)
    assert patch.get_facecolor()[-1] == .85
    plt.close(fig)
