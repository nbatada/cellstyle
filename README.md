# CellStyle

Label a cell map, outline clusters while colour shows gene expression, and export the same scientific figure for a paper and a PowerPoint slide. CellStyle works with native Matplotlib and ggplot2 plots.

![Leiden assignments, ggforce hulls and CellStyle territories across 622,791 NSCLC T/NK cells](docs/showcase/nsclc-all-clusters.png)

## Install a reviewed revision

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

[Tagged releases and downloadable archives](https://github.com/nbatada/cellstyle/releases)

## Choose the printed size in Python

```python
import cellstyle as cs

fig, ax = cs.panels("ab;cd", size="nature-double", height_mm=110)
cs.plot(sleep, "Drug", "Extra sleep (h)", pair="Participant", ax=ax["a"])
cs.plot(cytokines, "treatment_group", "il6_pg_ml", ax=ax["b"])   # swarm, box or violin by group size
cs.plot(cells, "cell_type", "n_genes_by_counts", ax=ax["c"])
cs.pl.heatmap(means, scale_label="mean_log_normalized_expression", ax=ax["d"])
cs.style_plot(fig, output="figure1.pdf")
```

Text follows the size's rules (Nature: 5–7 pt, 8 pt bold panel letters). `style_plot` turns column names such as `il6_pg_ml` into "il6 (pg/mL)", moves a legend that covers data to a free corner or outside, wraps or rotates crowded tick labels, and saves raster layers at 300 dpi. `cs.figure("nature-single")` gives one sized axes; `cs.merge_legends(fig)` replaces repeated panel legends with one. The default identity colours are the eight Okabe–Ito colours. Provenance receipts, recipes and semantic contracts are in `cellstyle.audit`.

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

- [Compose a native Scanpy cell map and marker matrix](docs/cell-overview.md).
- [Style an existing plot](docs/one-shot.md) or [use R's themes and scales](docs/R_BACKEND.md).
- [Check saved figures](docs/checked-figures.md), [compare encodings across Python panels](docs/figure-set.md) and [detect changed source files](docs/figure-recipes.md).
- [Export panels at specified physical dimensions](docs/panel-export.md).

MIT licensed. See [LICENSE](LICENSE) and [CITATION.cff](CITATION.cff).
