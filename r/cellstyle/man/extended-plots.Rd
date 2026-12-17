\name{forest_plot}
\alias{forest_plot}
\title{Display supplied estimates}
\usage{
forest_plot(data, label, estimate, lower, upper, interval_label,
            reference = NULL, log_scale = FALSE, output = NULL)
}
\arguments{
\item{output}{Optional new PDF, PNG or SVG path.}
\item{data}{Data frame with one supplied estimate and interval per row.}
\item{label, estimate, lower, upper}{Column names giving row labels, estimates and interval bounds.}
\item{interval_label}{Description of the supplied interval, for example 95 percent confidence interval.}
\item{reference}{Optional numeric reference line, for example one for ratios.}
\item{log_scale}{Use a logarithmic x axis for positive values.}
}
\value{An editable ggplot object.}
\description{Display supplied estimates in their original order. Forest plots preserve the supplied estimates and interval limits.}
