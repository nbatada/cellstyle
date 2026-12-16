# Project theme: one cellstyle.json beside the analysis keeps colours and group order the same in every
# figure of a manuscript, in R and Python. It is found by walking up from the working directory.
project_theme <- function(path = NULL) {
  if (is.null(path)) {
    folder <- normalizePath(getwd())
    repeat {
      if (file.exists(file.path(folder, "cellstyle.json"))) { path <- file.path(folder, "cellstyle.json"); break }
      if (dirname(folder) == folder) return(list())
      folder <- dirname(folder)
    }
  }
  .require_optional("jsonlite")
  theme <- jsonlite::read_json(path)
  unknown <- setdiff(names(theme), c("colors", "order", "names", "abbreviations", "labels"))
  if (length(unknown)) stop(path, ": unknown keys ", paste(unknown, collapse = ", "), call. = FALSE)
  theme$colors <- unlist(theme$colors)
  theme$order <- lapply(theme$order, unlist)
  theme
}

.project_scale <- function(scale, path, ...) {
  theme <- project_theme(path)
  known <- unique(c(unlist(theme$order, use.names = FALSE), names(theme$colors)))
  scale(values = theme$colors, breaks = function(levels) intersect(known, levels), ...)
}

scale_colour_project <- function(..., path = NULL) .project_scale(ggplot2::scale_colour_manual, path, ...)
scale_color_project <- scale_colour_project
scale_fill_project <- function(..., path = NULL) .project_scale(ggplot2::scale_fill_manual, path, ...)

# Colours for group names cellstyle.json does not name, in this order; the same list as Python's. New colours are
# written to cellstyle.json (the one in force, else a new one in the working directory) so later scripts, in R or
# Python, reuse them; if it cannot be written they hold for this session. Backdrop groups ("NS", "Other") get grey.
.session <- new.env()
.palette <- c("#0072B2", "#D55E00", "#009E73", "#E69F00", "#56B4E9", "#CC79A7", "#882255", "#332288",
              "#44AA99", "#999933", "#AA4499", "#117733", "#E31A1C", "#6A3D9A", "#B15928", "#1F78B4",
              "#33A02C", "#FF7F00", "#661100", "#6699CC", "#DDCC77", "#FB9A99", "#A6CEE3", "#CAB2D6")
.background <- "^(ns|n\\.s\\.|not ?significant|non-?significant|other|others|none|unassigned|unknown|rest|background)$"

group_colours <- function(groups, path = NULL, save = TRUE) {
  groups <- as.character(groups)
  named <- project_theme(path)$colors
  known <- c(named, .session$colours[setdiff(names(.session$colours), names(named))])
  # New groups take colours in sorted (C locale) order, as in Python: the same names get the same colours
  # whatever order a plot lists them in.
  new <- sort(setdiff(groups, names(known)), method = "radix")
  if (length(new)) {
    grey <- grepl(.background, new, ignore.case = TRUE)
    free <- .palette[!.palette %in% toupper(known)]
    # Past the fixed palette, golden-angle hues: each new group gets a hue no earlier group has.
    if (length(free) < sum(!grey))
      free <- c(free, grDevices::hcl(((length(known) + seq_len(sum(!grey) - length(free))) * 137.508) %% 360, 90, 55))
    added <- stats::setNames(character(length(new)), new)
    added[grey] <- "#BDBDBD"
    added[!grey] <- free[seq_len(sum(!grey))]
    .session$colours <- c(.session$colours, added)
    known <- c(known, added)
  }
  # Saved: every requested colour the file does not hold yet, also one picked earlier with save = FALSE.
  unsaved <- setdiff(unique(groups), names(named))
  if (save && length(unsaved)) .save_colours(known[unsaved], path)
  known[groups]
}

.project_path <- function(path = NULL) {
  if (!is.null(path)) return(path)
  folder <- normalizePath(getwd())
  repeat {
    if (file.exists(file.path(folder, "cellstyle.json"))) return(file.path(folder, "cellstyle.json"))
    if (dirname(folder) == folder) return(file.path(getwd(), "cellstyle.json"))
    folder <- dirname(folder)
  }
}

.save_colours <- function(added, path) {
  if (!requireNamespace("jsonlite", quietly = TRUE)) return(invisible())
  path <- .project_path(path)
  saved <- tryCatch({
    theme <- if (file.exists(path)) jsonlite::read_json(path) else list()
    theme$colors <- utils::modifyList(as.list(theme$colors), as.list(added))
    jsonlite::write_json(theme, path, auto_unbox = TRUE, pretty = TRUE)
    TRUE
  }, error = function(e) FALSE, warning = function(w) FALSE)
  if (saved) message("cellstyle saved colours for ", paste(names(added), collapse = ", "), " to ", path,
                     ", so every later figure and script (R or Python) uses them; edit the file to change them.")
  else warning("cellstyle could not save colours to ", path, ": they hold for this session only.", call. = FALSE)
}

