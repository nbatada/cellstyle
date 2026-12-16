library(cellstyle)
library(ggplot2)

error_matches <- function(expr, pattern) {
  message <- tryCatch({ force(expr); NULL }, error = conditionMessage)
  stopifnot(!is.null(message), grepl(pattern, message))
}
texts <- function(grob) {
  found <- character()
  walk <- function(g) {
    if (inherits(g, "text")) found <<- c(found, as.character(g$label))
    for (child in c(g$children, g$grobs)) walk(child)
  }
  walk(grob)
  found
}

# Spread keeps order, keeps neighbours a gap apart, and moves lone values not at all.
s <- cellstyle:::.spread(c(10, 10.5, 11, 30), 2)
stopifnot(all(diff(s$at[1:3]) >= 2 - 1e-9), s$at[4] == 30, abs(mean(s$at[1:3]) - 10.5) < 1e-9,
          identical(s$run, c(1L, 1L, 1L, 2L)))

lines <- data.frame(x = rep(1:3, 3), y = c(0, 1, 2, 0, 1.1, 2.05, 0, 2, 6), arm = rep(c("Low", "Mid", "High"), each = 3))
p <- direct_labels(ggplot(lines, aes(x, y, colour = arm)) + geom_line())
stopifnot(identical(p$guides$guides$colour, "none"), isTRUE(p$layers[[2]]$cellstyle_direct),
          identical(sort(p$layers[[2]]$data$label), c("High", "Low", "Mid")),
          all(p$layers[[2]]$data$x == 3))
grDevices::pdf(NULL)
drawn <- texts(grid::grid.force(ggplotGrob(p)))
grDevices::dev.off()
stopifnot(all(c("High", "Low", "Mid") %in% drawn))
# restyle() sets the names at the legend size they stand in for.
r <- restyle(p, size_mm = c(80, 60))
stopifnot(abs(r$layers[[2]]$aes_params$size * .pt - calc_element("legend.text", theme_get() + r$theme)$size) < 1e-9)

stack <- data.frame(arm = rep(c("A", "B"), each = 3), level = rep(c("G1", "S", "G2M"), 2), n = c(6, 3, 1, 5, 5, 0))
b <- direct_labels(ggplot(stack, aes(arm, n, fill = level)) + geom_col())
named <- b$layers[[2]]$data
stopifnot(identical(b$guides$guides$fill, "none"), all(named$xend == max(named$xend)), nrow(named) == 3,
          named$x[named$label == "G2M"] < named$xend[1])

d <- data.frame(type = factor(c("CD4 T", "CD8 T", "NK", "B", "Mono"), levels = c("CD4 T", "CD8 T", "NK", "B", "Mono")), y = 1:5)
g <- ggplot(d, aes(type, y)) + geom_col()
g <- counts_under(group_axis(g, c("T and NK", "T and NK", "T and NK", "B", "Myeloid")),
                  c("CD4 T" = 1200, "CD8 T" = 20, NK = 30, B = 40, Mono = 50), title = "Cells")
stopifnot(inherits(g$guides$guides$x, "GuideAxisUnder"))
axis <- ggplotGrob(g)
axis <- axis$grobs[[which(axis$layout$name == "axis-b")]]
shown <- texts(axis)
stopifnot(all(c("T and NK", "B", "Myeloid", "Cells", "1,200", "50") %in% shown))
error_matches(counts_under(g, c(Plasma = 3)), "not at an x tick")
error_matches(group_axis(g, c("a", "b")), "2 groups for 5 ticks")

km <- data.frame(t = c(0, 6, 12, 0, 6, 12), s = c(100, 70, 40, 100, 50, 20), arm = rep(c("A", "B"), each = 3))
k <- ggplot(km, aes(t, s, colour = arm)) + geom_step() + scale_x_continuous(breaks = c(0, 6, 12)) + labs(x = "Months")
k <- counts_under(k, matrix(c(100, 80, 60, 100, 50, 20), 2, byrow = TRUE, dimnames = list(c("A", "B"), c(0, 6, 12))), title = "No. at risk")
shown <- texts(ggplotGrob(k))
stopifnot("Months" %in% shown, all(c("No. at risk", "A", "B", "100", "20") %in% shown))
error_matches(counts_under(k, c("3" = 1)), "set breaks")

# New groups take colours in sorted order, as in Python, whatever order the plot lists them in.
rm(list = ls(cellstyle:::.session), envir = cellstyle:::.session)
first <- group_colours(c("S", "G2M", "G1"))
rm(list = ls(cellstyle:::.session), envir = cellstyle:::.session)
stopifnot(identical(group_colours(c("G1", "G2M", "S")), first[c("G1", "G2M", "S")]))

