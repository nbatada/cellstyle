options(device = function(...) grDevices::pdf(NULL))
library(cellstyle)
library(ggplot2)
# Ordinary ggplot2 plots: compare_groups works on the user's own plot.
dots <- function(d, x, y) ggplot(d, aes(.data[[x]], .data[[y]])) + geom_point()
boxes <- function(d, x, y) ggplot(d, aes(.data[[x]], .data[[y]])) + geom_boxplot()

set.seed(1)
d <- data.frame(arm = factor(rep(c("Vehicle", "Low", "High"), each = 6), c("Vehicle", "Low", "High")),
                value = c(rnorm(6, 10, 2), rnorm(6, 13, 2), rnorm(6, 20, 2)))
p <- compare_groups(dots(d, "arm", "value"), d, "arm", "value", unit = "row")
s <- attr(p, "cellstyle_stats")
welch <- t.test(d$value[d$arm == "Vehicle"], d$value[d$arm == "Low"])$p.value
stopifnot(nrow(s) == 3L, isTRUE(all.equal(s$p[1], welch)), isTRUE(all.equal(s$p_adjusted, p.adjust(s$p, "holm"))),
          grepl("^Two-sided Welch's t-test with Holm adjustment for 3 comparisons; n = 6, 6 and 6", figure_caption(p)))
built <- ggplot_build(p)
stopifnot(identical(as.vector(built$layout$panel_scales_x[[1]]$get_labels()), c("Vehicle\nn = 6", "Low\nn = 6", "High\nn = 6")))

cells <- data.frame(condition = rep(c("Control", "Treated"), each = 600), donor = rep(rep(letters[1:4], each = 150), 2), score = rnorm(1200))
cells$donor <- paste0(substr(cells$condition, 1, 1), cells$donor)
base <- boxes(cells, "condition", "score")
refused <- tryCatch(compare_groups(base, cells, "condition", "score"), warning = function(w) conditionMessage(w))
stopifnot(is.character(refused), grepl("replicate of condition is not stated", refused))
# 3 donors x 10 cells per arm: few enough rows to look like replicates, still no test without unit.
few <- do.call(rbind, lapply(split(cells, cells$donor), head, 10))
few <- few[substr(few$donor, 2, 2) != "d", ]
refused <- tryCatch(compare_groups(boxes(few, "condition", "score"), few, "condition", "score"),
                    warning = function(w) conditionMessage(w))
stopifnot(is.character(refused), grepl("not stated", refused))
stated <- tryCatch(compare_groups(base, cells, "condition", "score", unit = "row"), warning = function(w) conditionMessage(w))
stopifnot(is.character(stated), grepl("although unit", stated))
per_donor <- aggregate(score ~ condition + donor, cells, mean)
tested <- compare_groups(dots(per_donor, "condition", "score"), cells, "condition", "score", unit = "donor")
stopifnot(attr(tested, "cellstyle_stats")$n_a == 4L, grepl("donor", figure_caption(tested)))

x <- runif(25, 0, 10)
f <- quantitative_scatter(data.frame(time = x, signal = 3 * x + rnorm(25, 0, 2)), "time", "signal", fit = TRUE)
stopifnot(attr(f, "cellstyle_stats")$r_squared > .8, grepl("slope", figure_caption(f)))

m <- matrix(rnorm(400), 10, 40, dimnames = list(paste0("S", 1:10), paste0("g", 1:40)))
m[1:5, 1:10] <- m[1:5, 1:10] + 4
meta <- data.frame(condition = rep(c("A", "B"), each = 5), row.names = rownames(m))
pc <- pca_plot(m, meta, colour = "condition")
ratio <- attr(pc, "cellstyle_pca")$variance_ratio
stopifnot(identical(pc$labels$x, sprintf("PC1 (%.0f%% of variance)", 100 * ratio[1])), isTRUE(pc$coordinates$ratio == 1))

terms <- c("positive regulation of T cell activation (GO:0050870)", "ribosome biogenesis (GO:0042254)",
           "antigen processing and presentation of exogenous peptide antigen via MHC class II (GO:0019886)")
e <- data.frame(Description = terms, GeneRatio = c("12/200", "30/200", "8/200"), p.adjust = c(1e-6, 1e-3, 1e-9), Count = c(12, 30, 8))
dot <- enrichment_dotplot(e, "Description", "GeneRatio", p = "p.adjust", size = "Count")
labels <- ggplot_build(dot)$layout$panel_scales_y[[1]]$get_labels()
stopifnot(length(labels) == 3L, all(lengths(strsplit(labels, "\n")) <= 2L), any(grepl("pos. reg. of", labels)))

if (requireNamespace("ComplexHeatmap", quietly = TRUE) && requireNamespace("circlize", quietly = TRUE)) {
  h <- matrix(rnorm(180), 20, 9, dimnames = list(paste0("G", 1:20), paste0("S", 1:9)))
  a <- data.frame(subtype = rep(c("X", "Y", "Z"), each = 3), mutant = rep(c(TRUE, FALSE, TRUE), 3), age = 31:39,
                  sex = rep(c("F", "M", "F"), 3), row.names = colnames(h))
  heat <- annotated_heatmap(h, col_annot = a, split = "subtype", zscore = "rows", cluster = TRUE, label_rows = c("G3", "G9"))
  stopifnot(inherits(heat, "Heatmap"), identical(names(heat@top_annotation@anno_list), c("mutant", "age", "sex")))
}

