library(cellstyle)
library(ggplot2)
# restyle writes the colours it picks to cellstyle.json in the working directory: use a fresh one.
work <- tempfile(); dir.create(work); setwd(work)
fills <- function(p) toupper(ggplot_build(p)$data[[1]]$fill)

# An explicit palette is kept.
d <- data.frame(g = c("a", "b", "c"), n = 1:3)
own <- restyle(ggplot(d, aes(g, n, fill = g)) + geom_col() + scale_fill_manual(values = c(a = "red", b = "blue", c = "green")))
stopifnot(identical(fills(own), toupper(c("red", "blue", "green"))))

# A group keeps its colour in a later figure that shows only some of the groups.
first <- restyle(ggplot(d, aes(g, n, fill = g)) + geom_col())
later <- restyle(ggplot(d[2:3, ], aes(g, n, colour = g)) + geom_point())
stopifnot(length(unique(fills(first))) == 3L,
          identical(toupper(ggplot_build(later)$data[[1]]$colour), fills(first)[2:3]))

# cellstyle.json sets the order of an axis whose names it lists.
if (requireNamespace("jsonlite", quietly = TRUE)) {
  folder <- tempfile(); dir.create(folder)
  writeLines('{"order": {"response": ["CR", "PR", "SD", "PD"]}}', file.path(folder, "cellstyle.json"))
  ordered <- restyle(ggplot(data.frame(r = c("PD", "SD", "PR"), n = 1:3), aes(r, n)) + geom_col(), path = file.path(folder, "cellstyle.json"))
  stopifnot(identical(ggplot_build(ordered)$layout$panel_params[[1]]$x$get_labels(), c("PR", "SD", "PD")))
}

# Tick labels rotate only when they collide at the final size.
short <- restyle(ggplot(d, aes(g, n)) + geom_col())
stopifnot(is.null(short$theme$axis.text.x.bottom))
long <- data.frame(g = c("CD14+ Monocytes", "FCGR3A+ Monocytes", "Dendritic cells", "Megakaryocytes", "CD4 T cells", "NK cells"), n = 1:6)
rotated <- restyle(ggplot(long, aes(g, n)) + geom_col())
stopifnot(rotated$theme$axis.text.x.bottom$angle == 45)
stopifnot(is.null(restyle(ggplot(long, aes(g, n)) + geom_col(), size_mm = c(250, 60))$theme$axis.text.x.bottom))

# A fill that repeats the x axis gets no legend; a long legend is wrapped to fit.
stopifnot(identical(restyle(ggplot(long, aes(g, n, fill = g)) + geom_col())$guides$guides$fill, "none"))
u <- data.frame(x = rnorm(400), y = rnorm(400), cluster = sample(sprintf("cluster %02d", 1:18), 400, TRUE))
umap <- restyle(ggplot(u, aes(x, y, colour = cluster)) + geom_point(size = .3))
stopifnot(identical(umap$guides$guides$colour$params$override.aes$size, 2))
grDevices::pdf(NULL, 90 / 25.4, 60 / 25.4)
g <- ggplotGrob(umap)
box <- g$grobs[[which(g$layout$name == paste0("guide-box-", umap$theme$legend.position %||% "right"))]]
stopifnot(grid::convertHeight(grid::grobHeight(box), "mm", TRUE) <= 60, grid::convertWidth(grid::grobWidth(box), "mm", TRUE) <= 90)
invisible(grDevices::dev.off())

# Slides: 18 pt base at 300 x 150 mm.
slide <- restyle(ggplot(d, aes(g, n)) + geom_col(), target = "slide")
stopifnot(identical(attr(slide, "cellstyle_size_mm"), c(width = 300, height = 150)),
          calc_element("axis.title.x", theme_get() + slide$theme)$size == 18)

# Embedding axes are dropped; names drawn in the data become small, bold and haloed, move apart, and replace the legend.
centres <- aggregate(cbind(x, y) ~ cluster, u, mean)
named <- restyle(ggplot(u, aes(x, y)) + geom_point(aes(colour = cluster)) + geom_text(data = centres, aes(label = cluster)) +
                 labs(x = "UMAP1", y = "UMAP2"))
