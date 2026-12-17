\name{paired_distribution}
\alias{paired_distribution}
\title{Show paired observations}
\description{Display supplied paired measurements with the median and interquartile range.}
\usage{
paired_distribution(data, pair, x, y, order = NULL, output = NULL)
}
\arguments{
\item{data}{Data frame with one row per observation.}
\item{x,y}{Names of the group and finite numeric measurement columns.}
\item{pair}{Name of the subject identifier. A subject may have at most one row per condition. Lines connect observed adjacent conditions within each subject.}
\item{order}{Ordered conditions. An ordered factor or explicit order is recommended for visits.}
\item{output}{Optional new PDF, PNG or SVG path.}
}
\value{An editable ggplot object.}
