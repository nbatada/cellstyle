\name{direct_labels}
\alias{direct_labels}
\alias{group_axis}
\alias{counts_under}
\title{Name series on the data, group ticks and line up counts under the axis}
\description{What NEJM's art department does by hand. \code{direct_labels} replaces a colour or fill legend with each
series' name beside its line end or beside the last bar of a stack, level with its segment; crowded names move apart
only as far as needed and are joined to their data by a leader. Point groups are named at their middle.
\code{group_axis} names groups of ticks under the tick labels, each over a line spanning its ticks.
\code{counts_under} lines counts up under the ticks, below the axis title: N per group or the number at risk.}
\usage{
direct_labels(plot, max_series = 6)
group_axis(plot, groups, axis = c("x", "y"))
counts_under(plot, counts, title = NULL, colours = NULL)
}
\arguments{
\item{plot}{A ggplot.}
\item{max_series}{The legend is kept when it names more series than this.}
\item{groups}{One group per tick in axis order, or a vector named by tick. Call again for an outer level.}
\item{axis}{The axis whose ticks are grouped.}
\item{counts}{A vector named by x tick for one row, or a matrix with one row per series (named on the left, in the
series' colour) and one column per x tick. On a numeric axis the columns are breaks of the x scale.}
\item{title}{A first line such as "No. at risk"; for one row it names the row.}
\item{colours}{Colours for row names, by name; rows named like a series take its colour.}
}
\value{The ggplot. Group names and counts are drawn by the x axis guide at the theme's tick text size, so they
follow a later \code{restyle}.}
\details{Python has the same functions: \code{cs.direct_labels}, \code{cs.group_axis}, \code{cs.counts_under}.}
