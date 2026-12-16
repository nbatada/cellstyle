"""Statistics drawn on the plot: group comparisons, fits, and the legend sentence that reports them.

Defaults follow the Nature reporting summary (nature.com/documents/nr-reporting-summary-flat.pdf):
two-sided tests, exact P, exact n, and adjustment for every comparison drawn.
"""
import warnings
from itertools import combinations

import numpy as np
import pandas as pd
from scipy import optimize, stats as st

TESTS = {"welch": ("Welch's t-test", lambda a, b: st.ttest_ind(a, b, equal_var=False)),
         "mann-whitney": ("Mann-Whitney U test", lambda a, b: st.mannwhitneyu(a, b, alternative="two-sided")),
         "paired-t": ("paired t-test", st.ttest_rel),
         "wilcoxon": ("Wilcoxon signed-rank test", st.wilcoxon)}
# Above this many observations per group the rows are almost never independent replicates (cells, pixels, reads).
MAX_REPLICATES = 100


def format_p(p):
    """Exact P: 'P = 0.012', or 'P = 3 × 10⁻⁵' below 0.001."""
    if p >= .001:
        digits = 2
        while (float(f"{p:.{digits}g}") < .05) != (p < .05):
            digits += 1
        return f"P = {p:.{digits}g}"
    if p == 0:
        return "P < 10$^{-300}$"
    mantissa, exponent = f"{p:.0e}".split("e")
    return f"P = {mantissa} × 10$^{{{int(exponent)}}}$"


def holm(p):
    """Holm step-down adjusted P values."""
    p = np.asarray(p, dtype=float)
    order = np.argsort(p)
    adjusted = np.empty(len(p))
    adjusted[order] = np.minimum(1, np.maximum.accumulate((len(p) - np.arange(len(p))) * p[order]))
    return adjusted


def _roles(ax):
    from .figure import _spec
    return getattr(ax.figure, "_cellstyle_roles", _spec((90, 60), None)[2])


def _listed(values):
    values = [str(value) for value in values]
    return values[0] if len(values) == 1 else ", ".join(values[:-1]) + " and " + values[-1]


def _per_row(data, unit):
    """unit="row" always means every row is one replicate; a column named "row" would make it ambiguous."""
    if unit == "row" and "row" in data.columns:
        raise ValueError('unit="row" means every row is an independent replicate, but the data also has a column '
                         'named "row". Rename that column to use it as the replicate, or drop it.')
    return unit == "row"


