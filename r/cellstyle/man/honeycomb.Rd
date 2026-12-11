\name{honeycomb}
\alias{honeycomb}
\title{Honeycomb plot: one hexagon of cells per group}
\description{One packed hexagon of dots per group (cell type, cluster, clonotype), largest in the middle; each dot
is a cell, coloured in contiguous blocks by a condition or shaded by a value. Cells are pooled across replicates:
the plot is an overview of group size and condition balance, not evidence of a difference.}
\usage{
honeycomb(data, group, color, replicate = NULL, outline = NULL, facet = NULL, arrange = "size",
          order = NULL, palette = NULL, balance = "scale", per = NULL, min_size = 2, top = 100,
          label = 10, label_by = NULL, mark = NULL, seed = 0, output = NULL)
}
\arguments{
\item{data}{A per-cell data frame, e.g. Seurat meta.data.}
\item{group}{Column of groups.}
\item{color}{Categorical column drawn as contiguous blocks, or a numeric column drawn low to high left to right.}
\item{replicate}{Optional donor or sample column; each colour block is split by replicate, darkest first.}
\item{outline}{Optional logical column; its \code{TRUE} cells get a dark ring.}
\item{facet}{Optional column; one panel per value, each group keeps its position in every panel.}
\item{arrange}{\code{"size"}, \code{"bias"} (two colours: first-enriched left, second-enriched right), or a named
vector of group to lineage.}
\item{order}{Order of the colour levels.}
\item{palette}{Named colours for the colour levels; default the project theme, then Okabe-Ito.}
\item{balance}{\code{"scale"}, \code{"downsample"} or \code{NULL}: equal cells per colour and panel.}
\item{per}{Cells per dot; default 1, or a round number that keeps the plot under about 5,000 dots.}
\item{min_size, top}{Groups below \code{min_size} cells or beyond the \code{top} largest are counted, not drawn.}
\item{label}{Number of largest groups to name, or a vector of groups. Names that would cover another name or
another group's dots are left out and counted.}
\item{label_by}{Column whose most common value per group is shown instead of the group's name.}
\item{mark}{\code{"shared"} rings groups found in more than one colour; or \code{list(Name = groups)}.}
\item{seed}{Seed for \code{balance = "downsample"}.}
\item{output}{Optional new PDF, SVG or PNG path.}
}
\value{A styled ggplot; \code{figure_caption()} states n, balancing and pooling.}
