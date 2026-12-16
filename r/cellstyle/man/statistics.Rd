\name{compare_groups}
\alias{compare_groups}
\alias{figure_caption}
\alias{pca_plot}
\alias{enrichment_dotplot}
\alias{annotated_heatmap}
\title{Statistics on the plot, PCA, enrichment dot plots and annotated heatmaps}
\usage{
compare_groups(plot, data, x, y, pairs = TRUE, unit = NULL, pair = NULL,
  test = NULL, max_replicates = 100)
figure_caption(plot)
pca_plot(data, meta = NULL, colour = NULL, shape = NULL, label = NULL,
  components = c(1L, 2L), scale = FALSE, top = NULL, output = NULL)
enrichment_dotplot(table, term, x, p = NULL, size = NULL, group = NULL,
  top = 15L, wrap = 38L, output = NULL)
annotated_heatmap(matrix, col_annot = NULL, row_annot = NULL, split = NULL,
  row_split = NULL, cluster = FALSE, zscore = NULL, label_rows = NULL,
  scale_label = NULL, palette = NULL)
}
\arguments{
\item{plot}{A ggplot with the groups of \code{x} on a discrete x axis.}
\item{data, x, y}{Data frame and the names of its group and measurement columns. For \code{pca_plot}, \code{data} is a samples by features matrix.}
\item{pairs}{\code{TRUE} (every pair; above four pairs, each group against the first), a reference level, or a list of two-level vectors.}
\item{unit}{Column naming the independent replicate (donor, mouse, culture); one mean per unit is tested. \code{"row"} states that every row is one (refused if the data has a column named \code{row}). Without \code{unit} or \code{pair} nothing is tested, with a warning. Naming the unit does not make the test right for nested or repeated designs, and with 3 against 3 an exact Mann-Whitney P cannot fall below 0.1.}
\item{pair}{Column matching observations across groups, for a paired test.}
\item{test}{"welch" (default), "mann-whitney", "paired-t" (default with \code{pair}) or "wilcoxon". Always two-sided.}
\item{max_replicates}{Above this many observations per group with \code{unit = "row"}, no P value is drawn.}
\item{meta, colour, shape, label}{Sample table and its columns for colour and shape; \code{label = TRUE} names every sample (default: at most 20 samples).}
\item{components, scale}{Components shown and unit-variance scaling.}
\item{table, term, p, size, group}{Enrichment table and its term, adjusted P, gene count and cluster columns.}
\item{top, wrap}{Terms kept per group (for \code{pca_plot}, the number of most variable features kept), and the line width in characters for term names.}
\item{matrix, col_annot, row_annot}{Matrix and annotation data frames with row names matching its columns and rows.}
\item{split, row_split}{Annotation column that defines the main groups; drawn as gaps with titles, not as a colour track.}
\item{cluster, zscore, label_rows, scale_label, palette}{Clustering (\code{TRUE}, "rows", "columns"), z-scoring ("rows", "columns"), rows named with leader lines, colour-scale title, and named colours for unordered categories.}
\item{output}{Optional .pdf, .svg or .png path.}
}
\value{A ggplot carrying \code{cellstyle_stats} and \code{cellstyle_caption} attributes; \code{figure_caption} returns the legend sentence; \code{annotated_heatmap} returns a ComplexHeatmap object.}
\description{
\code{compare_groups} draws brackets with Holm-adjusted exact P values and n under each group. Annotation tracks in \code{annotated_heatmap} ration colour: logical tracks are black marks, numeric tracks grey bars, ordered factors a grey ramp, and only unordered categories take colours from one shared palette.
}
