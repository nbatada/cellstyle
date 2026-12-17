# Changelog

## 0.5.0 — development

- From a figure-by-figure test on a manuscript (Python only; R is unchanged):
  `cs.pl.proportions` takes `group_order=`, `split=` (a per-sample label such as response: samples are sorted by it,
  divided by a line and headed "name, n = k"), `ylabel=` and `fraction=`; above 40 samples it drops per-sample ticks
  and draws touching bars; its legend sits in one row above the bars when it fits. `cs.pl.forest` takes `hue=` (each
  row in its group's theme colour) and `note=` (a column written right of each interval, e.g. significance stars), and
  log-axis minor labels are the size of the major ones. `cs.restyle` grows the points of an expression map less than
  those of a group map, so cells that express a marker do not hide the ones that do not. `cs.panels(widths="equal")`
  keeps its widths through `style_plot` (panels of grouped points were shrunk to a tenth of the figure). A group with a
  single observation is drawn as its point, without a median over it. `cs.plot` keeps one hue order in every panel and
  writes "no data" at a declared group with no rows. Wrapped tick labels keep a parenthesis such as "(day 14)" whole.

- Removed (Python), matching the R cuts: semantic contracts (`cellstyle.audit.semantic_contract`, `semantic_fact`,
  `read_semantic_contract`, `validate_semantics`, `prepare_semantic_plot`, `collect_semantic_text` and the
  `cellstyle-semantic-1` schema) and plot functions that repeat Seaborn or Scanpy: `cs.pl.swarm` /
  `cs.replicate_distribution`, `cs.pl.grouped_swarm`, `cs.pl.boxplot`, `cs.pl.violin`, `cs.pl.facet`, `cs.pl.dotplot`,
  `cs.pl.feature` and `cs.pl.cell_overview`. Draw those with Seaborn or Scanpy and call `cs.restyle(fig)`; `cs.plot`
  still picks points, box or violin for a comparison.
- Python `cs.restyle(fig, target="paper" | "slide", size_mm=, print_mm=)`, the port of R's `restyle()`: groups drawn
  in a library's default colours get the same colour in every figure (`cellstyle.json`, then `cs.group_colours` for the
  session; the list is shared with R), chosen palettes are kept, tick labels rotate only on collision, a single panel's
  legend goes at the side or below (one row per key), a legend repeating an axis is dropped, embedding axes lose their
  numbers, on-data names are moved apart, and Scanpy's hand-laid figures are fitted to the canvas. `print_mm` draws text
  for a canvas that is shrunk to that width in print. Seaborn box/violin and Scanpy groups are now recoloured when their
  colour names them unambiguously.
- `cs.pl.honeycomb(obs, group, color)`: one packed hexagon of cells per group (cell type, cluster, clonotype), largest
  in the middle, split into colour blocks by condition or shaded by a value. Colours are balanced to equal depth by
  default (`balance="scale"` or `"downsample"`), small groups are counted rather than drawn, one dot can stand for
  several cells, and `cs.caption` states n and the balancing. Options: `replicate=` shades each colour block by donor, `arrange="bias"`
  or a lineage mapping, `facet=` keeps positions across panels, `outline=`, `label_by=` (CDR3, V gene) and `mark=`.
  R: `honeycomb()` with the same options except a numeric colour from a gene (use a numeric column).
- Python adds figures at printed size, automatic plot selection and shared legends. Explicit pairing takes precedence at every visit count.
- Python automatic plots assign colors independently of row order and accept named palettes and identity registries. Shared legends validate the visible symbols against the current artists and across panels.
- Python figure recipes, figure sets and panel export now live in `cellstyle.audit`. Request ordinary save receipts with `receipt=True` or a recipe.
- Python and R use eight Okabe–Ito colors by default. Supply an existing identity registry to reproduce earlier assignments.
- `cs.pl.volcano(..., margin=True)` lists the labelled genes in two columns beside the data (down-regulated left,
  up-regulated right, most significant first, at most 15 per side) with thin leaders behind the points;
  `cs.label_map(fig)` returns both lists in order.
- An axis whose ticks are names (cell types, arms, gene sets) no longer shows its title; `group_titles=True` on
  `cs.style_plot` / R `style_plot`, or `cs.group_titles(True)`, keeps it. Numeric axes keep their title.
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
- Text sizes: the default is sized for day-to-day reading (8 pt axis labels) and `cs.figure()` / `cs.panels()`
  default to 89 and 183 mm at those sizes; journal sizes are presets (`"nature-single"`, `"nature-double"`).
  Every preset derives from one base with one hierarchy: panel letter 1.25, title 1.1, axis labels 1, tick
  labels 0.85, legend and colour bar 0.8, annotations (P, n) 0.72, rounded to half points. Default
  10/9/8/7/6.5/6 pt, slides 22.5/20/18/15.5/14.5/13 pt, Nature clamped to 5-7 pt (7/6.5/5.5/5/5, letter 8).
  R `theme_cellstyle("manuscript")` uses the same base and ratios.
- No overlapping text: P brackets are spaced by the text's printed height, fit and correlation notes move off
  the data (to a free corner, else one line above the panel), gene and sample labels are repelled again once
  the layout is final, neighbouring group names keep a letter's width between them, and `cs.check` reports
  `TEXT_OVERLAP`. Panels that cannot fit their groups at the text size warn with the width they need.
- Axis lines and ticks are 0.8 pt (were 0.5). Groups sit 1.55 mm apart per point of tick text (about 12 mm by
  default): single plots are sized to their groups.
- Panel widths follow content: in `cs.panels`, a column of group plots gets the width its groups need, other
  panels take the freed space (up to a 1.6:1 frame) and spare figure width is trimmed. Panels with the same
  groups come out identical in size, y range, group order and colours. `widths="equal"` (also on
  `cs.style_plot`) keeps the mosaic's widths.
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
