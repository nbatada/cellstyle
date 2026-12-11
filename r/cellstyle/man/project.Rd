\name{project_theme}
\alias{project_theme}
\alias{scale_colour_project}
\alias{scale_color_project}
\alias{scale_fill_project}
\alias{restyle}
\title{Project theme shared by every figure}
\description{A \code{cellstyle.json} file beside the analysis names the colour of each category value and the
order of groups. It is found by walking up from the working directory and is read the same way by the Python package.}
\usage{
project_theme(path = NULL)
scale_colour_project(..., path = NULL)
scale_color_project(..., path = NULL)
scale_fill_project(..., path = NULL)
restyle(plot, ..., path = NULL)
}
\arguments{
\item{path}{Path to the theme file; found automatically when \code{NULL}.}
\item{plot}{A ggplot.}
\item{...}{Passed to the manual scale, or to \code{style_plot} by \code{restyle}.}
}
\value{\code{project_theme} returns the theme as a list; the scales return ggplot2 scales; \code{restyle} returns the styled plot.}