stopifnot(inherits(calc_element("axis.text.x.bottom", theme_get() + named$theme), "element_blank"),
          inherits(calc_element("axis.line.x.bottom", theme_get() + named$theme), "element_blank"),
          inherits(calc_element("axis.title.x.bottom", theme_get() + named$theme), "element_blank"),
          abs(named$layers[[2]]$aes_params$size * .pt - 5.22) < .01)
if (requireNamespace("ggrepel", quietly = TRUE)) stopifnot(inherits(named$layers[[2]]$geom, "GeomTextRepel"),
  identical(named$layers[[2]]$aes_params$fontface, "bold"), identical(named$guides$guides$colour, "none"))

# Points too fine to fill an embedding are enlarged, and each layer keeps its own geom.
fine <- restyle(ggplot(u, aes(x, y)) + geom_point(aes(colour = cluster), size = .01) + geom_text(data = centres, aes(label = cluster), check_overlap = TRUE) +
                geom_text(data = centres, aes(label = cluster), check_overlap = TRUE) + labs(x = "UMAP1", y = "UMAP2"))
stopifnot(inherits(fine$layers[[1]]$geom, "GeomPoint"), fine$layers[[1]]$aes_params$size > .01,
          inherits(fine$layers[[2]]$geom, "GeomText"), !is.na(ggplot_build(fine)$data[[1]]$size[1]))

# A one-panel patchwork (as Seurat returns) is restyled like the plot inside it.
wrapped <- ggplot(d, aes(g, n)) + geom_col()
wrapped$patches <- list(plots = list())
class(wrapped) <- c("patchwork", class(wrapped))
stopifnot(!inherits(restyle(wrapped), "patchwork"))

# Explicit discrete palettes, computed labels and mapped text colour and size are all kept.
hue <- restyle(ggplot(d, aes(g, n, fill = g)) + geom_col() + scale_fill_discrete(type = c("red", "blue", "green")))
stopifnot(identical(fills(hue), toupper(c("red", "blue", "green"))))
counted <- restyle(ggplot(d, aes(g)) + geom_bar() + geom_text(stat = "count", aes(label = after_stat(count))))
stopifnot(identical(ggplot_build(counted)$data[[2]]$label, c(1, 1, 1)))
coloured <- restyle(ggplot(d, aes(n, n, label = g, colour = g, size = n)) + geom_text())
built <- ggplot_build(coloured)$data[[1]]
stopifnot(length(unique(built$colour)) == 3L, length(unique(built$size)) == 3L)

# A legend hidden on the scale stays hidden; parsed labels stay parsed.
hidden <- restyle(ggplot(u, aes(x, y, colour = cluster)) + geom_point(size = .3) + scale_colour_discrete(guide = "none"))
stopifnot(!any(grepl("guide-box", ggplotGrob(hidden)$layout$name[!vapply(ggplotGrob(hidden)$grobs, inherits, logical(1), "zeroGrob")])))
parsed <- restyle(ggplot(data.frame(x = 1:2, y = 1:2, l = c("italic(TP53)", "alpha")), aes(x, y, label = l)) + geom_text(parse = TRUE))
stopifnot(isTRUE(parsed$layers[[1]]$geom_params$parse))

# A legend set up on the scale keeps its settings; groups past the fixed palette never share a colour.
keyed <- restyle(ggplot(u, aes(x, y, colour = cluster)) + geom_point(size = .3) +
                 scale_colour_discrete(guide = guide_legend(reverse = TRUE, override.aes = list(shape = 17))))
stopifnot(isTRUE(keyed$guides$guides$colour$params$reverse), identical(keyed$guides$guides$colour$params$override.aes$shape, 17))
many <- unlist(lapply(1:30, function(i) group_colours(paste0("extra group ", i))))
stopifnot(!anyDuplicated(toupper(many)))