# Long names on a crowded axis wrap first, then slant, and are cut with an ellipsis past 30% of the height.
long <- data.frame(x = factor(paste("CD4+/CD45RA+/CD25- naive T cell population", 1:10)), y = 1:10)
f <- restyle(ggplot(long, aes(x, y)) + geom_col(), size_mm = c(90, 60))
shown <- ggplot_build(f)$layout$panel_params[[1]]$x$get_labels()
stopifnot(all(endsWith(shown, "\u2026")), calc_element("axis.text.x.bottom", theme_get() + f$theme)$angle %in% c(45, 90))

# Names are written as the scale labels them.
named <- direct_labels(ggplot(lines, aes(x, y, colour = arm)) + geom_line() +
                       scale_colour_discrete(labels = c(High = "High dose", Low = "Low dose", Mid = "Mid dose")))
stopifnot(identical(sort(named$layers[[2]]$data$label), c("High dose", "Low dose", "Mid dose")))

# A missing last value and a zero segment never anchor a name.
gappy <- direct_labels(ggplot(data.frame(x = c(1:3, 1:3), y = c(1, 2, NA, 2, 3, 4), g = rep(c("a", "b"), each = 3)), aes(x, y, colour = g)) + geom_line())
ends <- gappy$layers[[2]]$data
stopifnot(identical(ends$x[ends$label == "a"], 2L) || ends$x[ends$label == "a"] == 2)
zero <- direct_labels(ggplot(data.frame(arm = c("A", "A", "B", "B"), level = c("x", "y", "x", "y"), n = c(3, 2, 5, 0)), aes(arm, n, fill = level)) + geom_col())
z <- zero$layers[[2]]$data
stopifnot(z$x[z$label == "y"] < z$xend[z$label == "y"])

# A zoomed plot keeps its legend: names beside the data would need the panel unclipped.
zoomed <- direct_labels(ggplot(lines, aes(x, y, colour = arm)) + geom_line() + coord_cartesian(xlim = c(1, 2)))
stopifnot(length(zoomed$layers) == 1L, !identical(zoomed$coordinates$clip, "off"))
# So does a flipped plot, which still draws.
flipped <- direct_labels(ggplot(lines, aes(x, y, colour = arm)) + geom_line() + coord_flip())
stopifnot(length(flipped$layers) == 1L)
invisible(ggplotGrob(flipped))

# A second call keeps the axis title the first one moved into the guide.
twice <- counts_under(k, c("0" = 1, "6" = 2, "12" = 3), title = "Events")
stopifnot("Months" %in% texts(ggplotGrob(twice)), all(c("No. at risk", "Events") %in% texts(ggplotGrob(twice))))

# Counts on a log axis are named in data units; later rows line up by tick name, not position.
lg <- ggplot(data.frame(x = c(1, 10, 100), y = 1:3), aes(x, y)) + geom_point() + scale_x_log10(breaks = c(1, 10, 100))
lg <- counts_under(lg, c("1" = 5, "10" = 6, "100" = 7))
lg <- counts_under(lg, c("100" = 70, "1" = 50, "10" = 60), title = "M")
stopifnot(identical(unname(lg$guides$guides$x$params$counts[2, ]), c(50, 60, 70)))
stopifnot(all(c("5", "50", "70") %in% texts(ggplotGrob(lg))))

# Appending rows keeps the colours earlier rows were given.
c1 <- counts_under(k, matrix(1:3, 1, dimnames = list("Arm A", c(0, 6, 12))), colours = c("Arm A" = "red"))
c2 <- counts_under(c1, matrix(4:6, 1, dimnames = list("Arm B", c(0, 6, 12))))
stopifnot(identical(c2$guides$guides$x$params$colours[["Arm A"]], "red"))

# Row names take the colour of their series when drawn, so they follow restyle's palette; given colours stay.
arms <- ggplot(data.frame(x = rep(c(0, 6, 12), 2), y = c(1, .8, .6, 1, .7, .5), arm = rep(c("Arm A", "Arm B"), each = 3)),
               aes(x, y, colour = arm)) + geom_step() + scale_x_continuous(breaks = c(0, 6, 12))
