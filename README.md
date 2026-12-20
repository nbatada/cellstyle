# CellStyle

One call gives a figure a careful reviewer would not send back: sized for print, the right test with adjusted exact P and n on the plot, and the legend sentence that reports it. The same verbs and defaults in Python (Matplotlib) and R (ggplot2).

![Bar chart with default styling beside the cellstyle version with points, brackets, exact P and n](docs/showcase/comparisons-before-after.png)

```python
import cellstyle as cs

ax = cs.plot(df, "treatment", "il6_pg_ml", compare=True, unit="row", output="il6.pdf")  # each row is one mouse
cs.caption(ax.figure)
# "Two-sided Welch's t-test with Holm adjustment for 3 comparisons; n = 8, 8 and 8 for Vehicle, Low dose and High dose."
cs.check(ax.figure)["status"]   # "PASS", or diagnostics that each say how to fix the figure
```

```r
library(ggplot2)
library(cellstyle)
p <- compare_groups(ggplot(df, aes(treatment, il6_pg_ml)) + geom_point(), df, "treatment", "il6_pg_ml", unit = "row")
figure_caption(p)
```

## Check the saved file, whatever made it

```bash
cellstyle-check fig1.pdf fig2.pdf fig3.svg --journal nature
```

```text
WARN    fig2.pdf  126 x 114 mm
        FONT_NOT_EMBEDDED: Fonts not embedded: Helvetica. ... In R save with cairo_pdf() or ggsave(device = cairo_pdf); ...
        TEXT_OUTSIDE_PAGE: 8 text item(s) run off the edge and will be cut: "CD4+/CD25 T Reg", ...
```

`cs.check_file(path)` in Python and `check_file(path)` in R read the exported PDF or SVG, so they work on figures from
ggplot2, ComplexHeatmap, Seurat, Scanpy or Matplotlib alike. They report fonts that are not embedded, text below 5 pt
at the printed width, overlapping text, text off the page, mixed typefaces, hairlines, low-resolution images, labels
saved as outlines, and figures in one manuscript that disagree on typeface or text size.

## Install

This source tree builds **0.5.0**. From a checkout of the revision you want to use, install the local packages and record the exact commit alongside your figures. Python requires 3.10 or newer and R requires 4.1 or newer.

```bash
git rev-parse HEAD
python -m pip install '.[export]'
R CMD INSTALL r/cellstyle
```

For AnnData helpers, use `.[scanpy,export]`. To install a published commit directly, substitute its full SHA for `COMMIT_SHA` in the Python or R command.

```bash
python -m pip install "cellstyle[export] @ git+https://github.com/nbatada/cellstyle.git@COMMIT_SHA"
```

```r
remotes::install_github("nbatada/cellstyle", ref = "COMMIT_SHA", subdir = "r/cellstyle")
```