# Styling does not change the plot it was given; factor group names are looked up by name.
original <- ggplot(d, aes(n, n, label = g)) + geom_text(check_overlap = TRUE)
invisible(restyle(original))
stopifnot(is.null(original$layers[[1]]$aes_params$size))
stopifnot(identical(group_colours(factor(c("b", "c"))), group_colours(c("b", "c"))))

# Groups made by a layer's data function are left to ggplot2; repelled labels are never dropped.
made <- restyle(ggplot(d, aes(n, n, colour = g)) + geom_point(data = function(x) transform(x, g = paste0(g, "_new"))))
stopifnot(!any(ggplot_build(made)$data[[1]]$colour == "#BDBDBD"))
crowd <- restyle(ggplot(data.frame(x = 1, y = 1, l = letters), aes(x, y, label = l)) + geom_text())
stopifnot(is.infinite(crowd$layers[[1]]$geom_params$max.overlaps))
if (requireNamespace("jsonlite", quietly = TRUE)) {
  free <- restyle(ggplot(data.frame(r = c("PD", "SD", "PR"), n = 1:3, f = c("a", "a", "b")), aes(r, n)) + geom_col() +
                  facet_wrap(~f, scales = "free_x"), path = file.path(folder, "cellstyle.json"))
  stopifnot(identical(ggplot_build(free)$layout$panel_params[[2]]$x$get_labels(), "PR"))
}

# Each axis keeps its own project order when only one axis is covered.
if (requireNamespace("jsonlite", quietly = TRUE)) {
  tiles <- restyle(ggplot(data.frame(r = c("PD", "PR"), g = c("u", "v")), aes(r, g)) + geom_tile(), path = file.path(folder, "cellstyle.json"))
  stopifnot(identical(ggplot_build(tiles)$layout$panel_params[[1]]$x$get_labels(), c("PR", "PD")))
}

# Missing groups stay on an ordered axis; text sized in points is left alone.
if (requireNamespace("jsonlite", quietly = TRUE)) {
  gaps <- restyle(ggplot(data.frame(r = c("PR", NA), n = 1:2), aes(r, n)) + geom_col(), path = file.path(folder, "cellstyle.json"))
  stopifnot(nrow(ggplot_build(gaps)$data[[1]]) == 2L)
  greyed <- restyle(ggplot(data.frame(x = 1:3, y = 1:3, r = c("PR", "PD", NA)), aes(x, y, colour = r)) + geom_point(),
                    path = file.path(folder, "cellstyle.json"))
  stopifnot(anyNA(ggplot_build(greyed)$plot$scales$get_scales("colour")$get_breaks()))
}
pts <- restyle(ggplot(data.frame(x = 1, y = 1, l = "a"), aes(x, y, label = l)) + geom_text(size = 8, size.unit = "pt"))
stopifnot(inherits(pts$layers[[1]]$geom, "GeomText"), !inherits(pts$layers[[1]]$geom, "GeomTextRepel"))

# print_mm: a canvas saved at 180 mm and printed at 90 mm gets text drawn twice as large.
big <- restyle(ggplot(d, aes(g, n)) + geom_col(), size_mm = c(180, 120), print_mm = 90)
stopifnot(calc_element("axis.title.x", theme_get() + big$theme)$size == 16)
# A dot plot's colour bar and size legend go below, each on its own row, when that leaves a bigger panel.
dots <- data.frame(g = rep(c("B cells", "CD14+ Monocytes", "CD4 T cells", "NK cells"), 3), gene = rep(c("LYZ", "CD3E", "NKG7"), each = 4),
                   avg = runif(12), pct = runif(12, 0, 100))
dotted <- restyle(ggplot(dots, aes(g, gene)) + geom_point(aes(size = pct, colour = avg)) +
                  labs(colour = "scaled average expression", size = "% cells expressing gene"), size_mm = c(70, 60))
stopifnot(identical(dotted$theme$legend.position, "bottom"), identical(dotted$theme$legend.box, "horizontal"),
          length(stats::na.omit(ggplot_build(dotted)$plot$scales$get_scales("size")$get_breaks())) <= 3)

