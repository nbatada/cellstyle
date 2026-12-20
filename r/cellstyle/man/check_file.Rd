\name{check_file}
\alias{check_file}
\title{Check saved figure files at their print size}
\description{
Checks PDF or SVG figures made by any program (ggplot2, ComplexHeatmap, Seurat, base graphics) the way a journal's
production team would: fonts embedded, text size at the printed width, text overlapping or running off the page,
number of typefaces, line widths, image resolution, and, for several files, whether they share typefaces and text
sizes. It runs the same checker as Python's \code{cs.check_file}, so it needs Python cellstyle
(\code{pip install "cellstyle[export]"}).
}
\usage{
check_file(files, journal = NULL, width_mm = NULL, min_pt = NULL,
           python = Sys.getenv("CELLSTYLE_PYTHON", "python3"))
}
\arguments{
\item{files}{Paths of saved \code{.pdf} or \code{.svg} figures.}
\item{journal}{\code{"nature"} adds its column widths, height and 5 to 7 pt text rule.}
\item{width_mm}{Printed width when it differs from the saved width; text and lines are checked at that size.}
\item{min_pt}{Smallest allowed printed text size (default 5).}
\item{python}{Python that has cellstyle installed.}
}
\value{
For one file, a list with \code{status} (\code{"PASS"}, \code{"WARN"} or \code{"PARTIAL"}), \code{diagnostics} (each
a \code{code} and a \code{message} saying how to fix it), \code{size_mm}, \code{fonts} and \code{notes}. For several
files, a list with \code{status}, cross-file \code{diagnostics} and one report per file in \code{files}.
}