[Tagged releases and downloadable archives](https://github.com/nbatada/cellstyle/releases).
Only want the look? `plt.style.use("cellstyle.manuscript")` in Python, `+ theme_cellstyle("manuscript")` in R.

## Statistics that are right by default

| You write | You get |
|---|---|
| `cs.plot(df, x, y, compare=True, unit="row")` | Two-sided Welch t-test, Holm-adjusted exact P on brackets, n under each group. `compare="Vehicle"` tests against a reference; `pair="mouse"` gives a paired test; `test="mann-whitney"` on request. |
| `cs.plot(cells, x, y, compare=True, unit="donor")` | One mean per donor is drawn and tested. Without `unit` (or `pair`) nothing is tested and a warning says why: cellstyle cannot tell cells from donors. `unit="row"` states that each row is an independent replicate. Naming the unit does not make the test right for every design: nested or repeated measures need a model, and with 3 against 3 an exact Mann–Whitney P cannot fall below 0.1. |
| `cs.plot(df, x, y, fit="linear")` | Line, 95% band, R², P and n in the emptiest corner; slope with its interval in `cs.caption`. `fit="dose-response"` gives a 4PL curve and EC50 with its interval; `corr="spearman"` gives ρ without a line. |
| `cs.pl.pca(matrix, meta=meta, color="condition", shape="batch")` | `PC1 (42% of variance)` on the axes, equal scaling so distances are honest, samples named when there are 20 or fewer. |

Fewer than three replicates are never tested. Tests run on log values when the axis is logarithmic. `ax.cellstyle_stats` holds the full table.

## Heatmaps and enrichment plots that fit the first time

![Default clustered heatmap with five colour tracks beside the cellstyle version with splits and rationed colour](docs/showcase/heatmap-before-after.png)

```python
cs.pl.heatmap(expression, zscore="rows", cluster=True,
              col_annot=samples, split="subtype",      # the main grouping becomes gaps with titles, not a colour track
              row_annot=genes, row_split="module",
              label_rows=["TP53", "MKI67"])            # above 50 rows, only these are named, with leader lines
cs.pl.enrichment(go, "Description", "GeneRatio", p="p.adjust", size="Count")   # clusterProfiler, gseapy, g:Profiler tables
```

Annotation tracks ration colour: yes/no tracks are black marks, numbers are grey bars, ordered categories one grey ramp, and only unordered categories take colours, from one shared palette. Long GO terms and cell-type names are wrapped, then abbreviated consistently, then shortened; `cs.label_map(fig)` lists what changed. In R: `annotated_heatmap()` (ComplexHeatmap with the same rules) and `enrichment_dotplot()`.

![Enrichment dot plot with clipped labels beside the cellstyle version with fitted GO terms](docs/showcase/enrichment-before-after.png)

## One theme for the whole manuscript

Put a `cellstyle.json` beside the analysis. Python and R find it from the working directory, so every
figure gives a value the same colour and order, whoever (or whichever agent) draws it.

```json
{"colors": {"PR": "#009E73", "SD": "#CC79A7", "PD": "#E69F00"},
 "order": {"response": ["CR", "PR", "SD", "PD"]},
 "names": {"pfs_months": "Progression-free survival (months)"}}
```

`cs.restyle(fig, target="paper")` (R: `restyle(plot, target = "paper")`) makes a figure that already exists
(Matplotlib, seaborn, Scanpy) paper- or slide-ready in one call:

- **Same colour for a group in every figure.** Groups drawn in a library's default colours take their
  `cellstyle.json` colour, else the colour the group got earlier in the session (`cs.group_colours`), else the next
  free one, so a cell type is the same colour on the UMAP and on the violin. A palette you chose is kept, even for
  groups `cellstyle.json` names (`cs.check` then reports the mismatch).
- **Fitted at the final size.** Tick labels rotate only where they collide; a legend outside a single panel goes at the
  side or below, whichever leaves the larger panel (below, on one line if it fits, else one row per key); a legend
  repeating an axis is dropped; Scanpy's hand-laid figures (dot plots, violins, panel grids) are fitted to the canvas.
- **Quiet guides.** Legend text at annotation size (6 pt), numeric scales cut to three steps, colour bars at most
  15 x 1.5 mm: a legend never draws the eye.
- **Embeddings** (UMAP, tSNE): no axes, points sized so clusters read as filled shapes, names written on the data in
  bold at annotation size with a white halo, moved apart where they collide.
- `target="slide"`: 18 pt text and heavier lines on a 300 x 150 mm slide.
- `print_mm=`: for a canvas saved large and shrunk later (`size_mm=(203, 152), print_mm=90`), text and axis lines are
  drawn larger so they print at 8 pt and 0.8 pt.

A colour stands for a group only where it is unambiguous: one colour per name, and every filled mark of the panel in
one of those colours. Where it is not, `restyle` leaves the data and the legend in their drawn colours and names the
group in a warning, and `cs.check` lists colours it cannot read under `unverified_colours` with status `PARTIAL`, never
`PASS`.

## For analysis agents

Few verbs with one signature, deterministic output (no random jitter, a bundled font with Arial's metrics, fixed physical sizes), and a checker an agent can loop on. `cs.check(fig)` returns JSON diagnostics such as `LEGEND_COVERS_DATA`, `RAINBOW_COLORMAP`, `BAR_NOT_FROM_ZERO`, `SAME_QUANTITY_DIFFERENT_LIMITS`, `TEXT_TOO_SMALL` and `TOO_MANY_TRACKS`, each with the fix. Give your agent [llms.txt](src/cellstyle/llms.txt).

## Choose the printed size in Python

```python
fig, ax = cs.panels("ab;cd", size="nature-double", height_mm=110)
cs.plot(sleep, "Drug", "Extra sleep (h)", pair="Participant", compare=True, ax=ax["a"])
cs.plot(cytokines, "treatment_group", "il6_pg_ml", ax=ax["b"])   # swarm, box or violin by group size
cs.plot(cells, "cell_type", "n_genes_by_counts", ax=ax["c"])
cs.pl.heatmap(means, ax=ax["d"])
cs.style_plot(fig, output="figure1.pdf")
```

Text follows the size: 8 pt axis labels by default, Nature's 5–7 pt with `"nature-single"` / `"nature-double"`, and one hierarchy everywhere (letter > title > axis labels > ticks > legend > annotations). Panels are as wide as their groups need (`widths="equal"` keeps them equal). `style_plot` turns column names such as `il6_pg_ml` into "il6 (pg/mL)", moves a legend that covers data to a free corner or outside, and wraps or rotates crowded tick labels. Panels in the same row that show the same quantity get one y range and one set of tick labels, because they will be compared (`share_y=False` to opt out). `cs.figure("slide")` gives slide sizes. The default colours are the eight Okabe–Ito colours. Provenance receipts and recipes are in `cellstyle.audit`.

### Migrate figures from tagged v0.4.0

In Python, import `FigureRecipe` and `FigureSet` from `cellstyle.audit`. To retain a save receipt, pass `receipt=True` or a recipe to `style_plot`. For an existing manuscript, reuse its saved identity colors across panels and subsets.

```python
import cellstyle as cs
from cellstyle.audit import FigureRecipe  # previously cs.FigureRecipe
colors = cs.ColorRegistry.from_tsv("identities.tsv")
ax = cs.plot(samples, "dose", "response", hue="condition", palette=colors)
cs.style_plot(ax, output="response.pdf", receipt=True)
```

The Python automatic plot selector honors an explicit subject column at any number of visits. With the same identity set, row order can change the display order while each group keeps its color. A shared legend requires consistent symbols and a common meaning across panels. If the keys conflict, the error identifies the affected panels or label and preserves the individual legends.

## Keep expression in colour and show a cluster outline

```python
import scanpy as sc
import cellstyle as cs

ax = sc.pl.umap(adata, color="NKG7", show=False)
cs.cluster_outline(ax, adata, groupby="leiden", clusters=["4"])
```

```r
library(ggplot2)
library(cellstyle)
p <- ggplot(cells, aes(UMAP1, UMAP2)) +
  geom_point(aes(colour = NKG7)) + coord_equal()
p + geom_cluster_outline(aes(group = leiden), clusters = "4")
```

Omit `clusters` to outline all groups. The default outlines high-density regions. For adjacent groups, `method="territory"` draws where each group is locally most abundant. Dispersed members can fall outside their own band. In the NSCLC benchmark, 14 of 18 groups had a band and 63.5% of cells lay inside their own. [Two neighboring NSCLC clusters](docs/showcase/nsclc-shared-island.png) · [All Yost BCC T cells](docs/showcase/yost-bcc-all-clusters.png) · [Two neighboring Yost clusters](docs/showcase/yost-bcc-shared-island.png) · [Single-cluster example](docs/showcase/python-one-and-all.png).

## Place labels on a dense embedding

For a simple map, Scanpy already offers `legend_loc="on data"`. CellStyle chooses label positions at the figure's render size, and can use scientist-supplied short names where they improve the fit.

![Scanpy, adjustText and CellStyle full-name placement on the same compact PBMC3k map](docs/showcase/comparison-65mm.png)

```python
ax = sc.pl.umap(adata, color="cell_type", legend_loc=None, show=False)
xy = adata.obsm["X_umap"]
cs.label_groups(ax, xy[:, 0], xy[:, 1], adata.obs["cell_type"],
                short_labels={"Dendritic cells": "DCs"})
```

In R, add `geom_cell_labels(aes(label = cell_type))` to your plot. The comparison is specific to the displayed size and dataset.

## Compare observations and save paper and slide copies

All three panels show the same ten participants with the same paired measurements, median and interquartile range. The native Matplotlib and SciencePlots versions use explicit pair matching and summary code. CellStyle takes the participant ID in the plotting call.

| Matplotlib | Matplotlib + SciencePlots | CellStyle |
|---|---|---|
| ![Matplotlib paired observations](docs/showcase/matplotlib.png) | ![SciencePlots paired observations](docs/showcase/scienceplots.png) | ![CellStyle paired observations](docs/showcase/cellstyle.png) |

```python
import pandas as pd
import cellstyle as cs

data = pd.read_csv("examples/sleep.csv")  # from this repository
ax = cs.pl.paired(data, pair="Participant", x="Drug", y="Extra sleep (h)")
cs.save_for_paper_and_slides(ax, "sleep-figure")
```

The output includes a manuscript PDF, a slide-sized SVG and a receipt with lettering size at the intended placement. For this 90 × 60 mm plot, the smallest lettering is 16.9 pt when placed at 217.5 × 145 mm on the slide. R provides `paired_distribution()` and `save_for_paper_and_slides()`. [Example PowerPoint slide](docs/showcase/placement-example.pptx) · [Python and R plot gallery](docs/gallery.md) · [Plot types and calls](docs/plot-types.md) · [Original sleep dataset](https://stat.ethz.ch/R-manual/R-devel/library/datasets/html/sleep.html).

## More workflows

- [Style an existing plot](docs/one-shot.md) or [use R's themes and scales](docs/R_BACKEND.md).
- [Check saved figures](docs/checked-figures.md), [compare encodings across Python panels](docs/figure-set.md) and [detect changed source files](docs/figure-recipes.md).
- [Export panels at specified physical dimensions](docs/panel-export.md).

MIT licensed. See [LICENSE](LICENSE) and [CITATION.cff](CITATION.cff).
