\name{project_theme}
\alias{project_theme}
\alias{scale_colour_project}
\alias{scale_color_project}
\alias{scale_fill_project}
\alias{restyle}
\alias{group_colours}
\title{Project theme shared by every figure}
\description{A \code{cellstyle.json} file beside the analysis names the colour of each category value and the
order of groups. It is found by walking up from the working directory and is read the same way by the Python package.}
\usage{
project_theme(path = NULL)
scale_colour_project(..., path = NULL)
scale_color_project(..., path = NULL)
scale_fill_project(..., path = NULL)
restyle(plot, target = c("paper", "slide"), size_mm = NULL, output = NULL, group_titles = FALSE, path = NULL,
        print_mm = NULL)
group_colours(groups, path = NULL)
}
\arguments{
\item{path}{Path to the theme file; found automatically when \code{NULL}.}
\item{plot}{A ggplot.}
\item{...}{Passed to the manual scale.}
\item{target, size_mm, output, group_titles, print_mm}{As in \code{style_plot}: the final size the plot is fitted to.}
\item{groups}{Group names.}
}
\value{\code{project_theme} returns the theme as a list; the scales return ggplot2 scales; \code{restyle} returns the styled plot;
\code{group_colours} returns a named colour vector.}
\details{\code{restyle} gives each group the colour \code{cellstyle.json} names for it, else the colour it got in an
earlier figure of this R session, else the next free colour; a colour scale the plot already sets is kept.
Axes and legends whose groups an order list of \code{cellstyle.json} names all take that order, unless a factor
sets its own. The plot is then fitted to its final size (see \code{fit_to_size}).}