# A computed mapping next to an ordinary one leaves the scale to ggplot2.
staged <- restyle(ggplot(d, aes(g, n, fill = g)) + geom_col() + geom_bar(aes(g, fill = stage(after_stat = factor(count))), inherit.aes = FALSE))
stopifnot(!any(unlist(lapply(ggplot_build(staged)$data, `[[`, "fill")) == "#BDBDBD"))

# Labels on several lines are measured by all their lines.
stopifnot(abs(cellstyle:::.text_mm("a\nb\nc", list(size = 8, lineheight = .9), "height") - 3 * cellstyle:::.text_mm("a", list(size = 8, lineheight = .9), "height")) < 1e-9)

# Panels are measured as drawn: fixed coordinates, free-space facets and axes on the top or right.
wide <- suppressWarnings(restyle(ggplot(data.frame(x = c(0, 100), y = c(0, 1)), aes(x, y)) + geom_point() + coord_fixed() +
                scale_y_continuous(breaks = seq(0, 1, .1)), size_mm = c(80, 60)))
stopifnot(calc_element("axis.text.y.left", theme_get() + wide$theme)$size < 6)
long <- data.frame(g = sprintf("a long group name %02d", 1:12), n = 1:12)
top <- restyle(ggplot(long, aes(g, n)) + geom_col() + scale_x_discrete(position = "top"), size_mm = c(60, 50))
stopifnot(isTRUE(calc_element("axis.text.x.top", theme_get() + top$theme)$angle > 0))
spaced <- data.frame(f = rep(c("wide", "narrow"), c(10, 2)), g = sprintf("group %02d", 1:12), n = 1)
free <- restyle(ggplot(spaced, aes(g, n)) + geom_col() + facet_grid(. ~ f, scales = "free_x", space = "free_x"), size_mm = c(70, 50))
measured <- cellstyle:::.panel_mm(free, c(70, 50))
stopifnot(max(measured$widths) / min(measured$widths) > 4)

# Installed font families not registered with pdfFonts() are measured without error where Cairo is available.
if (isTRUE(capabilities("cairo"))) restyle(ggplot(d, aes(g, n)) + geom_col() + theme(text = element_text(family = "DejaVu Sans")))