def compare(ax, data, x, y, *, pairs=True, unit=None, pair=None, test=None):
    """Test groups of x on ax and draw brackets with exact adjusted P, and n under each group.

    pairs: True (every pair; above four pairs, each group against the first), a reference level, or a
    list of (a, b). unit: the column naming the independent replicate (donor, mouse, culture); the test
    then uses one mean per unit; unit="row" states that every row is one (refused when a "row" column exists). pair: the column matching
    observations across groups (paired test). Without unit or pair nothing is tested: cellstyle cannot tell
    cells from donors. Naming the unit does not make a test right for the design (nested or repeated
    measures, very few replicates: with 3 against 3 an exact Mann-Whitney P cannot fall below 0.1).
    test: "welch" (default), "mann-whitney", "paired-t" (default with pair) or "wilcoxon"; always two-sided,
    Holm-adjusted over the brackets drawn, on log values when the axis is logarithmic.
    Returns the table of results, also kept as ax.cellstyle_stats; cs.caption(fig) writes the legend sentence.
    """
    if unit is None and pair is None:
        warnings.warn(f"No P values drawn: the independent replicate of {x} is not stated. Pass unit= (the donor, mouse "
                      'or culture column; unit="row" when every row is one) or pair= for matched samples. Cells, wells '
                      "or spots of one donor are not independent, and cellstyle cannot tell from the data.",
                      UserWarning, stacklevel=2)
        return None
    per_row = _per_row(data, unit)
    # Matching is judged on the groups being compared: donors shared by other groups do not pair these.
    asked = data[data[x].isin({level for ab in pairs for level in ab})] if isinstance(pairs, list) else data
    shared = pair is None and not per_row and (asked.dropna(subset=[y]).groupby(unit, observed=True)[x].nunique() > 1).any()
    if pair is None and shared and test in (None, "paired-t", "wilcoxon"):
        # The same donor in several groups (blood and lung of each patient): the groups are matched, not independent.
        pair = unit
        if test is None:
            warnings.warn(f"The same {unit} appears in several groups of {x}: tested as paired (one mean per {unit} "
                          "and group). Pass test= to choose the paired test.", UserWarning, stacklevel=2)
    elif pair is None and shared:
        warnings.warn(f"The same {unit} appears in several groups of {x}, but test={test!r} treats the groups as "
                      "independent; a paired test (pair=) fits matched samples.", UserWarning, stacklevel=2)
    test = test or ("paired-t" if pair is not None else "welch")
    if test not in TESTS or (pair is None) != (test in ("welch", "mann-whitney")):
        raise ValueError(f"test must be one of {list(TESTS)}, and paired tests need pair=")
    by = pair if pair is not None else None if per_row else unit
    if pair is not None and unit is not None and not per_row and data[unit].nunique() < data[pair].nunique():
        by = unit  # matched measurements nested in fewer independent units: pair the unit means
    data = data.dropna(subset=[y])
    if by is not None:
        data = data.groupby([x, by], observed=True)[y].mean().reset_index()
    shown = getattr(ax.xaxis, "_cellstyle_shown", {})
    positions = {shown.get(tick.get_text(), tick.get_text()): position
                 for tick, position in zip(ax.get_xticklabels(), ax.get_xticks()) if tick.get_text()}
    known = set(map(str, pd.unique(data[x])))
    positions = {text if text in known else text.split("\n")[0]: position for text, position in positions.items()}
    levels = [level for level in pd.unique(data[x]) if str(level) in positions]
    levels.sort(key=lambda level: positions[str(level)])
    if len(levels) < 2:
        raise ValueError("compare needs at least two groups of x on the x axis of ax")
    values = {level: data.loc[data[x] == level].set_index(by)[y] if pair is not None else data.loc[data[x] == level, y]
              for level in levels}
    counts = {level: len(values[level]) for level in levels}
    if by is None and max(counts.values()) > MAX_REPLICATES:
        warnings.warn(f"No P values drawn: groups of {x} have up to {max(counts.values()):,} observations, which are "
                      'rarely independent replicates, although unit="row" says each row is one. Pass unit= (the donor, '
                      "mouse or culture column) to test one mean per replicate.", UserWarning, stacklevel=2)
        return None
    if pairs is True:
        pairs = list(combinations(levels, 2))
        if len(pairs) > 4:
            pairs = [(levels[0], level) for level in levels[1:]]
    elif not isinstance(pairs, list):
        if pairs not in levels:
            raise ValueError(f"reference level {pairs!r} is not a group of {x}")
        pairs = [(pairs, level) for level in levels if level != pairs]
    if ax.yaxis.get_inverted():
        raise ValueError("compare draws brackets above the data; it needs an upright y axis")
    log = ax.get_yscale() == "log"
    rows = []
    for a, b in pairs:
        if a not in values or b not in values:
            raise ValueError(f"comparison {(a, b)} names a group that is not on the axis")
        first, second = values[a], values[b]
        if pair is not None:
            first, second = first.align(second, join="inner")
        if min(len(first), len(second)) < 3:
            warnings.warn(f"{a} vs {b} not tested: fewer than three {'pairs' if pair is not None else 'replicates'}.",
                          UserWarning, stacklevel=2)
            continue
        first, second = (np.log10(v) if log else np.asarray(v, dtype=float) for v in (first, second))
        try:
            result = TESTS[test][1](first, second)
        except ValueError:
            result = None
        if result is None or not np.isfinite(result.pvalue):
            warnings.warn(f"{a} vs {b} not tested: the values do not vary, so the test is undefined.", UserWarning, stacklevel=2)
            continue
        rows.append({"group_a": a, "group_b": b, "n_a": len(first), "n_b": len(second), "test": TESTS[test][0],
                     "statistic": float(result.statistic), "p": float(result.pvalue)})
    table = pd.DataFrame(rows, columns=["group_a", "group_b", "n_a", "n_b", "test", "statistic", "p"])
    table["p_adjusted"] = holm(table["p"]) if len(table) else []
    roles = _roles(ax)
    forward, inverse = (np.log10, lambda v: 10 ** v) if log else (lambda v: v, lambda v: v)
    low, high = forward(np.asarray(ax.get_ylim(), dtype=float))
    # Tiers are a text line apart on the page: the axis grows by the stack, so solve for the step in data units.
    line = .8 * roles["annotation"] / (72 * .55 * ax.figure.get_figheight())
    step = max(.045, line / max(.4, 1 - 1.6 * len(table) * line)) * (high - low)
    tops = {level: forward(float(np.max(values[level]))) for level in levels}
    # Narrow brackets first, each just above everything it spans.
    for row in table.assign(span=[abs(positions[str(a)] - positions[str(b)]) for a, b in zip(table.group_a, table.group_b)]
                            ).sort_values("span", kind="stable").itertuples():
        left, right = sorted((positions[str(row.group_a)], positions[str(row.group_b)]))
        spanned = [level for level in levels if left <= positions[str(level)] <= right]
        height = max(tops[level] for level in spanned) + step
        inset = .04 if right - left > 1 else .12
        ax.plot([left + inset, right - inset], inverse(np.array([height, height])), color="#000000",
                linewidth=.5 * roles["scale"], solid_capstyle="butt", clip_on=False, zorder=20)
        ax.text((left + right) / 2, inverse(height + .25 * step), format_p(row.p_adjusted), ha="center", va="bottom",
                fontsize=roles["annotation"], color="#000000")._cellstyle_final = True
        for level in spanned:
            tops[level] = height + 1.6 * step
    if len(table):
        ax.set_ylim(top=inverse(max(high, max(tops.values()) + .5 * step)))
        # The axis line ends at the last tick, so the brackets sit in clear space above the measured range.
        ticks = [tick for tick in ax.get_yticks() if tick <= inverse(high)]
        ax.set_yticks(ticks)
        ax.spines["left"].set_bounds(ax.get_ylim()[0], max(ticks, default=inverse(high)))
    ax.set_xticks([positions[str(level)] for level in levels],
                  [f"{level}\nn = {counts[level]}" for level in levels])
    # The group behind each annotated tick stays machine-readable (cs.check, colour theme, later compare calls).
    ax.xaxis._cellstyle_shown = {**shown, **{f"{level}\nn = {counts[level]}": str(level) for level in levels}}
    replicate = by if by is not None else None
    parts = [f"Two-sided {TESTS[test][0]}" + (" on log values" if log else "")
             + (f" with Holm adjustment for {len(table)} comparisons" if len(table) > 1 else "")] if len(table) else []
    parts.append(f"n = {_listed(counts.values())}" + (f" ({replicate}; tested on the mean of each)" if unit is not None and not per_row
                                                      else " (rows, stated as independent replicates)" if per_row and pair is None else f" ({replicate})" if replicate is not None else "")
                 + f" for {_listed(levels)}")
    if pair is not None and any(row.n_a < counts[row.group_a] or row.n_a < counts[row.group_b] for row in table.itertuples()):
        # Unmatched replicates are drawn but not tested: say how many pairs each test used.
        parts.append("complete pairs tested: " + _listed(f"{row.n_a} for {row.group_a} vs {row.group_b}" for row in table.itertuples()))
    ax.cellstyle_stats = table
    ax._cellstyle_methods = [*getattr(ax, "_cellstyle_methods", []), "; ".join(parts) + "."]
    return table


