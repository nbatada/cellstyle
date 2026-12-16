# Fit a plot to its final size: tick labels rotate only where neighbours collide and shrink (to 5 pt) only
# where rotation is not enough; a legend too wide for the side goes below, one too tall wraps into columns,
# and small points get readable legend keys. Measured on the gtable ggplot2 would draw at size_mm.

.text_mm <- function(labels, element, what = c("width", "height")) {
  what <- match.arg(what)
  gp <- grid::gpar(fontsize = element$size, fontfamily = element$family %||% "", fontface = element$face %||% "plain")
  grobs <- lapply(as.character(labels), function(label) grid::textGrob(label, gp = gp))
  vapply(grobs, function(g) if (what == "width") grid::convertWidth(grid::grobWidth(g), "mm", TRUE)
         else grid::convertHeight(grid::unit(element$size * (element$lineheight %||% .9), "points"), "mm", TRUE), numeric(1))
}

.panel_mm <- function(plot, size_mm) {
  gt <- ggplot2::ggplotGrob(plot)
  panels <- gt$layout[grepl("^panel", gt$layout$name), , drop = FALSE]
  free <- c(size_mm[[1]] - sum(grid::convertWidth(gt$widths, "mm", TRUE)),
            size_mm[[2]] - sum(grid::convertHeight(gt$heights, "mm", TRUE)))
  panel <- free / c(length(unique(panels$l)), length(unique(panels$t)))
  ratio <- plot$coordinates$ratio %||% ggplot2::calc_element("aspect.ratio", .full_theme(plot))
  if (is.numeric(ratio) && length(ratio) == 1L && !is.na(ratio)) panel <- c(min(panel[1], panel[2] / ratio), min(panel[2], panel[1] * ratio))
  list(panel = panel, gtable = gt)
}

.full_theme <- function(plot) ggplot2::theme_get() + plot$theme

# Smallest gap between neighbouring tick labels, in mm, for labels of the given extents (widths or heights).
.tick_gap <- function(params, extents, length_mm) {
  positions <- params$break_positions()
  keep <- !is.na(positions) & !is.na(params$get_labels())
  if (sum(keep) < 2L) return(Inf)
  positions <- positions[keep] * length_mm
  extents <- extents[keep]
  o <- order(positions)
  min(diff(positions[o]) - (extents[o][-1] + extents[o][-length(o)]) / 2)
}

# A name cut to fit limit_mm with an ellipsis, ending on a whole, meaningful word when that keeps most of the room:
# Python's labelfit._shorten.
.shorten <- function(text, limit_mm, element) {
  if (.text_mm(text, element) <= limit_mm) return(text)
  line <- text
  while (nchar(line) > 1 && .text_mm(paste0(line, "\u2026"), element) > limit_mm) line <- sub("\\s+$", "", substr(line, 1, nchar(line) - 1))
  whole <- if (startsWith(text, paste0(line, " "))) line else if (grepl(" ", line)) sub(" [^ ]*$", "", line) else ""
  if (nchar(whole) >= .6 * nchar(line))
    line <- sub("(\\s+(of|in|to|the|and|by|for|via|&|reg\\.))+$", "", whole)
  paste0(line, "\u2026")
}

# The plot with the names on a discrete axis rewritten by fn (applied to the labels the scale would show).
.relabel <- function(plot, axis, fn) {
  if (is.null(plot$scales$get_scales(axis)))
    plot <- plot + (if (axis == "x") ggplot2::scale_x_discrete() else ggplot2::scale_y_discrete())
  plot$scales <- plot$scales$clone()
  i <- which(vapply(plot$scales$scales, function(s) axis %in% s$aesthetics, logical(1)))[1]
  old <- plot$scales$scales[[i]]
  new <- old$clone()
  given <- old$labels
  new$labels <- function(breaks) fn(as.character(
    if (inherits(given, "waiver")) breaks else if (is.function(given)) given(breaks)
    else if (!is.null(names(given))) ifelse(breaks %in% names(given), given[as.character(breaks)], breaks) else given))
  plot$scales$scales[[i]] <- new
  plot
}

