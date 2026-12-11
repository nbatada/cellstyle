import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt

from cellstyle.annotations import (
    ComparisonResult,
    add_comparisons,
)


def test_comparison_result_prefers_adjusted_p():

    result = ComparisonResult(
        group_a="A",
        group_b="B",
        p=0.01,
        p_adjusted=0.03,
    )

    assert result.display_p() == 0.03


def test_add_comparison_from_dataclass():

    fig, ax = plt.subplots()

    ax.scatter(
        [0, 0, 1, 1],
        [1, 2, 2, 3],
    )

    ax.set_xticks(
        [0, 1],
        ["A", "B"],
    )

    add_comparisons(
        ax,
        [
            ComparisonResult(
                group_a="A",
                group_b="B",
                p=0.016,
                test="Wilcoxon rank-sum",
                observation_unit="patient",
            )
        ],
    )

    assert len(ax.texts) == 1
    assert ax.texts[0].get_text() == "P = 0.016"

    plt.close(fig)


def test_add_multiple_comparisons_stacks():

    fig, ax = plt.subplots()

    ax.set_xticks(
        [0, 1, 2],
        ["A", "B", "C"],
    )

    add_comparisons(
        ax,
        [
            {
                "group_a": "A",
                "group_b": "B",
                "p": 0.031,
            },
            {
                "group_a": "A",
                "group_b": "C",
                "p": 0.004,
            },
        ],
    )

    assert len(ax.texts) == 2

    plt.close(fig)


def test_invalid_probability_never_leaves_a_partial_annotation():
    import pytest
    fig, ax = plt.subplots()
    ax.set_xticks([0, 1], ["A", "B"])
    for p in (-.1, 1.1, float("nan"), float("inf")):
        with pytest.raises(ValueError, match="Probabilities"):
            add_comparisons(ax, [ComparisonResult("A", "B", p=0), ComparisonResult("A", "B", p_adjusted=p)])
        assert len(ax.lines) == len(ax.texts) == 0
    plt.close(fig)


def test_p_label_never_rounds_across_005():
    from cellstyle.annotations.comparison import _format_p
    assert [_format_p(p) for p in (0.0496, 0.051, 0.0012, 0.0004)] == [
        "P = 0.0496", "P = 0.051", "P = 0.0012", "P < 0.001"]