def _corner(ax, x, y, taken=()):
    """The axes corner with the fewest points, as (x, y, ha, va) in axes fractions."""
    points = ax.transAxes.inverted().transform(ax.transData.transform(np.column_stack([x, y])))
    corners = {(.03, .97, "left", "top"): (points[:, 0] < .45) & (points[:, 1] > .7),
               (.97, .03, "right", "bottom"): (points[:, 0] > .55) & (points[:, 1] < .3),
               (.97, .97, "right", "top"): (points[:, 0] > .55) & (points[:, 1] > .7),
               (.03, .03, "left", "bottom"): (points[:, 0] < .45) & (points[:, 1] < .3)}
    return min((corner for corner in corners if corner not in taken), key=lambda corner: corners[corner].sum())


def _note(ax, x, y, text, methods, table):
    roles = _roles(ax)
    ax._cellstyle_corners = [*getattr(ax, "_cellstyle_corners", []), _corner(ax, x, y, getattr(ax, "_cellstyle_corners", ()))]
    px, py, ha, va = ax._cellstyle_corners[-1]
    ax.text(px, py, text, transform=ax.transAxes, ha=ha, va=va, fontsize=roles["annotation"], color="#000000",
            linespacing=1.3)
    ax.texts[-1]._cellstyle_points, ax.texts[-1]._cellstyle_final = np.column_stack([x, y]), True
    # A fit and a correlation on one axis keep both rows.
    ax.cellstyle_stats = pd.concat([getattr(ax, "_cellstyle_note", None), table], ignore_index=True)
    ax._cellstyle_note = ax.cellstyle_stats
    ax._cellstyle_methods = [*getattr(ax, "_cellstyle_methods", []), methods]
    return table