.fit_axis <- function(plot, size_mm, axis, min_pt) {
  measured <- .panel_mm(plot, size_mm)
  name <- if (axis == "x") "axis.text.x.bottom" else "axis.text.y.left"
  element <- ggplot2::calc_element(name, .full_theme(plot))
  if (is.null(element) || !is.numeric(tryCatch(element$size, error = function(e) NULL))) return(plot)
  element <- list(size = element$size, family = element$family, face = element$face, lineheight = element$lineheight)
  length_mm <- measured$panel[if (axis == "x") 1 else 2]
  gap <- function(plot, element, rotated = FALSE) min(vapply(ggplot2::ggplot_build(plot)$layout$panel_params, function(params) {
    params <- params[[axis]]
    if (is.null(params) || is.null(params$get_labels)) return(Inf)
    labels <- params$get_labels()
    extent <- if (axis == "x" && !rotated) .text_mm(labels, element) else .text_mm(labels, element, "height")
    if (rotated) extent <- extent / sin(rotated * pi / 180)
    .tick_gap(params, extent, length_mm)
  }, numeric(1)))
  space <- .5
  if (gap(plot, element) >= space) return(plot)
  set <- function(plot, ...) plot + do.call(ggplot2::theme, stats::setNames(list(ggplot2::element_text(...)), name))
  if (axis == "x") {
    named <- ggplot2::ggplot_build(plot)$layout$panel_scales_x[[1]]$is_discrete()
    if (named) {
      # As in Python: multiword names wrap onto two lines before anything is rotated.
      wrapped <- .relabel(plot, "x", function(labels) vapply(labels, function(t)
        paste(strwrap(t, max(6, (nchar(t) + 1) %/% 2)), collapse = "\n"), character(1)))
      if (gap(wrapped, element) >= space) return(wrapped)
    }
    # Rotated names longer than 30% of the figure height are cut, as in Python.
    cut <- function(plot, angle) if (!named) plot else .relabel(plot, "x", function(labels)
      vapply(labels, .shorten, character(1), limit_mm = .3 * size_mm[[2]] / sin(angle * pi / 180), element = element))
    for (angle in c(45, 90)) if (gap(plot, element, angle) >= space)
      return(cut(set(plot, angle = angle, hjust = 1, vjust = if (angle == 90) .5 else 1), angle))
  }
  angle <- if (axis == "x") 90 else 0
  size <- element$size
  while (size > min_pt && gap(plot, utils::modifyList(element, list(size = size)), angle) < space) size <- size - .5
  if (gap(plot, utils::modifyList(element, list(size = size)), angle) < space)
    warning(axis, " tick labels overlap at ", size_mm[[1]], " x ", size_mm[[2]], " mm even at ", size,
            " pt: give the figure more room or show fewer ", axis, " labels.", call. = FALSE)
  if (axis == "x") cut(set(plot, size = size, angle = 90, hjust = 1, vjust = .5), 90) else set(plot, size = size)
}

# The legend guide in force for an aesthetic: the plot's guides() first, else the one given on the scale.
.current_guide <- function(plot, aesthetic) {
  plot$guides$guides[[aesthetic]] %||% {
    scale <- plot$scales$get_scales(aesthetic)
    if (is.null(scale)) NULL else scale$guide
  }
}

.legend_guide <- function(plot, aesthetic, ...) {
  old <- .current_guide(plot, aesthetic)
  if (identical(old, "none") || (inherits(old, "Guide") && !inherits(old, "GuideLegend"))) return(plot)
  params <- if (inherits(old, "GuideLegend")) old$params else list()
  args <- utils::modifyList(params[intersect(names(params), c("title", "override.aes", "reverse", "nrow", "ncol", "order"))], list(...))
  plot + do.call(ggplot2::guides, stats::setNames(list(do.call(ggplot2::guide_legend, args)), aesthetic))
}

.legend_aesthetics <- function(plot) {
  built <- ggplot2::ggplot_build(plot)
  Filter(function(a) {
    scale <- built$plot$scales$get_scales(a)
    !is.null(scale) && (scale$is_discrete() || a %in% c("size", "alpha")) &&
      !identical(plot$guides$guides[[a]], "none") && !identical(scale$guide, "none")
  }, c("colour", "fill", "shape", "size", "alpha"))
}

# A colour or fill that repeats what the x or y axis already names is not given a legend.
.redundant_legends <- function(plot) {
  label <- function(mapping, a) if (is.null(mapping[[a]])) NULL else rlang::as_label(mapping[[a]])
  for (a in c("colour", "fill")) {
    mappings <- c(list(plot$mapping), lapply(plot$layers, function(l) if (isTRUE(l$inherit.aes)) utils::modifyList(as.list(plot$mapping), as.list(l$mapping)) else l$mapping))
    mapped <- Filter(function(m) !is.null(m[[a]]), mappings)
    if (length(mapped) && all(vapply(mapped, function(m) {
      colour <- label(m, a)
      identical(colour, label(m, "x")) || identical(colour, label(m, "y"))
    }, logical(1)))) plot <- plot + do.call(ggplot2::guides, stats::setNames(list("none"), a))
  }
  plot
}

