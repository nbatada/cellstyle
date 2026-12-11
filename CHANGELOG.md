# Changelog

## Unreleased

- Project theme: a `cellstyle.json` found from the working directory fixes the colour of each category value,
  group order, axis names, abbreviations and label style for every figure, in Python (`cs.project`,
  `cs.use_project`) and R (`project_theme`, `scale_colour_project`, `scale_fill_project`). Confusable colours warn on load.
- `cs.restyle(fig)` and R `restyle(plot)` restyle an existing figure and apply the theme colours;
  `cs.check` reports `THEME_COLOUR_CONFLICT`.
- Compact by default: 1 mm figure margins, gutters only as wide as their labels, stacked panels share one x axis,
  repeated legends merge into one, comparison plots are 10 mm per group.
- Labels: Cell Ontology and cell-type wording shortens ("CD4-positive, alpha-beta T cell" to "CD4+ αβ T cell",
  "plasmacytoid dendritic cell" to "pDC"), a closing "cells" is dropped when the set stays distinct, shortened
  one-line labels are preferred to wrapped ones, cuts end on a whole word, `cs.abbreviations({...})` adds your own.
- `cs.label_style("full" | "short" | "lineage")` and `cs.style_plot(fig, labels=...)`: "full" never rewords or cuts
  a label, "short" (default) abbreviates and drops filler ("T cell activation" to "T activation") only when a label
  does not fit, "lineage" writes cell types lineage first with the state in brackets ("CD8 T (exhausted)").
- Text, ticks and axis lines are black instead of dark grey.
- Axis lines and ticks are 0.8 pt (were 0.5). Tick and legend text is larger: 7 and 6.5 pt by default,
  6.5 and 6 pt in the Nature sizes (axis labels stay 8 and 7 pt). Groups sit 11 mm apart: single plots are
  sized to their groups, and a panel wider than its groups is narrowed and kept at the left of its slot.
- Dot plots and enrichment dot plots use a vivid yellow-to-purple scale with monotonic lightness, and keep
  short tick marks so names line up with rows and columns.

- Statistics on plots: `cs.plot(compare=, unit=, test=, fit=, corr=)`, `cs.compare`, `cs.caption`; R `compare_groups`, `figure_caption`.
  Welch or paired t-test by default, Holm-adjusted exact P, n under each group, no P for non-replicates without `unit=`.
- `cs.pl.pca`, `cs.pl.enrichment`, `cs.pl.dotplot(adata, markers, groupby=)`; R `pca_plot`, `enrichment_dotplot`.
- `cs.pl.heatmap`: `col_annot`, `row_annot`, `split`, `row_split`, `cluster`, `zscore`, `label_rows`; `scale_label` is optional;
  signed values use a diverging scale automatically; clipped limits warn and mark the colorbar instead of raising.
  R `annotated_heatmap` (ComplexHeatmap).
- Panels in a row with the same y label share their y range (`style_plot(share_y=False)` to opt out).
- `cs.check` (alias of `check_plot`) adds RAINBOW_COLORMAP, BAR_NOT_FROM_ZERO, TOO_MANY_COLOURS, TOO_MANY_TRACKS,
  SAME_QUANTITY_DIFFERENT_LIMITS and TEXT_TOO_SMALL.
- Outward ticks; minor ticks only on log axes. Smaller median marker on swarms.
- Liberation Sans (SIL OFL) is bundled, so layout is the same with or without Arial. scipy is now a dependency.
- `cellstyle.__all__` lists the everyday surface only; older names remain importable. `llms.txt` guides agents.

## 0.4.0 — GitHub development source

- Add paired observations, grouped swarms, boxes, violins, marker matrices, facets and forest plots for Python and R.
- Add cluster outlines, adaptive embedding labels and the Python Scanpy cell overview.
- Export a manuscript PDF and a slide SVG from a native plot. Add Python figure-set and source-freshness checks.

## 0.3.0 — 2026-10-17

- Add one-call default scatter and replicate plots in Python and R, with optional no-overwrite output.
- Add `style_plot` for supported native plots while retaining scientific encodings and Python multi-axes geometry.
- Include native R ggplot2 support, opt-in semantic text checks, and physical panel export/assembly.
- Keep pre-1.0 APIs provisional and scientific/visual acceptance with the user. See [release notes](docs/RELEASE_NOTES_v0.3.0.md).

## 0.2.0 — provisional source development

- Added a native ggplot2 package, additive themes and scales, replicate distributions, scatter, labels, and supplied statistical annotations.

## 0.1.2 — 2026-09-20

- Added public label repel and embedding helpers, with explicit display-label mappings.

## 0.1.1

- Added supplied-comparison rendering and installable Python packaging.

## 0.1.0 — 2026-09-19

- Initial Python visual grammar and plotting helpers.