def fit(ax, x, y, kind="linear"):
    """Draw a fit of y on x with its 95% confidence band and report it in the emptiest corner.

    "linear": least squares; R², the P of the slope and n on the plot, slope with its interval in the caption.
    "dose-response": four-parameter logistic on a log x axis; EC50 with its 95% interval (R² is not meaningful there).
    On logarithmic axes the fit uses log values.
    """
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    n = len(x)
    roles = _roles(ax)
    line = dict(color="#000000", linewidth=1 * roles["scale"], zorder=5)
    if kind == "dose-response":
        if (x <= 0).any():
            raise ValueError("dose-response fits need positive doses; plot the zero-dose control separately")
        if n < 5:
            raise ValueError("dose-response fits need at least five observations to estimate four parameters and an interval")
        ax.set_xscale("log")
        logistic = lambda lx, bottom, top, ec50, slope: bottom + (top - bottom) / (1 + 10 ** ((ec50 - lx) * slope))
        lx = np.log10(x)
        rising = np.corrcoef(lx, y)[0, 1] >= 0
        start = [y.min(), y.max(), np.median(lx), 1 if rising else -1]
        parameters, covariance = optimize.curve_fit(logistic, lx, y, p0=start, maxfev=10000)
        half = st.t.ppf(.975, n - 4) * np.sqrt(covariance[2, 2])
        ec50, low, high = 10 ** parameters[2], 10 ** (parameters[2] - half), 10 ** (parameters[2] + half)
        grid = np.linspace(lx.min(), lx.max(), 200)
        ax.plot(10 ** grid, logistic(grid, *parameters), **line)
        table = pd.DataFrame([{"fit": "four-parameter logistic", "n": n, "ec50": ec50, "ec50_low": low, "ec50_high": high,
                               "bottom": parameters[0], "top": parameters[1], "hill_slope": parameters[3]}])
        return _note(ax, x, y, f"EC$_{{50}}$ = {ec50:.3g}\n(95% CI {low:.3g} to {high:.3g})",
                     f"Curve, four-parameter logistic fit (n = {n}); EC50 = {ec50:.3g} (95% CI {low:.3g} to {high:.3g}).", table)
    if kind != "linear":
        raise ValueError('fit must be "linear" or "dose-response"')
    if len(x) < 3 or not (np.ptp(x) and np.ptp(y)):
        return warnings.warn("No fit drawn: fewer than three observations, or x or y does not vary.", UserWarning, stacklevel=2)
    if (ax.get_xscale() == "log" and (x <= 0).any()) or (ax.get_yscale() == "log" and (y <= 0).any()):
        raise ValueError("a fit on a log axis needs positive values on that axis")
    fx = np.log10(x) if ax.get_xscale() == "log" else x
    fy = np.log10(y) if ax.get_yscale() == "log" else y
    result = st.linregress(fx, fy)
    grid = np.linspace(fx.min(), fx.max(), 200)
    predicted = result.intercept + result.slope * grid
    residual = np.sqrt(np.sum((fy - result.intercept - result.slope * fx) ** 2) / (n - 2))
    t = st.t.ppf(.975, n - 2)
    band = t * residual * np.sqrt(1 / n + (grid - fx.mean()) ** 2 / np.sum((fx - fx.mean()) ** 2))
    back_x = (lambda v: 10 ** v) if ax.get_xscale() == "log" else (lambda v: v)
    back_y = (lambda v: 10 ** v) if ax.get_yscale() == "log" else (lambda v: v)
    ax.fill_between(back_x(grid), back_y(predicted - band), back_y(predicted + band), color="#000000", alpha=.12,
                    linewidth=0, zorder=4)
    ax.plot(back_x(grid), back_y(predicted), **line)
    low, high = result.slope - t * result.stderr, result.slope + t * result.stderr
    table = pd.DataFrame([{"fit": "linear", "n": n, "r_squared": result.rvalue ** 2, "p": result.pvalue,
                           "slope": result.slope, "slope_low": low, "slope_high": high, "intercept": result.intercept}])
    logged = " on log values" if fx is not x or fy is not y else ""
    return _note(ax, x, y, f"R$^2$ = {result.rvalue ** 2:.2f}\n{format_p(result.pvalue)}\nn = {n}",
                 f"Line, least-squares fit{logged} with 95% confidence band; R² = {result.rvalue ** 2:.2f}, "
                 f"slope = {result.slope:.3g} (95% CI {low:.3g} to {high:.3g}), n = {n}.", table)