.fit_legend <- function(plot, size_mm) {
  position <- ggplot2::calc_element("legend.position", .full_theme(plot))
  if (is.null(plot$guides$guides$colour) && is.null(plot$guides$guides$fill)) plot <- .redundant_legends(plot)
  if (!identical(position, "right")) return(plot)
  aesthetics <- .legend_aesthetics(plot)
  # Points drawn small (UMAPs, swarms) get legend keys large enough to read the colour.
  small <- any(vapply(plot$layers, function(l) inherits(l$geom, "GeomPoint") && isTRUE((l$aes_params$size %||% 1.5) < 1.5), logical(1)))
  if (small && "colour" %in% aesthetics) {
    keys <- .current_guide(plot, "colour")
    override <- if (inherits(keys, "GuideLegend")) keys$params$override.aes else list()
    plot <- .legend_guide(plot, "colour", override.aes = utils::modifyList(list(size = 2, alpha = 1), as.list(override)))
  }
  box <- function(plot, where) {
    gt <- .panel_mm(plot, size_mm)$gtable
    grob <- gt$grobs[[match(paste0("guide-box-", where), gt$layout$name)]]
    if (is.null(grob) || inherits(grob, "zeroGrob")) return(c(0, 0))
    c(grid::convertWidth(grid::grobWidth(grob), "mm", TRUE), grid::convertHeight(grid::grobHeight(grob), "mm", TRUE))
  }
  side <- plot
  height <- box(side, "right")[2]
  if (!height) return(plot)
  # Try the legend at the side (wrapped into columns to fit the height) and below; keep the side unless below
  # leaves a panel more than 15% larger. Below, as in Python: each legend on its own row, its title wrapped to
  # the width of its names, discrete keys in rows that fit the width.
  if (height > size_mm[[2]]) for (a in aesthetics) side <- .legend_guide(side, a, ncol = ceiling(height / (size_mm[[2]] * .95)), nrow = NULL)
  built <- ggplot2::ggplot_build(plot)
  below <- plot + ggplot2::theme(legend.position = "bottom", legend.box = "vertical", legend.box.just = "left", legend.location = "plot",
                                 legend.spacing.y = grid::unit(1, "mm"))
  for (a in names(built$plot$labels)) {
    scale <- built$plot$scales$get_scales(a)
    title <- built$plot$labels[[a]]
    if (is.null(scale) || !is.character(title) || length(title) != 1L || !nzchar(title)) next
    keys <- tryCatch(as.character(scale$get_labels()), error = function(e) character())
    wrapped <- paste(strwrap(title, max(10, nchar(keys), na.rm = TRUE)), collapse = "\n")
    if (!identical(wrapped, title)) below <- below + do.call(ggplot2::labs, stats::setNames(list(wrapped), a))
  }
  for (a in aesthetics) below <- .legend_guide(below, a, nrow = 1L, ncol = NULL)
  # A colour bar laid flat gets room for its numbers.
  for (a in c("colour", "fill")) {
    scale <- built$plot$scales$get_scales(a)
    if (is.null(scale) || scale$is_discrete() || !is.null(.current_guide(plot, a)) && !identical(.current_guide(plot, a), "colourbar")) next
    text <- ggplot2::calc_element("legend.text", .full_theme(plot))
    labels <- stats::na.omit(as.character(scale$get_labels()))
    long <- min(size_mm[[1]] * .5, sum(.text_mm(labels, list(size = text$size, family = text$family, face = text$face))) * 1.3 + 2)
    below <- below + do.call(ggplot2::guides, stats::setNames(list(ggplot2::guide_colourbar(
      theme = ggplot2::theme(legend.key.width = grid::unit(long, "mm")))), a))
  }
  width <- box(below, "bottom")[1]
  if (width > size_mm[[1]] * .95) for (a in aesthetics) {
    n <- length(stats::na.omit(built$plot$scales$get_scales(a)$get_breaks()))
    below <- .legend_guide(below, a, nrow = ceiling(n / max(1, floor(n * size_mm[[1]] * .9 / width))), ncol = NULL)
  }
  area <- function(plot) prod(pmax(.panel_mm(plot, size_mm)$panel, 0))
  if (area(below) > 1.15 * area(side)) below else side
}

