import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest

from cellstyle.matrices import heatmap


@pytest.fixture
def summaries():
    means = pd.DataFrame([[0., 2.], [np.nan, 1.]], index=["B", "A"], columns=["G2", "G1"])
    fractions = pd.DataFrame([[0., .5], [.25, np.nan]], index=["B", "A"], columns=["G2", "G1"])
    return means, fractions


def test_heatmap_keeps_zero_missing_and_uses_explicit_scale(summaries):
    means, _ = summaries
    ax = heatmap(means, scale_label="Mean log1p expression", row_order=["A", "B"],
                 column_order=["G1", "G2"])
    try:
        image = ax.images[0]
        rendered = image.get_array()
        assert np.ma.is_masked(rendered[0, 1])  # A/G2 is unavailable; B/G2 remains finite zero
        assert image.cmap.name == "Blues"
        assert [tick.get_text() for tick in ax.get_yticklabels()] == ["A", "B"]
    finally:
        plt.close(ax.figure)


def test_heatmap_scale_label_is_optional(summaries):
    means, _ = summaries
    ax = heatmap(means)
    assert ax.child_axes[0].get_title(loc="left") == "Value"
    plt.close(ax.figure)


def test_heatmap_constant_marker_midpoint_clipping_and_one_call_pdf(tmp_path):
    constant = pd.DataFrame([[0., 0.], [0., 0.]], index=["A", "B"], columns=["G1", "G2"])
    ax = heatmap(constant, scale_label="Mean log1p expression")
    try:
        assert ax.images[0].cmap.name == "Blues"
        assert ax.images[0].norm.vmin == 0 and ax.images[0].norm.vmax == 1
    finally:
        plt.close(ax.figure)
    signed = pd.DataFrame([[-2., 1.]], index=["A"], columns=["G1", "G2"])
    ax = heatmap(signed, scale="marker", scale_label="Centered marker score")
    try:
        assert ax.images[0].norm.vmin == -2 and ax.images[0].norm.vmax == 2
        assert ax.images[0].cmap.name == "cellstyle_marker"
    finally:
        plt.close(ax.figure)
    small = pd.DataFrame([[-.2, .1]], index=["A"], columns=["G1", "G2"])
    ax = heatmap(small, scale="marker", scale_label="Centered marker score")
    try:
        assert ax.images[0].norm.vmin == -.2 and ax.images[0].norm.vmax == .2
    finally:
        plt.close(ax.figure)
    positive = pd.DataFrame([[1., 2.]], index=["A"], columns=["G1", "G2"])
    ax = heatmap(positive, scale_label="Mean log1p expression")
    try:
        assert ax.images[0].norm.vmin == 0
    finally:
        plt.close(ax.figure)
    with pytest.raises(ValueError, match="midpoint"):
        heatmap(signed, scale="marker", scale_label="x", vmin=-1, vmax=2)
    with pytest.warns(UserWarning, match="clip"):
        plt.close(heatmap(pd.DataFrame([[1., 2.]], index=["A"], columns=["G1", "G2"]), scale_label="x", vmin=0, vmax=1).figure)
    with pytest.raises(ValueError, match="infinite"):
        heatmap(pd.DataFrame([[np.inf, 1.]], index=["A"], columns=["G1", "G2"]), scale_label="x")
    output = tmp_path / "matrix.pdf"
    ax = heatmap(pd.DataFrame([[1., 2.]], index=["A"], columns=["G1", "G2"]),
                 scale_label="Mean log1p expression", output=output)
    try:
        assert output.exists() and not (tmp_path / "matrix.pdf.cellstyle.json").exists()
    finally:
        plt.close(ax.figure)


@pytest.mark.parametrize("labels", [["", "B"], ["A", None]])
def test_tables_reject_visually_ambiguous_labels(labels):
    matrix = pd.DataFrame([[1., 2.], [3., 4.]], index=labels, columns=["G1", "G2"])
    with pytest.raises(ValueError, match="labels"):
        heatmap(matrix, scale_label="x")


def test_heatmap_rejects_all_missing_matrix():
    with pytest.raises(ValueError, match="at least one finite"):
        heatmap(pd.DataFrame([[np.nan]], index=["A"], columns=["G1"]), scale_label="x")

