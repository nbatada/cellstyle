options(device = function(...) grDevices::pdf(NULL))
library(cellstyle)
cells <- data.frame(clone = rep(c("A", "B", "C", "D"), c(8, 6, 4, 2)), arm = strsplit("xxxxxxyyyyyyxxyyxyxy", "")[[1]],
                    donor = rep(c("p", "q"), 10), time = rep(c("d0", "d7"), 10), solo = c(TRUE, rep(FALSE, 19)))
p <- honeycomb(cells, "clone", "arm", balance = NULL, replicate = "donor", outline = "solo", mark = "shared", label = 2)
built <- ggplot2::ggplot_build(p)
stopifnot(length(unique(built$data[[1]]$group)) == 22, length(unique(built$data[[1]]$fill)) == 4,
          grepl("x 10, y 10", figure_caption(p)), grepl("Shades within a colour: donor p, q", figure_caption(p)))
scaled <- honeycomb(cells[-(1:4), ], "clone", "arm", label = 0)
stopifnot(grepl("Scaled to 6 cells each", figure_caption(scaled)))
bias <- ggplot2::ggplot_build(honeycomb(cells, "clone", "arm", arrange = "bias", balance = NULL, label = 0))$data[[1]]
stopifnot(mean(bias$x[bias$group <= 8]) < mean(bias$x[bias$group > 14]))
stopifnot(inherits(try(honeycomb(cells, "clone", "arm", min_size = 100), silent = TRUE), "try-error"))
faceted <- honeycomb(cells, "clone", "arm", facet = "time", arrange = c(A = "one", B = "two"), label = 0)
stopifnot(nlevels(ggplot2::ggplot_build(faceted)$data[[1]]$PANEL) == 2)
numeric <- ggplot2::ggplot_build(honeycomb(data.frame(g = c("A", "A"), v = c(0, 10), o = c(TRUE, FALSE)), "g", "v", outline = "o", min_size = 1))$data[[1]]
stopifnot(unique(numeric$fill[numeric$linewidth > 0]) == unique(numeric$fill[numeric$group == min(numeric$group[numeric$linewidth > 0])]),
          length(unique(numeric$fill)) == 2)
single <- honeycomb(data.frame(g = c("A", "A", "B", "B", "B", "B"), arm = c("x", "y", "y", "y", "y", "y")), "g", "arm",
                    balance = "downsample", min_size = 1, label = 0)
stopifnot(grepl("Downsampled \\(seed 0\\) to 1 cells each", figure_caption(single)),
          length(unique(ggplot2::ggplot_build(single)$data[[1]]$group)) == 4)
confounded <- honeycomb(data.frame(g = rep("A", 4), arm = c("x", "x", "y", "y"), donor = c("p", "p", "q", "q")), "g", "arm",
                        replicate = "donor", balance = NULL, label = 0)
stopifnot(length(ggplot2::ggplot_build(confounded)$plot$scales$get_scales("fill")$get_breaks()) == 2)
stopifnot(inherits(try(honeycomb(cells, "clone", "arm", order = "x"), silent = TRUE), "try-error"),
          inherits(try(honeycomb(cells, "clone", "arm", palette = c(x = "#000000")), silent = TRUE), "try-error"),
          inherits(try(honeycomb(data.frame(g = "A", arm = letters[1:9]), "g", "arm", min_size = 1), silent = TRUE), "try-error"))
empty <- honeycomb(data.frame(g = rep(c("A", "B"), c(100, 2)), arm = "x", t = rep(c("x", "y"), c(100, 2))), "g", "arm",
                   facet = "t", balance = NULL, top = 1, label = 0)
stopifnot(nrow(ggplot2::ggplot_build(empty)$layout$layout) == 2)
ringed <- ggplot2::ggplot_build(honeycomb(data.frame(g = rep(c("A", "B"), each = 4), arm = rep(c("x", "y"), 4), t = rep(c("x", "y"), each = 4)),
                                          "g", "arm", facet = "t", balance = NULL, mark = list(Known = "A"), label = 0))$data[[2]]
stopifnot(length(unique(ringed$PANEL)) == 1)
