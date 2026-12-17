options(device = function(...) grDevices::pdf(NULL))
library(cellstyle)
library(ggplot2)

d <- data.frame(contrast = c("B","A"), ratio = c(2,1), lo = c(1.1,.8), hi = c(3,1.2))
p <- ggplot_build(forest_plot(d, "contrast","ratio","lo","hi","95% CI", 1, TRUE))
stopifnot(all.equal(p$data[[2]]$x, log10(d$lo)), all.equal(p$data[[2]]$xend, log10(d$hi)))
visits <- data.frame(person = c(1,1,1,2,2), visit = c("A","B","C","A","C"), y = 1:5)
paired <- ggplot_build(paired_distribution(visits, "person","visit","y", order = c("A","B","C")))
stopifnot(nrow(paired$data[[1]]) == 2L, nrow(paired$data[[2]]) == 5L)

dated_visits <- data.frame(person = c(1, 1, 1),
                           visit = as.Date(c("2026-03-01", "2026-01-01", "2026-02-01")),
                           y = c(3, 1, 2))
dated <- ggplot_build(paired_distribution(dated_visits, "person", "visit", "y"))
stopifnot(identical(dated$layout$panel_params[[1]]$x$get_labels(),
                    c("2026-01-01", "2026-02-01", "2026-03-01")),
          identical(as.numeric(dated$data[[1]]$y), c(1, 2)),
          identical(as.numeric(dated$data[[1]]$yend), c(2, 3)))
