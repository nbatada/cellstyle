\name{style_plot}
\alias{style_plot}
\alias{fit_to_size}
\title{Style and optionally save a native plot in one call}
\description{Apply CellStyle manuscript typography and choose a practical physical size for a native ggplot. Preserve its data, scales, labels and geometry. This is manuscript-oriented styling, not scientific or journal approval.}
\usage{
style_plot(plot, size_mm = NULL, output = NULL, group_titles = FALSE, target = c("paper", "slide"), fit = TRUE, print_mm = NULL)
fit_to_size(plot, size_mm, min_pt = 5)
}
\arguments{
\item{plot}{A native ggplot, including a single Seurat plot. Patchwork composites are not supported.}
\item{size_mm}{Optional width and height in millimetres. Otherwise use the helper's planned size or estimate a size from native facet rows and columns.}
\item{output}{Optional new PDF, SVG or PNG path with an existing parent directory. SVG requires svglite. Existing files are refused.}
\item{group_titles}{Keep the title of an axis whose ticks are names (cell types, arms, gene sets). FALSE hides it; numeric axes always keep their title.}
\item{target}{"paper": 8 pt text, 0.8 pt axes, 90 x 60 mm by default. "slide": 18 pt text, 2 pt axes, 300 x 150 mm by default.}
\item{fit}{Fit text and legends to the final size (see Details).}
\item{print_mm}{Width the figure will be printed at, when the canvas is saved larger and shrunk later: text and
  axis lines are drawn \code{size_mm[1] / print_mm} times larger so they print at 8 pt and 0.8 pt (paper only).}
\item{min_pt}{Smallest tick label size \code{fit_to_size} may shrink to.}
}
\value{The ordinary styled ggplot with a cellstyle_size_mm attribute. Returned invisibly when saving; otherwise displayed normally. The live viewer controls display size; the planned size is used for export.}
\details{No statistics, biological annotations, unit conversions or inference are added. Explicit plot data encodings remain intact; the call applies a theme. A later ggplot theme addition can override its appearance. Export uses native devices; final-artifact and journal validation remain separate.
Fitting, measured at the final size: tick labels rotate (45, then 90 degrees) only where neighbours collide, and
shrink (not below 5 pt on paper, 12 pt on slides) only where rotation is not enough, with a warning if they still
collide; a legend goes at the side (in columns if too tall) unless below leaves a panel more than 15\% larger; below,
each legend is on its own row, titles wrap to the width of their names, discrete keys wrap into rows and colour
bars get room for their numbers;
a colour or fill that repeats an axis gets no legend; small points get readable legend keys; UMAP/tSNE axes lose
their numbers; names drawn in the data take the annotation size and are moved apart with ggrepel when installed.}