arms <- counts_under(arms, matrix(1:6, 2, dimnames = list(c("Arm A", "Arm B"), c(0, 6, 12))), colours = c("Arm B" = "#123456"))
styled <- restyle(arms)
shown <- ggplot_build(styled)$plot$scales$get_scales("colour")$map("Arm A")
params <- styled$guides$guides$x$params
stopifnot(identical(params$drawn[["Arm A"]], shown), identical(params$colours[["Arm B"]], "#123456"),
          !identical(shown, ggplot_build(arms)$plot$scales$get_scales("colour")$map("Arm A")))

# A title given by the x scale moves under the axis and is not drawn twice.
scaled <- ggplot(data.frame(t = c(0, 6, 12), s = c(1, .8, .6)), aes(t, s)) + geom_step() + scale_x_continuous("Months", breaks = c(0, 6, 12))
scaled <- counts_under(scaled, c("0" = 10, "6" = 8, "12" = 5))
shown <- texts(ggplotGrob(scaled))
stopifnot(sum(shown == "Months") == 1L, !"t" %in% shown)

# Dates as tick names keep their own columns.
dated <- ggplot(data.frame(d = as.Date(c("2020-01-01", "2020-02-01")), y = 1:2), aes(d, y)) + geom_point() +
  scale_x_date(breaks = as.Date(c("2020-01-01", "2020-02-01")))
dated <- counts_under(dated, c("2020-01-01" = 10, "2020-02-01" = 20))
stopifnot(identical(ncol(dated$guides$guides$x$params$counts), 2L), all(c("10", "20") %in% texts(ggplotGrob(dated))))

# Groups sit under their own ticks when the scale lists breaks out of order.
flipped_breaks <- ggplot(data.frame(g = c("A", "B"), y = 1:2), aes(g, y)) + geom_col() + scale_x_discrete(breaks = c("B", "A"))
flipped_breaks <- group_axis(flipped_breaks, c(A = "first", B = "second"))
find <- function(g) if (inherits(g, "text") && all(c("first", "second") %in% g$label)) list(g) else
  do.call(c, lapply(c(g$grobs, g$children), find))
named <- find(ggplotGrob(flipped_breaks))[[1]]
x <- grid::convertX(named$x, "npc", TRUE)
stopifnot(x[named$label == "first"] < x[named$label == "second"])

# After restyle, names written by direct_labels() take the series' new colours, and are not counted as groups.
named <- direct_labels(ggplot(lines, aes(x, y, colour = arm)) + geom_line())
stopifnot(identical(cellstyle:::.mapped_groups(named, "colour")$levels, c("High", "Low", "Mid")))
styled <- restyle(named)
direct <- Filter(function(layer) isTRUE(layer$cellstyle_direct), styled$layers)[[1]]
palette <- ggplot_build(styled)$plot$scales$get_scales("colour")
stopifnot(identical(unname(direct$data$colour), unname(palette$map(direct$data$group))),
          !identical(unname(direct$data$colour), unname(Filter(function(layer) isTRUE(layer$cellstyle_direct), named$layers)[[1]]$data$colour)))

# Counts need a tick that is shown.
hidden <- ggplot(data.frame(g = c("A", "B", "C"), y = 1:3), aes(g, y)) + geom_col() + scale_x_discrete(breaks = c("A", "C"))
stopifnot(inherits(tryCatch(counts_under(hidden, c(A = 1, B = 2, C = 3)), error = identity), "error"))
stopifnot(all(c("1", "3", "N") %in% texts(ggplotGrob(counts_under(hidden, c(A = 1, C = 3))))))

# A legend naming only some groups is kept; reordered breaks still name each series by its own label.
some <- direct_labels(ggplot(lines, aes(x, y, colour = arm)) + geom_line() +
  scale_colour_discrete(breaks = c("High", "Mid"), labels = c("Top", "Middle")))
stopifnot(length(some$layers) == 1L)
reordered <- direct_labels(ggplot(lines, aes(x, y, colour = arm)) + geom_line() +
  scale_colour_discrete(breaks = c("Mid", "Low", "High"), labels = c("m", "l", "h")))
d <- reordered$layers[[2]]$data
stopifnot(identical(d$label[match(c("High", "Low", "Mid"), d$group)], c("h", "l", "m")))
# More series than max_series: the legend stays, and a warning says why.
seven <- ggplot2::ggplot(data.frame(x = rep(1:2, 7), y = 1:14, s = rep(letters[1:7], each = 2)), ggplot2::aes(x, y, colour = s)) + ggplot2::geom_line()
said <- tryCatch(direct_labels(seven), warning = conditionMessage)
stopifnot(grepl("7 groups, more than max_series = 6", said))