ordered <- data.frame(group = rep(c("b", "a"), each = 5), value = c(1:5, 11:15))
shown <- ggplot2::ggplot(ordered, ggplot2::aes(group, value)) + ggplot2::geom_point() +
  ggplot2::scale_x_discrete(limits = c("a", "b"))
compared <- compare_groups(shown, ordered, "group", "value", unit = "row")
stopifnot(identical(ggplot2::layer_scales(compared)$x$get_limits(), c("a", "b")))

flat <- data.frame(group = rep(c("a", "b"), each = 3), value = 0)
base <- ggplot2::ggplot(flat, ggplot2::aes(group, value)) + ggplot2::geom_point()
skipped <- tryCatch(compare_groups(base, flat, "group", "value", unit = "row"), warning = function(w) conditionMessage(w))
stopifnot(grepl("do not vary", skipped))
gaps <- data.frame(group = rep(c("a", "b"), each = 4), value = c(1, 2, 3, NA, 4, 5, 6, NA))
counted <- compare_groups(ggplot2::ggplot(gaps, ggplot2::aes(group, value)) + ggplot2::geom_point(), gaps, "group", "value", unit = "row")
stopifnot(all(attr(counted, "cellstyle_stats")[c("n_a", "n_b")] == 3))
two <- suppressWarnings(quantitative_scatter(data.frame(x = c(1, 2), y = c(1, 3)), "x", "y", fit = TRUE))
stopifnot(inherits(two, "ggplot"))
if (requireNamespace("ComplexHeatmap", quietly = TRUE)) annotated_heatmap(matrix(0, 3, 3, dimnames = list(letters[1:3], LETTERS[1:3])))
# The fitted line is drawn from the reported model, so a log scale added later still shows that model.
logged <- ggplot2::ggplot_build(f + ggplot2::scale_y_log10())
line <- logged$data[[length(logged$data) - 1L]]
model <- stats::lm(signal ~ time, f$data)
stopifnot(isTRUE(all.equal(10^line$y, unname(stats::predict(model, data.frame(time = line$x))), tolerance = 1e-6)))
# Matched wells nested in donors are tested as donors, not wells.
set.seed(4)
wells <- data.frame(time = rep(c("pre", "post"), 30), donor = rep(c("a", "b", "c"), each = 20), well = rep(1:30, each = 2),
                    v = rnorm(60) + rep(c(0, 1), 30))
nested <- compare_groups(ggplot2::ggplot(wells, ggplot2::aes(time, v)) + ggplot2::geom_point(), wells, "time", "v", unit = "donor", pair = "well")
stopifnot(all(attr(nested, "cellstyle_stats")[c("n_a", "n_b")] == 3))

incomplete <- data.frame(arm = rep(c("A", "B"), each = 5), subject = c(1:5, 3:7), value = c(1, 2, 3, 4, 5, 4, 6, 9, 8, 9))
part <- compare_groups(dots(incomplete, "arm", "value"), incomplete, "arm", "value", pair = "subject")
stopifnot(attr(part, "cellstyle_stats")$n_a == 3, grepl("complete pairs tested: 3 for A vs B", figure_caption(part), fixed = TRUE))

three <- data.frame(arm = rep(c("A", "B", "C"), each = 4), value = c(1, 2, 3, 4, 5, 6, 7, 8, 2, 3, 4, 5))
limited <- dots(three, "arm", "value") + ggplot2::scale_x_discrete(limits = c("A", "B"))
shown <- suppressWarnings(compare_groups(limited, three, "arm", "value", unit = "row"))
stopifnot(nrow(attr(shown, "cellstyle_stats")) == 1, identical(ggplot2::layer_scales(shown)$x$get_limits(), c("A", "B")))

local({
  set.seed(4)
  m <- matrix(stats::rnorm(48), 8, 6, dimnames = list(paste0("S", 1:8), letters[1:6]))
  m <- cbind(m, z = 0)
  p <- pca_plot(m, scale = TRUE)
  stopifnot(!"z" %in% rownames(attr(p, "cellstyle_pca")$loadings), all(is.finite(attr(p, "cellstyle_pca")$loadings)))
})

# unit = "row" always means every row; a column named "row" makes it ambiguous and is refused.
rows <- data.frame(arm = rep(c("A", "B"), each = 6), y = c(1, 2, 4, 6, 8, 9, 2, 5, 4, 10, 9, 13))
by_row <- compare_groups(dots(rows, "arm", "y"), rows, "arm", "y", unit = "row")
stopifnot(all(attr(by_row, "cellstyle_stats")$n_a == 6L))
rows$row <- rep(c(1, 1, 2, 2, 3, 3), 2)
clash <- tryCatch(compare_groups(dots(rows, "arm", "y"), rows, "arm", "y", unit = "row"),
                  error = function(e) conditionMessage(e))
stopifnot(is.character(clash), grepl("column named", clash))
# Donors shared by other groups do not pair the groups compared.
local({
  set.seed(3)
  d <- data.frame(group = rep(c("A", "B", "C", "D"), each = 5),
                  donor = c(paste0("s", 1:5), paste0("s", 1:5), paste0("c", 1:5), paste0("d", 1:5)), value = stats::rnorm(20))
  p <- ggplot2::ggplot(d, ggplot2::aes(group, value)) + ggplot2::geom_point()
  said <- character()
  out <- withCallingHandlers(compare_groups(p, d, "group", "value", pairs = list(c("C", "D")), unit = "donor"),
                             warning = function(w) { said <<- c(said, conditionMessage(w)); invokeRestart("muffleWarning") })
  stopifnot(!any(grepl("paired", said)), nrow(attr(out, "cellstyle_stats")) == 1L)
})