# Multi-panel figures (Seurat's VlnPlot of several features returns a patchwork) are restyled panel by panel.
if (requireNamespace("patchwork", quietly = TRUE)) {
  panel <- ggplot(data.frame(g = c("a", "b"), v = 1:2), aes(g, v, fill = g)) + geom_col()
  both <- restyle(patchwork::wrap_plots(panel, panel, ncol = 2), size_mm = c(120, 50))
  stopifnot(inherits(both, "patchwork"), identical(unname(attr(both, "cellstyle_size_mm")), c(120, 50)),
            identical(unname(attr(both$patches$plots[[1]], "cellstyle_size_mm")), c(60, 50)))
}
# Repelled labels at ggrepel's default size are set at the annotation size; a backdrop group is grey.
if (requireNamespace("ggrepel", quietly = TRUE)) {
  genes <- data.frame(x = c(-2, 0, 2), y = 1:3, sig = c("Down", "NS", "Up"), gene = c("A", "B", "C"))
  volcano <- restyle(ggplot(genes, aes(x, y, colour = sig)) + geom_point() + ggrepel::geom_text_repel(aes(label = gene)))
  stopifnot(volcano$layers[[2]]$aes_params$size < 3, "#BDBDBD" %in% toupper(ggplot_build(volcano)$data[[1]]$colour))
}
# Dots sized by a value fit one row, and the axis leaves room for the largest.
terms <- data.frame(ratio = c(.02, .05, .08), term = c("t1", "t2", "t3"), n = c(5, 15, 35))
dots <- restyle(ggplot(terms, aes(ratio, term, size = n)) + geom_point(), size_mm = c(80, 20))
stopifnot(max(dots$scales$get_scales("size")$palette(1)) < 6)
# A lone embedding coloured by groups gets their names on the data instead of a legend.
if (requireNamespace("ggrepel", quietly = TRUE)) {
  cells <- data.frame(UMAP_1 = c(stats::rnorm(50), stats::rnorm(50, 6)), UMAP_2 = stats::rnorm(100), type = rep(c("T", "B"), each = 50))
  named <- restyle(ggplot(cells, aes(UMAP_1, UMAP_2, colour = type)) + geom_point())
  stopifnot(inherits(named$layers[[2]]$geom, "GeomTextRepel"), identical(sort(named$layers[[2]]$data$label), c("B", "T")))
}
# Bars stacked to 1 are not titled "count".
filled <- restyle(ggplot(data.frame(s = c("a", "a", "b"), g = c("x", "y", "x")), aes(s, fill = g)) + geom_bar(position = "fill"))
stopifnot(identical(as.character(ggplot_build(filled)$plot$labels$y), "Proportion"))
# Names Seurat writes on an embedding (geom_text at 4 mm, DimPlot(label = TRUE)) are set at the annotation size.
if (requireNamespace("ggrepel", quietly = TRUE)) {
  at <- data.frame(UMAP_1 = c(0, 6), UMAP_2 = c(0, 0), type = c("T", "B"))
  seurat <- restyle(ggplot(cells, aes(UMAP_1, UMAP_2, colour = type)) + geom_point() +
                      geom_text(aes(label = type), data = at, size = 4, colour = "black"))
  stopifnot(seurat$layers[[2]]$aes_params$size < 3)
  # A faceted embedding is left without names; repelled labels keep a size mapped in the plot's aesthetics.
  cells$donor <- rep(c("d1", "d2"), 50)
  faceted <- restyle(ggplot(cells, aes(UMAP_1, UMAP_2, colour = type)) + geom_point() + facet_wrap(~donor))
  stopifnot(length(faceted$layers) == 1L)
  genes <- data.frame(x = 1:3, y = 1:3, gene = c("A", "B", "C"), score = 1:3)
  scored <- restyle(ggplot(genes, aes(x, y, label = gene, size = score)) + geom_point() + ggrepel::geom_text_repel())
  stopifnot(is.null(scored$layers[[2]]$aes_params$size))
}
# A colour first kept for the session only is written by a later saving call.
kept <- group_colours("Zeta", save = FALSE)
stopifnot(!file.exists("cellstyle.json") || !"Zeta" %in% names(project_theme()$colors))
suppressMessages(group_colours("Zeta"))
stopifnot(identical(unname(project_theme()$colors[["Zeta"]]), unname(kept)))
# Raw column names as titles: a legend of names loses its title, a scale and an axis get words; labs() is kept.
raw <- restyle(ggplot(data.frame(gene_ratio = c(.1, .2), padj = c(.01, .001), cl = c("a", "b")),
                      aes(gene_ratio, -log10(padj), colour = cl, size = -log10(padj))) + geom_point())
labels <- ggplot_build(raw)$plot$labels
stopifnot(is.null(labels$colour) || identical(as.character(labels$colour), ""), identical(as.character(labels$x), "Gene ratio"),
          grepl("log10 adjusted P$", as.character(labels$size)))