.mapped_groups <- function(plot, aesthetic) {
  values <- list()
  for (i in 0:length(plot$layers)) {
    quo <- if (i) plot$layers[[i]]$mapping[[aesthetic]] else plot$mapping[[aesthetic]]
    if (i && is.null(quo) && isTRUE(plot$layers[[i]]$inherit.aes)) quo <- plot$mapping[[aesthetic]]
    if (i && isTRUE(plot$layers[[i]]$cellstyle_direct)) next  # names direct_labels() wrote, coloured by hand
    if (i && is.function(plot$layers[[i]]$data)) return(NULL)
    data <- if (i && is.data.frame(plot$layers[[i]]$data)) plot$layers[[i]]$data else plot$data
    if (is.null(quo) || !is.data.frame(data)) next
    value <- tryCatch(rlang::eval_tidy(quo, data), error = function(e) NULL)
    if (is.character(value) || is.factor(value) || is.logical(value)) values[[length(values) + 1L]] <- value
    else return(NULL)  # numeric, or computed by a stat: the groups are not known here
  }
  if (!length(values)) return(NULL)
  levels <- unique(unlist(lapply(values, function(v) if (is.factor(v)) levels(droplevels(v)) else sort(unique(as.character(v))))))
  ordered <- all(vapply(values, function(v) !is.factor(v) || identical(levels(v), sort(levels(v))), logical(1)))
  list(levels = levels[!is.na(levels)], alphabetical = ordered)
}

.user_scale <- function(plot, aesthetic) !is.null(plot$scales$get_scales(aesthetic))

# The project order for these groups: the first order list in cellstyle.json naming them all, unless a factor
# already puts them in a deliberate (non-alphabetical) order.
.project_order <- function(groups, theme) {
  if (!groups$alphabetical) return(NULL)
  for (order in theme$order) if (all(groups$levels %in% order)) return(intersect(order, groups$levels))
  NULL
}

# Restyle an existing ggplot in one call: the cellstyle look for a paper or a slide at its final size, the same
# colour and order for each group in every figure (cellstyle.json first, then colours kept for the session),
# and tick labels and legends fitted to that size. A colour scale the plot already sets is kept.
restyle <- function(plot, target = c("paper", "slide"), size_mm = NULL, output = NULL, group_titles = FALSE, path = NULL,
                    print_mm = NULL) {
  if (!inherits(plot, "ggplot")) stop("plot must be a ggplot.", call. = FALSE)
  target <- match.arg(target)
  # Seurat returns a single plot wrapped as a one-panel patchwork.
  if (inherits(plot, "patchwork") && !length(plot$patches$plots)) plot <- .unpatched(plot)
  if (inherits(plot, "patchwork")) return(.restyle_patchwork(plot, target, size_mm, output, group_titles, path, print_mm))
  theme <- project_theme(path)
  for (aesthetic in c("colour", "fill")) {
    groups <- .mapped_groups(plot, aesthetic)
    if (is.null(groups) || !length(groups$levels) || .user_scale(plot, aesthetic)) next
    scale <- if (aesthetic == "colour") ggplot2::scale_colour_manual else ggplot2::scale_fill_manual
    order <- .project_order(groups, theme)
    plot <- plot + scale(values = group_colours(groups$levels, path), breaks = if (is.null(order)) ggplot2::waiver() else
                           local({ fixed <- order; function(levels) c(intersect(fixed, levels), levels[is.na(levels)]) }),
                         na.value = "#BDBDBD")
  }
  for (aesthetic in c("x", "y")) {
    groups <- .mapped_groups(plot, aesthetic)
    if (is.null(groups) || !is.null(plot$scales$get_scales(aesthetic))) next
    order <- .project_order(groups, theme)
    # A limits function keeps free facet scales free: each panel shows its own groups, in project order.
    if (!is.null(order)) plot <- plot + (if (aesthetic == "x") ggplot2::scale_x_discrete else ggplot2::scale_y_discrete)(
      limits = local({ fixed <- order; function(levels) c(intersect(fixed, levels), levels[is.na(levels)]) }))
  }
  # Bars stacked to 1 (position = "fill") keep ggplot2's "count" title, which their 0-1 axis contradicts.
  if (any(vapply(plot$layers, function(l) inherits(l$position, "PositionFill"), logical(1))) &&
      identical(as.character(ggplot2::ggplot_build(plot)$plot$labels$y), "count")) plot <- plot + ggplot2::labs(y = "Proportion")
  # Titles that are raw column names ("cl", "-log10(padj)") read as code: a legend of names needs no title,
  # a scale gets its name in words. A title the plot sets (labs(), name =) is kept; cellstyle.json names win.
  built <- ggplot2::ggplot_build(plot)
  for (a in c("colour", "fill", "size", "shape", "alpha", "x", "y")) {
    scale <- built$plot$scales$get_scales(a)
    title <- built$plot$labels[[a]]
    if (is.null(scale) || (a %in% c("x", "y") && scale$is_discrete()) || !is.null(plot$labels[[a]]) || !inherits(scale$name, "waiver") || !is.character(title) ||
        length(title) != 1L || grepl(" ", title)) next
    words <- theme$names[[title]] %||% if (scale$is_discrete()) NULL else .readable_title(title)
    plot <- plot + do.call(ggplot2::labs, stats::setNames(list(words), a))
  }
  style_plot(plot, size_mm = size_mm, output = output, group_titles = group_titles, target = target, print_mm = print_mm)
}

