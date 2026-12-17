# Choose a CellStyle plot

Start with the comparison the reader needs to make. Box, violin, swarm, dot plot, faceted and embedding views are drawn with Seaborn, Scanpy, ggplot2 or Seurat as usual; call `cs.restyle(fig)` or `restyle(p)`. `cs.plot` picks points, box or violin by group size when it draws a comparison itself. CellStyle keeps only plot helpers that have no common equivalent. All these helpers return editable native plots. Python accepts an optional output path and FigureRecipe. R accepts an optional output path. Use a fresh filename to save a figure.

| Reader's question | Python | R | What to supply |
|---|---|---|---|
| Which individuals changed between visits? | `cs.pl.paired` | `paired_distribution` | A subject ID, visit and value. Supply visit order explicitly or use ordered categories. Each line connects a subject's observed adjacent visits. A missing visit is a missing row. Duplicate subject–visit rows require resolution before plotting. |
| Where are the high and low values in a matrix? | `cs.pl.heatmap` | — | A labeled numeric table and a scale description. Positive expression uses sequential blue. Set `scale="marker"` for signed scores with a meaningful zero. Row/column order is preserved. |
| Which genes changed, by how much and how surely? | `cs.pl.volcano` | — | One row per gene (index = gene name), a log fold change and an adjusted P column. Thresholds are drawn; Up/Down counts are in the legend; the most significant genes are named. P = 0 is a triangle at the smallest non-zero P. |
| Does cell-type composition differ between samples? | `cs.pl.proportions` | — | One row per cell (e.g. `adata.obs`) with sample and group columns. Stacked percentages per sample, cell count above each bar, legend in stack order. |
| How large are the effects, and how uncertain are they? | `cs.pl.forest` | `forest_plot` | A row label, a supplied estimate, two bounds and the interval definition. Choose a reference and log axis explicitly when the estimand calls for them. |

### Use the public entry points

```python
import cellstyle as cs

ax = cs.pl.paired(visits, pair="donor", x="visit", y="CD8 frequency (%)",
                  order=["Baseline", "Week 4"], output="paired.pdf")
ax = cs.pl.heatmap(centered_scores, scale="marker", scale_label="Centered marker score")
ax = cs.pl.volcano(de_table, "log2_fold_change", "padj")
ax = cs.pl.proportions(adata.obs, "sample", "cell_type")
ax = cs.pl.forest(estimates, "Contrast", "Risk ratio", "Lower", "Upper",
                  interval_label="95% CI", reference=1, log_scale=True)
```

```r
library(cellstyle)
p <- paired_distribution(visits, "donor", "visit", "CD8 frequency (%)",
                         order = c("Baseline", "Week 4"))
```

The two backends share scientific conventions and have native typography, density, guide and layout behavior. The data determine the unit of observation. For a donor comparison, supply one relevant observation per donor and condition. A figure of thousands of cells alone cannot establish variation across donors.

### See the plots and refine them

[Rendered Python and R examples](gallery.md)

For existing categorical embeddings, focus views, quantitative scatter, single-group swarms and the combined cell overview, see the [existing examples](../README.md).

### Label an existing embedding

Keep the native point plot. In Python add `cs.label_groups(ax, x, y, identities, short_labels=aliases)`. In R add `geom_cell_labels(aes(label = identity), short_labels = aliases)` to a ggplot with x and y mapped. A Python dictionary or named R character vector can supply accepted alternate names for a subset of identities. Inspect the final render when a cluster splits across distant islands or several identities occupy the same area. One observed anchor per identity cannot identify every island. [PBMC3k label comparison](showcase/comparison-65mm.png)

### Save paper and slide copies

`cs.save_for_paper_and_slides(ax, "figure-1")` and `save_for_paper_and_slides(p, "figure-1")` preserve the plot's manuscript dimensions and export an SVG fitted to a slide placement box. The default box is 250 × 145 mm. The receipt records a 16-pt minimum slide-text target and the measured size at that placement. The R receipt reports the measured PDF dimensions when pdfinfo is available and flags page-size differences for review. Review the smaller lettering if a plot is placed at a different size. Python uses the export extra; R requires svglite, xml2, digest and jsonlite for delivery. Both use a fresh directory. [Example PowerPoint file](showcase/placement-example.pptx)

### Outline one or all Leiden clusters on a marker map

Keep color available for expression. The outline is a smoothed footprint of the assigned cells in the supplied 2D embedding. A disconnected footprint can have two rings with the same cluster ID. Isolated cells remain drawn even when they fall outside a ring.

```python
ax = sc.pl.umap(adata, color="NKG7", show=False)
cs.cluster_outline(ax, adata, groupby="leiden", clusters=["4"])
# Omit clusters to draw all observed groups on a fresh map.
```

```r
p <- ggplot(cells, aes(x = UMAP1, y = UMAP2)) +
  geom_point(aes(colour = NKG7)) + coord_equal()
p + geom_cluster_outline(aes(group = leiden), clusters = "4")
p + geom_cluster_outline(aes(group = leiden))
```

The shorthand obtains `x`, `y`, and `group` from the base plot. When coordinates
live in a layer instead, supply the data and all three mappings explicitly:

```r
ggplot() +
  geom_point(data = cells, aes(UMAP1, UMAP2, colour = NKG7)) +
  geom_cluster_outline(data = cells, mapping = aes(x = UMAP1, y = UMAP2, group = leiden),
                       clusters = "4")
```

For several marker panels, compute paths **once from the full embedding** and reuse them at the same coordinates. Python takes a DataFrame and R takes a data frame; both return a table with `cluster`, `path`, `x`, and `y`.

```python
paths = cs.cluster_outlines(cells, "UMAP1", "UMAP2", "leiden", clusters=["4"])
cs.cluster_outline(ax, paths=paths)
```

```r
paths <- cluster_outlines(cells, "UMAP1", "UMAP2", "leiden", clusters = "4")
p + geom_cluster_outline(paths)
```

The default contour encloses a level set of a Gaussian-smoothed density with approximately 90% of the **grid density mass**. The fraction of observed members inside can differ from 90%. Bandwidth defaults to 3.5% of the full embedding's longest axis span and is expressed in coordinate units. Increasing it can merge islands. Other clusters can occupy the same 2D region. Use equal coordinate aspect and reuse paths only on plots of the same embedding. [Real Leiden example](showcase/python-one-and-all.png)

For neighboring Leiden groups within one dense island, try `method="territory"` in either backend. It compares smoothed counts from all observed groups at each grid position, retains the locally leading group's supported density region, and draws a narrow gap between adjacent bands. Grid positions with exactly tied leading densities have no winner. No cell labels change. A minority group can have many cells but no drawable band at a given scale. Use the full dataset as input even if you select just one ID. Check the colored point map alongside the outlines. [NSCLC comparison with ggforce](showcase/nsclc-all-clusters.png)