def correlation(ax, x, y, kind="spearman"):
    """Report a rank ("spearman") or linear ("pearson") correlation, its P and n in the emptiest corner; no line."""
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    if kind not in ("spearman", "pearson"):
        raise ValueError('corr must be "spearman" or "pearson"')
    if len(x) < 3 or not (np.ptp(x) and np.ptp(y)):
        return warnings.warn("No correlation drawn: fewer than three observations, or x or y does not vary.", UserWarning, stacklevel=2)
    result = (st.spearmanr if kind == "spearman" else st.pearsonr)(x, y)
    symbol = "ρ" if kind == "spearman" else "r"
    table = pd.DataFrame([{"correlation": kind, "n": len(x), "coefficient": result.statistic, "p": result.pvalue}])
    return _note(ax, x, y, f"{symbol} = {result.statistic:.2f}\n{format_p(result.pvalue)}\nn = {len(x)}",
                 f"{kind.capitalize()} correlation, two-sided; n = {len(x)}.", table)


def caption(fig):
    """The statistics sentence for the figure legend: test, sidedness, adjustment and n, per lettered panel."""
    sentences = []
    for ax in fig.axes:
        methods = getattr(ax, "_cellstyle_methods", [])
        if methods:
            letter = getattr(ax, "_cellstyle_letter", None)
            sentences.append((f"{letter}, " if letter else "") + " ".join(methods))
    return " ".join(sentences)