.unpatched <- function(plot) {
  plot$patches <- NULL
  class(plot) <- setdiff(class(plot), "patchwork")
  plot
}

# A multi-panel figure (patchwork, Seurat's VlnPlot or FeaturePlot of several features): each panel is restyled
# at the size of its cell in the layout, and the layout is kept.
.restyle_patchwork <- function(plot, target, size_mm, output, group_titles, path, print_mm) {
  layout <- plot$patches$layout
  n <- length(plot$patches$plots) + 1L
  dims <- if (!is.null(layout$design)) c(max(layout$design$b), max(layout$design$r)) else {
    ncol <- layout$ncol %||% if (is.null(layout$nrow)) ceiling(sqrt(n)) else ceiling(n / layout$nrow)
    c(layout$nrow %||% ceiling(n / ncol), ncol)
  }
  if (is.null(size_mm)) size_mm <- if (target == "slide") c(300, 150) else c(min(180, 90 * dims[2]), 60 * dims[1])
  # Each panel is fitted at the size it gets: its share of the layout's widths and heights over the cells it spans.
  # Flexible (NA) and unit weights count as one share each.
  weights <- function(w, k) {
    w <- if (is.numeric(w) && !inherits(w, "unit")) rep_len(w, k) else rep(1, k)
    replace(w, !is.finite(w) | w <= 0, 1)
  }
  w <- weights(layout$widths, dims[2])
  h <- weights(layout$heights, dims[1])
  areas <- if (!is.null(layout$design)) layout$design else {
    k <- seq_len(n) - 1L
    byrow <- !isFALSE(layout$byrow)
    row <- if (byrow) k %/% dims[2] + 1L else k %% dims[1] + 1L
    col <- if (byrow) k %% dims[2] + 1L else k %/% dims[1] + 1L
    data.frame(t = row, l = col, b = row, r = col)
  }
  one <- function(p, i) {
    if (!inherits(p, "ggplot") || inherits(p, "spacer")) return(p)
    a <- areas[min(i, nrow(areas)), ]
    share <- c(sum(w[a$l:a$r]) / sum(w), sum(h[a$t:a$b]) / sum(h))
    restyle(p, target, as.numeric(size_mm) * share, NULL, group_titles, path,
            if (!is.null(print_mm)) print_mm * share[seq_along(print_mm)])
  }
  patches <- plot$patches
  patches$plots <- Map(one, patches$plots, seq_along(patches$plots))
  styled <- one(.unpatched(plot), n)
  styled$patches <- patches
  class(styled) <- class(plot)
  attr(styled, "cellstyle_size_mm") <- stats::setNames(as.numeric(size_mm), c("width", "height"))
  if (!is.null(output)) .save_plot(styled, output, size_mm)
  styled
}

# A raw column name in words: -log10(padj) -> -log10 adjusted P, gene_ratio -> Gene ratio.
.fields <- c(padj = "adjusted P", p_val_adj = "adjusted P", p.adjust = "adjusted P", pvalue = "P", p_val = "P", pvals = "P",
             pvals_adj = "adjusted P", qvalue = "q", avg_log2fc = "log2 fold change", log2foldchange = "log2 fold change",
             logfoldchanges = "log2 fold change", generatio = "Gene ratio", nes = "Normalized enrichment score")
.readable_title <- function(text) {
  log <- regmatches(text, regexec("^-log10\\((.+)\\)$", text))[[1]]
  if (length(log)) return(paste0("\u2212log10 ", .readable_title(log[2])))
  known <- .fields[tolower(text)]
  if (!is.na(known)) return(unname(known))
  words <- gsub("[_.]+", " ", text)
  paste0(toupper(substring(words, 1, 1)), substring(words, 2))
}