# Text drawn in the data (cluster names on a UMAP) at ggplot2's 11 pt default is set to the annotation size,
# and moved apart where names collide (ggrepel, when installed). A size the plot sets is kept.
.fit_data_text <- function(plot, size_pt, legend_pt = size_pt) {
  for (i in seq_along(plot$layers)) {
    layer <- plot$layers[[i]]
    if (isTRUE(layer$cellstyle_direct)) {
      # Series named by direct_labels() take the legend size they stand in for.
      plot$layers[[i]] <- ggplot2::ggproto(NULL, layer, aes_params = utils::modifyList(layer$aes_params, list(size = legend_pt / ggplot2::.pt)))
      next
    }
    if (!inherits(layer$geom, "GeomText") || inherits(layer$geom, "GeomTextRepel")) next
    # Sizes here are in mm; a layer sized in other units is left as it is.
    if (!(layer$geom_params$size.unit %||% "mm") %in% c("mm", 1L)) next
    mapped <- names(if (isTRUE(layer$inherit.aes)) c(as.list(plot$mapping), as.list(layer$mapping)) else layer$mapping)
    size <- layer$aes_params$size %||% if (!"size" %in% mapped) size_pt / ggplot2::.pt
    movable <- !is.null(layer$mapping$label) && all(names(layer$aes_params) %in% c("size", "colour", "family", "fontface")) &&
      inherits(layer$stat, "StatIdentity") && !isTRUE(layer$geom_params$check_overlap) &&
      (inherits(layer$position, "PositionIdentity") ||
       (inherits(layer$position, "PositionNudge") && !any(c(layer$position$x, layer$position$y) != 0)))
    if (movable && requireNamespace("ggrepel", quietly = TRUE)) {
      fixed <- c(layer$aes_params, list(size = size))
      plot$layers[[i]] <- do.call(ggrepel::geom_text_repel, c(list(mapping = layer$mapping, data = layer$data,
        inherit.aes = layer$inherit.aes, show.legend = layer$show.legend, min.segment.length = Inf, box.padding = .1, max.overlaps = Inf,
        seed = 1, parse = isTRUE(layer$geom_params$parse)), Filter(Negate(is.null), fixed)))
    } else if (!is.null(size)) {
      plot$layers[[i]] <- ggplot2::ggproto(NULL, layer)
      plot$layers[[i]]$aes_params$size <- size
    }
  }
  plot
}

# UMAP, tSNE and similar embeddings have no meaningful coordinates: axis numbers and ticks are dropped,
# the axis names stay.
.embedding_axes <- function(plot) {
  labels <- ggplot2::ggplot_build(plot)$plot$labels
  titles <- c(labels$x %||% "", labels$y %||% "")
  if (all(grepl("^(umap|tsne|t-sne|phate|fdl|draw_graph|diffmap|dc)[ _.-]?[12]$", tolower(gsub("\\s", "", titles)))))
    plot <- plot + ggplot2::theme(axis.text = ggplot2::element_blank(), axis.ticks = ggplot2::element_blank())
  plot
}

# Without a legend at the side, the last x tick label can run past the canvas: the right margin makes room.
.edge_margin <- function(plot, size_mm) {
  if (identical(ggplot2::calc_element("legend.position", .full_theme(plot)), "right") && length(.legend_aesthetics(plot))) return(plot)
  element <- ggplot2::calc_element("axis.text.x.bottom", .full_theme(plot))
  if (!is.numeric(tryCatch(element$size, error = function(e) NULL)) || isTRUE(element$angle != 0)) return(plot)
  params <- ggplot2::ggplot_build(plot)$layout$panel_params
  params <- params[[length(params)]]$x
  if (is.null(params) || is.null(params$get_labels)) return(plot)
  positions <- params$break_positions()
  keep <- !is.na(positions) & !is.na(params$get_labels())
  if (!any(keep)) return(plot)
  last <- which.max(positions[keep])
  width <- .text_mm(params$get_labels()[keep][last], list(size = element$size, family = element$family, face = element$face))
  over <- width / 2 - (1 - positions[keep][last]) * .panel_mm(plot, size_mm)$panel[1]
  margin <- ggplot2::calc_element("plot.margin", .full_theme(plot))
  right <- grid::convertWidth(margin[2], "mm", TRUE)
  if (over + .5 > right) plot + ggplot2::theme(plot.margin = ggplot2::margin(grid::convertHeight(margin[1], "mm", TRUE), over + .5,
    grid::convertHeight(margin[3], "mm", TRUE), grid::convertWidth(margin[4], "mm", TRUE), unit = "mm")) else plot
}

fit_to_size <- function(plot, size_mm, min_pt = 5) {
  current <- grDevices::dev.cur()
  grDevices::pdf(NULL, width = size_mm[[1]] / 25.4, height = size_mm[[2]] / 25.4)
  on.exit({ grDevices::dev.off(); if (current > 1) grDevices::dev.set(current) })
  plot <- .embedding_axes(plot)
  plot <- .fit_legend(plot, size_mm)
  plot <- .fit_axis(plot, size_mm, "x", min_pt)
  plot <- .fit_axis(plot, size_mm, "y", min_pt)
  .edge_margin(plot, size_mm)
}
