library(cellstyle)
library(ggplot2)
work <- tempfile(); dir.create(work); setwd(work)
codes <- function(p) vapply(check_plot(p)$diagnostics, `[[`, "", "code")
writeLines('{"colors": {"Blood": "#D55E00", "Lung": "#0072B2"}}', "cellstyle.json")
two <- data.frame(t = c("Blood", "Lung"), v = 1:2)
stopifnot("THEME_COLOUR_CONFLICT" %in% codes(ggplot(two, aes(t, v, fill = t)) + geom_col() +
                                              scale_fill_manual(values = c(Blood = "#0072B2", Lung = "#D55E00"))))
stopifnot(identical(check_plot(ggplot(two, aes(t, v, fill = t)) + geom_col() + scale_fill_project())$status, "PASS"))
stopifnot("BAR_NOT_FROM_ZERO" %in% codes(ggplot(data.frame(t = c("A", "B"), v = c(50, 52)), aes(t, v)) + geom_col() +
                                          coord_cartesian(ylim = c(45, 55))))
stopifnot("BARS_HIDE_OBSERVATIONS" %in% codes(ggplot(two, aes(t, v)) + geom_col() + geom_errorbar(aes(ymin = v - 1, ymax = v + 1))))
jet <- c("#00007F", "blue", "#007FFF", "cyan", "#7FFF7F", "yellow", "#FF7F00", "red", "#7F0000")
stopifnot("RAINBOW_COLORMAP" %in% codes(ggplot(faithful, aes(waiting, eruptions, colour = eruptions)) + geom_point() + scale_colour_gradientn(colours = jet)))
stopifnot(!length(codes(ggplot(faithful, aes(waiting, eruptions, colour = eruptions)) + geom_point() + scale_colour_viridis_c())))
stopifnot("TOO_MANY_COLOURS" %in% codes(ggplot(data.frame(g = letters[1:9]), aes(g, fill = g)) + geom_bar()))
# A P value drawn by hand over a violin of cells is flagged; over a few points it is only unverified.
cells <- data.frame(t = rep(c("Blood", "Lung"), 300), v = stats::rnorm(600))
stopifnot("P_VALUE_FROM_CELLS" %in% codes(ggplot(cells, aes(t, v)) + geom_violin() + annotate("text", x = 1.5, y = 4, label = "P = 5.8e-03")))
few <- check_plot(ggplot(cells[1:8, ], aes(t, v)) + geom_point() + annotate("text", x = 1.5, y = 4, label = "P = 0.03"))
stopifnot(identical(few$status, "PARTIAL"))
# The same donor in both groups is tested as paired.
donors <- data.frame(t = rep(c("Blood", "Lung"), 40), d = rep(paste0("P", 1:4), each = 20), v = stats::rnorm(80))
said <- tryCatch(compare_groups(ggplot(donors, aes(t, v)) + geom_point(), donors, "t", "v", unit = "d"), warning = conditionMessage)
stopifnot(grepl("tested as paired", said))
tested <- suppressWarnings(compare_groups(ggplot(donors, aes(t, v)) + geom_point(), donors, "t", "v", unit = "d"))
stopifnot(grepl("paired t-test", figure_caption(tested)))
# Many points along a numeric x are not groups of cells.
spread <- ggplot2::ggplot(data.frame(x = seq(0, 1, length.out = 300), y = stats::rnorm(300)), ggplot2::aes(x, y)) +
  ggplot2::geom_point() + ggplot2::annotate("text", x = .5, y = 3, label = "P = 0.03")
stopifnot(identical(check_plot(spread)$status, "PARTIAL"))
# A named colour equal to the project's hex value is no conflict.
named <- data.frame(t = c("Blood", "Lung"), v = 1:2)
stopifnot(!"THEME_COLOUR_CONFLICT" %in% codes(ggplot(named, aes(t, v, fill = t)) + geom_col() +
                                               scale_fill_manual(values = c(Blood = "#d55e00", Lung = rgb(0, 114, 178, maxColorValue = 255)))))
writeLines('{"colors": {"A": "#FF0000"}}', "cellstyle.json")
stopifnot(!"THEME_COLOUR_CONFLICT" %in% codes(ggplot(data.frame(t = "A", v = 1), aes(t, v, fill = t)) + geom_col() +
                                               scale_fill_manual(values = c(A = "red"))))
# Points are counted per group within each facet.
faceted <- data.frame(arm = rep(c("A", "B"), 120), feature = rep(paste0("f", 1:6), each = 40), v = stats::rnorm(240))
stopifnot(identical(check_plot(ggplot(faceted, aes(arm, v)) + geom_point() + facet_wrap(~feature) +
                                 annotate("text", x = 1.5, y = 3, label = "P = 0.03"))$status, "PARTIAL"))