kept <- restyle(ggplot(data.frame(x = 1:2, y = 1:2, g = c("a", "b")), aes(x, y, colour = g)) + geom_point() + labs(colour = "Arm"))
stopifnot(identical(as.character(ggplot_build(kept)$plot$labels$colour), "Arm"))
# Dots sized by a value on a date axis keep the date axis.
dated <- restyle(ggplot(data.frame(day = as.Date("2026-01-01") + 0:4, value = 1:5, n = 1:5), aes(day, value, size = n)) + geom_point())
stopifnot(inherits(ggplot_build(dated)$layout$panel_scales_x[[1]], "ScaleContinuousDate"))
# A two-column patchwork printed at half its width is drawn as large as one plot printed at half its width.
if (requireNamespace("patchwork", quietly = TRUE)) {
  one <- ggplot(data.frame(x = 1:3, y = 1:3), aes(x, y)) + geom_point()
  pair <- restyle(patchwork::wrap_plots(one, one, ncol = 2), size_mm = c(180, 60), print_mm = 90)
  alone <- restyle(one, size_mm = c(90, 60), print_mm = 45)
  stopifnot(all.equal(pair$theme$axis.text$size %||% pair$theme$text$size, alone$theme$axis.text$size %||% alone$theme$text$size))
}
# Embeddings: names already repelled are not written twice; relabelled clusters are named as the legend shows them.
if (requireNamespace("ggrepel", quietly = TRUE)) {
  repelled <- restyle(ggplot(cells, aes(UMAP_1, UMAP_2, colour = type)) + geom_point() +
                        ggrepel::geom_text_repel(aes(label = type), data = at))
  stopifnot(length(repelled$layers) == 2L)
  relabelled <- restyle(ggplot(cells, aes(UMAP_1, UMAP_2, colour = type)) + geom_point() +
                          scale_colour_discrete(labels = c(B = "B cells", T = "T cells")))
  stopifnot(identical(sort(relabelled$layers[[2]]$data$label), c("B cells", "T cells")))
}
# Names on a reversed embedding sit on their points.
if (requireNamespace("ggrepel", quietly = TRUE)) {
  reversed <- restyle(ggplot(cells, aes(UMAP_1, UMAP_2, colour = type)) + geom_point() + scale_x_reverse())
  at_b <- reversed$layers[[2]]$data
  stopifnot(abs(at_b$x[at_b$label == "B"] - stats::median(cells$UMAP_1[cells$type == "B"])) < .5)
}
# A legend showing a subset of the groups (breaks) is left as it is.
if (requireNamespace("ggrepel", quietly = TRUE)) {
  three <- transform(cells, type = rep(c("A", "B", "C"), length.out = 100))
  subset <- restyle(ggplot(three, aes(UMAP_1, UMAP_2, colour = type)) + geom_point() +
                      scale_colour_discrete(breaks = c("A", "B"), labels = c("T cells", "B cells")))
  stopifnot(length(subset$layers) == 1L)
}
# A cell with a missing coordinate does not lose its group's name.
if (requireNamespace("ggrepel", quietly = TRUE)) {
  gap <- cells; gap$UMAP_1[1] <- NA
  holed <- suppressWarnings(restyle(ggplot(gap, aes(UMAP_1, UMAP_2, colour = type)) + geom_point()))
  stopifnot(all(is.finite(holed$layers[[2]]$data$x)))
}
# Points drawn with show.legend = FALSE are not named.
if (requireNamespace("ggrepel", quietly = TRUE)) {
  silent <- restyle(ggplot(cells, aes(UMAP_1, UMAP_2, colour = type)) + geom_point(show.legend = FALSE))
  stopifnot(length(silent$layers) == 1L)
}
# Text sized by a value keeps its size scale: dot fitting is for points.
worded <- restyle(ggplot(data.frame(x = 1:30, category = factor(1:30), gene = "G", score = 1:30), aes(x, category, label = gene, size = score)) +
                    geom_text(), size_mm = c(60, 40))
stopifnot(ggplot_build(worded)$plot$scales$get_scales("size")$palette(1) > 3)
# Unequal patchwork widths: each panel is fitted at its own width.
if (requireNamespace("patchwork", quietly = TRUE)) {
  wide <- restyle(patchwork::wrap_plots(one, one, ncol = 2, widths = c(3, 1)), size_mm = c(160, 60))
  stopifnot(isTRUE(all.equal(unname(attr(wide$patches$plots[[1]], "cellstyle_size_mm")[1]), 120)))
}
if (requireNamespace("patchwork", quietly = TRUE)) {
  flexible <- restyle(patchwork::wrap_plots(one, one, ncol = 2, widths = c(NA, 1)), size_mm = c(160, 60))
  stopifnot(inherits(flexible, "patchwork"))
}
