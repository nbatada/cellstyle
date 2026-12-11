import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import to_rgba

from cellstyle.plots import quantitative_scatter, replicate_distribution
from cellstyle.theme import theme_context


def test_manuscript_roles_and_context_restoration():
    keys = ("axes.labelsize", "xtick.labelsize", "legend.fontsize", "legend.title_fontsize", "axes.titlesize", "axes.linewidth", "xtick.major.width", "axes.grid")
    before = {key: mpl.rcParams[key] for key in keys}
    with theme_context("manuscript"):
        assert mpl.rcParams["axes.labelsize"] == 10
        assert mpl.rcParams["xtick.labelsize"] == 9
        assert mpl.rcParams["legend.fontsize"] == 8.5
        assert mpl.rcParams["legend.title_fontsize"] == 8.5
        assert mpl.rcParams["axes.titlesize"] == 11
        assert mpl.rcParams["axes.linewidth"] == .8
        assert mpl.rcParams["xtick.major.width"] == .8
        assert mpl.rcParams["axes.grid"] is False
    assert {key: mpl.rcParams[key] for key in keys} == before


def test_sparse_scatter_defaults_and_overrides():
    with mpl.rc_context({"scatter.marker": "."}):
        ax = quantitative_scatter([1, 2], [2, 3])
    dots = ax.collections[0]
    assert np.ptp(dots.get_paths()[0].vertices[:, 0]) == 1
    assert dots.get_sizes()[0] == 20
    assert dots.get_facecolors()[0, 3] == 1
    assert dots.get_linewidths()[0] == .35
    assert tuple(dots.get_edgecolors()[0]) == to_rgba("#000000")
    plt.close(ax.figure)
    ax = quantitative_scatter([1], [2], color="red", alpha=.3, size=42)
    dots = ax.collections[0]
    assert dots.get_sizes()[0] == 42
    assert dots.get_facecolors()[0, 3] == .3
    plt.close(ax.figure)


def test_replicate_points_opaque_and_data_preserved():
    data = pd.DataFrame({"group": ["A", "A", "B"], "value": [1, 2, 3]})
    ax = replicate_distribution(data, "group", "value")
    assert len(ax.collections[0].get_offsets()) == 2
    assert ax.collections[0].get_facecolors()[0, 3] == 1
    assert data["value"].tolist() == [1, 2, 3]
    plt.close(ax.figure)
    ax = replicate_distribution(data, "group", "value", alpha=.4)
    assert ax.collections[0].get_facecolors()[0, 3] == .4
    plt.close(ax.figure)


def test_switching_mode_drops_previous_mode_settings():
    from cellstyle.theme import _active_mode, set_theme
    token = _active_mode.set(None)
    with mpl.rc_context():
        set_theme("manuscript")
        set_theme("explore")
        assert mpl.rcParams["axes.spines.top"] and mpl.rcParams["pdf.fonttype"] == 3
    _active_mode.reset(token)


def test_style_plot_caps_text_without_enlarging_guides():
    from cellstyle import style_plot
    fig, ax = plt.subplots()
    ax.set_title("Guide", fontsize=6)
    ax.set_xlabel("Dose", fontsize=14)
    style_plot(ax)
    assert ax.title.get_fontsize() == 6 and ax.xaxis.label.get_fontsize() == 10
    plt.close(fig)


def test_mplstyle_matches_manuscript_mode():
    import matplotlib.pyplot as plt
    from cellstyle.theme import MODES
    with plt.style.context("cellstyle.manuscript"):
        for key, value in MODES["manuscript"].items():
            if key != "font.sans-serif":
                assert mpl.rcParams[key] == value, key
