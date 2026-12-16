# Fit a plot to its final size: tick labels rotate only where neighbours collide and shrink (to 5 pt) only
# where rotation is not enough; a legend too wide for the side goes below, one too tall wraps into columns,
# and small points get readable legend keys. Measured on the gtable ggplot2 would draw at size_mm.

.text_mm <- function(labels, element, what = c("width", "height")) {
  what <- match.arg(what)
  gp <- grid::gpar(fontsize = element$size, fontfamily = element$family %||% "", fontface = element$face %||% "plain")
  labels <- as.character(labels)
  if (what == "height") {
    lines <- lengths(strsplit(labels, "\n", fixed = TRUE)) + grepl("\n$", labels)
    return(grid::convertHeight(grid::unit(pmax(lines, 1L) * element$size * (element$lineheight %||% .9), "points"), "mm", TRUE))
  }
  vapply(labels, function(label) grid::convertWidth(grid::grobWidth(grid::textGrob(label, gp = gp)), "mm", TRUE), numeric(1), USE.NAMES = FALSE)
}

# Each panel column's width and row's height in mm, from the gtable drawn at size_mm: free-space facets and
# fixed coordinates (ggplot2 gives their panels unequal or respected null units) are measured as drawn.
.panel_mm <- function(plot, size_mm) {
  gt <- ggplot2::ggplotGrob(plot)
  panels <- gt$layout[grepl("^panel", gt$layout$name), , drop = FALSE]
  nulls <- function(units, at) vapply(at, function(i) if (grid::unitType(units[i]) == "null") as.numeric(units[i]) else 0, numeric(1))
  cols <- sort(unique(panels$l))
  rows <- sort(unique(panels$t))
  wn <- nulls(gt$widths, cols)
  hn <- nulls(gt$heights, rows)
  free <- c(size_mm[[1]] - sum(grid::convertWidth(gt$widths, "mm", TRUE)),
            size_mm[[2]] - sum(grid::convertHeight(gt$heights, "mm", TRUE)))
  per <- free / c(max(sum(wn), 1e-9), max(sum(hn), 1e-9))
  if (isTRUE(gt$respect)) per[] <- min(per)
  widths <- wn * per[1]
  heights <- hn * per[2]
  list(panel = c(mean(widths), mean(heights)), widths = widths, heights = heights, area = sum(widths) * sum(heights), gtable = gt)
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
  built <- ggplot2::ggplot_build(plot)
  layout <- built$layout$layout
  side <- built$layout$panel_params[[1]][[axis]]$position %||% if (axis == "x") "bottom" else "left"
  name <- paste0("axis.text.", axis, ".", side)
  element <- ggplot2::calc_element(name, .full_theme(plot))
  if (is.null(element) || !is.numeric(tryCatch(element$size, error = function(e) NULL))) return(plot)
  element <- list(size = element$size, family = element$family, face = element$face, lineheight = element$lineheight)
  lengths_mm <- if (axis == "x") measured$widths[match(layout$COL, sort(unique(layout$COL)))] else measured$heights[match(layout$ROW, sort(unique(layout$ROW)))]
  gap <- function(plot, element, rotated = FALSE) {
    panels <- (if (identical(plot, original)) built else ggplot2::ggplot_build(plot))$layout$panel_params
    min(vapply(seq_along(panels), function(i) {
    params <- panels[[i]][[axis]]
    length_mm <- lengths_mm[i]
    if (is.null(params) || is.null(params$get_labels)) return(Inf)
    labels <- params$get_labels()
    extent <- if (axis == "x" && !rotated) .text_mm(labels, element) else .text_mm(labels, element, "height")
    if (rotated) extent <- extent / sin(rotated * pi / 180)
    .tick_gap(params, extent, length_mm)
  }, numeric(1)))
  }
  original <- plot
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
  side <- .compact_colourbars(plot, "vertical")
  height <- box(side, "right")[2]
  if (!height) return(plot)
  # Legends are never the focus: small text, short thin colour bars, and below the panel all legends share
  # one row with their titles beside them. The side is kept unless below leaves a panel more than 15% larger.
  if (height > size_mm[[2]]) for (a in aesthetics) side <- .legend_guide(side, a, ncol = ceiling(height / (size_mm[[2]] * .95)), nrow = NULL)
  below <- .compact_colourbars(plot + ggplot2::theme(legend.position = "bottom", legend.box = "horizontal",
                                                     legend.location = "plot", legend.spacing.x = grid::unit(3, "mm")), "horizontal")
  for (a in aesthetics) below <- .legend_guide(below, a, nrow = 1L, ncol = NULL)
  width <- box(below, "bottom")[1]
  # Too wide with titles beside the keys: titles go above them first, keeping one row.
  if (width > size_mm[[1]] * .95) {
    below <- below + ggplot2::theme(legend.title.position = "top")
    width <- box(below, "bottom")[1]
  }
  if (width > size_mm[[1]] * .95) {
    built <- ggplot2::ggplot_build(plot)
    for (a in aesthetics) {
      n <- length(stats::na.omit(built$plot$scales$get_scales(a)$get_breaks()))
      below <- .legend_guide(below, a, nrow = ceiling(n / max(1, floor(n * size_mm[[1]] * .9 / width))), ncol = NULL)
    }
  }
  area <- function(plot) max(.panel_mm(plot, size_mm)$area, 0)
  if (area(below) > 1.15 * area(side)) below else side
}

# Text drawn in the data (cluster names on a UMAP) at ggplot2's 11 pt default is set to the annotation size,
# and moved apart where names collide (ggrepel, when installed). A size the plot sets is kept.
.fit_data_text <- function(plot, size_pt, legend_pt = size_pt) {
  embedding <- .is_embedding(plot)
  if (embedding) plot <- .name_groups(plot, size_pt * .87 / ggplot2::.pt)
  for (i in seq_along(plot$layers)) {
    layer <- plot$layers[[i]]
    if (isTRUE(layer$cellstyle_direct)) {
      # Series named by direct_labels() take the legend size they stand in for.
      plot$layers[[i]] <- ggplot2::ggproto(NULL, layer, aes_params = utils::modifyList(layer$aes_params, list(size = legend_pt / ggplot2::.pt)))
      next
    }
    if (inherits(layer$geom, "GeomTextRepel")) {
      # Labels already repelled (ggrepel, Seurat's LabelClusters) at a library's default size are set at the
      # annotation size; on an embedding they also get the bold face and white halo.
      size <- layer$aes_params$size
      mapped <- names(if (isTRUE(layer$inherit.aes)) c(as.list(plot$mapping), as.list(layer$mapping)) else layer$mapping)
      if (!"size" %in% mapped && (is.null(size) || round(size, 2) %in% c(3.87, 3.88, 4)))
        layer <- .resized(layer, size_pt * (if (embedding) .87 else 1) / ggplot2::.pt)
      plot$layers[[i]] <- if (embedding) .haloed(layer, mapped) else layer
      next
    }
    if (!inherits(layer$geom, "GeomText") || inherits(layer$geom, "GeomTextRepel")) next
    # Sizes here are in mm; a layer sized in other units is left as it is.
    if (!(layer$geom_params$size.unit %||% "mm") %in% c("mm", 1L)) next
    mapped <- names(if (isTRUE(layer$inherit.aes)) c(as.list(plot$mapping), as.list(layer$mapping)) else layer$mapping)
    # ggplot2's and ggrepel's default sizes (3.87, 3.88 mm) and Seurat's (DimPlot(label = TRUE): 4 mm) count as unset.
    own <- layer$aes_params$size
    if (!is.null(own) && round(own, 2) %in% c(3.87, 3.88, 4)) own <- NULL
    size <- own %||% if (!"size" %in% mapped) size_pt * (if (embedding) .87 else 1) / ggplot2::.pt
    movable <- !is.null(layer$mapping$label) && all(names(layer$aes_params) %in% c("size", "colour", "family", "fontface")) &&
      inherits(layer$stat, "StatIdentity") && !isTRUE(layer$geom_params$check_overlap) &&
      (inherits(layer$position, "PositionIdentity") ||
       (inherits(layer$position, "PositionNudge") && !any(c(layer$position$x, layer$position$y) != 0)))
    if (movable && requireNamespace("ggrepel", quietly = TRUE)) {
      fixed <- utils::modifyList(layer$aes_params, list(size = size))
      # Names on an embedding: bold with a thin white halo, so they read over the points without being large.
      if (embedding) fixed <- c(utils::modifyList(fixed, list(fontface = fixed$fontface %||% "bold")), list(bg.colour = "white", bg.r = .12))
      plot$layers[[i]] <- do.call(ggrepel::geom_text_repel, c(list(mapping = layer$mapping, data = layer$data,
        inherit.aes = layer$inherit.aes, show.legend = layer$show.legend, min.segment.length = Inf, box.padding = .1, max.overlaps = Inf,
        seed = 1, parse = isTRUE(layer$geom_params$parse)), Filter(Negate(is.null), fixed)))
    } else if (!is.null(size)) {
      plot$layers[[i]] <- .resized(layer, size)
    }
  }
  plot
}

# A copy of a layer with a new fixed size; ggproto finds the parent by name in the calling frame, so the copy is
# made here, where that name never changes.
.resized <- function(layer, size) {
  copy <- ggplot2::ggproto(NULL, layer)
  copy$aes_params$size <- size
  copy
}

# Names already repelled (Seurat's LabelClusters) on an embedding get the same bold face and white halo.
.haloed <- function(layer, mapped) {
  copy <- ggplot2::ggproto(NULL, layer)
  extra <- list(fontface = "bold", bg.colour = "white", bg.r = .12)
  extra <- extra[setdiff(names(extra), c(names(layer$aes_params), mapped))]
  copy$aes_params <- c(layer$aes_params, extra)
  copy
}

# A lone embedding coloured by named groups (DimPlot without label = TRUE) gets each name at the median of its
# group's points, as Scanpy's legend_loc = "on data"; the legend naming the same colours is then dropped. Left
# alone: a hidden legend, a plot that already writes text, facets, more than 20 groups, or colours not tied to names.
.name_groups <- function(plot, size) {
  if (!requireNamespace("ggrepel", quietly = TRUE)) return(plot)
  if (any(vapply(plot$layers, function(l) inherits(l$geom, c("GeomText", "GeomTextRepel", "GeomLabel", "GeomLabelRepel")), logical(1))) ||
      !inherits(plot$facet, "FacetNull")) return(plot)
  built <- ggplot2::ggplot_build(plot)
  scale <- built$plot$scales$get_scales("colour")
  points <- which(vapply(plot$layers, function(l) inherits(l$geom, "GeomPoint"), logical(1)))
  flag <- if (length(points) == 1L) plot$layers[[points]]$show.legend
  hidden <- isFALSE(flag) || (!is.null(names(flag)) && isFALSE(unname(flag["colour"])))
  if (is.null(scale) || !scale$is_discrete() || identical(.current_guide(plot, "colour"), "none") || length(points) != 1L || hidden) return(plot)
  groups <- stats::na.omit(scale$get_limits())
  # A legend showing only some groups (breaks = a subset) is left as it is.
  if (!setequal(stats::na.omit(scale$get_breaks()), groups)) return(plot)
  groups <- stats::na.omit(scale$get_breaks())
  if (length(groups) < 2L || length(groups) > 20L) return(plot)
  colours <- scale$map(groups)
  if (anyDuplicated(colours)) return(plot)
  data <- built$data[[points]]
  # The names the legend shows (a scale may relabel cluster "0" as "T cells").
  shown <- as.character(scale$get_labels(groups))
  at <- do.call(rbind, lapply(seq_along(groups), function(k) {
    own <- data[data$colour %in% colours[k] & is.finite(data$x) & is.finite(data$y), c("x", "y")]
    # Built coordinates are on the transformed scale (scale_x_reverse); the new layer takes data values.
    if (nrow(own)) data.frame(x = .data_scale(built$layout$panel_scales_x[[1]], stats::median(own$x)),
                              y = .data_scale(built$layout$panel_scales_y[[1]], stats::median(own$y)), label = shown[k])
  }))
  if (is.null(at) || nrow(at) != length(groups)) return(plot)
  plot + ggrepel::geom_text_repel(ggplot2::aes(.data$x, .data$y, label = .data$label), data = at, inherit.aes = FALSE,
                                  size = size, fontface = "bold", bg.colour = "white", bg.r = .12, box.padding = .1,
                                  min.segment.length = 0, segment.colour = "#777777", segment.size = .2, max.overlaps = Inf, seed = 1)
}

.is_embedding <- function(plot) {
  labels <- ggplot2::ggplot_build(plot)$plot$labels
  titles <- c(labels$x %||% "", labels$y %||% "")
  all(grepl("^(umap|tsne|t-sne|phate|fdl|draw_graph|diffmap|dc)[ _.-]?[12]$", tolower(gsub("\\s", "", titles))))
}

# UMAP, tSNE and similar embeddings have no meaningful coordinates: the axes add no information and are dropped,
# as is a colour legend when names drawn on the data already name every colour.
# Points too fine to fill a cluster are enlarged so neighbouring cells touch.
.embedding_axes <- function(plot, size_mm) {
  if (!.is_embedding(plot)) return(plot)
  built <- ggplot2::ggplot_build(plot)
  named <- unlist(lapply(seq_along(plot$layers), function(i) if (inherits(plot$layers[[i]]$geom, c("GeomText", "GeomTextRepel", "GeomLabel", "GeomLabelRepel"))) as.character(built$data[[i]]$label)))
  for (a in c("colour", "fill")) {
    scale <- built$plot$scales$get_scales(a)
    if (!is.null(scale) && scale$is_discrete() && !identical(.current_guide(plot, a), "none") && length(named) &&
        setequal(stats::na.omit(scale$get_breaks()), stats::na.omit(scale$get_limits())) && all(as.character(scale$get_labels()) %in% named)) plot <- plot + do.call(ggplot2::guides, stats::setNames(list("none"), a))
  }
  plot <- plot + ggplot2::theme(axis.text = ggplot2::element_blank(), axis.ticks = ggplot2::element_blank(),
                                axis.line = ggplot2::element_blank(), axis.title = ggplot2::element_blank())
  built <- ggplot2::ggplot_build(plot)
  area <- max(prod(.panel_mm(plot, size_mm)$panel), 1)
  for (i in seq_along(plot$layers)) {
    layer <- plot$layers[[i]]
    if (!inherits(layer$geom, "GeomPoint") || "size" %in% names(built$plot$layers[[i]]$computed_mapping)) next
    n <- nrow(built$data[[i]])
    size <- layer$aes_params$size %||% 1.5
    fill <- min(.8, max(.2, .45 * sqrt(area / max(n, 1))))
    if (size < fill) {
      plot$layers[[i]] <- .resized(layer, fill)
    }
  }
  plot
}

# Colour bars as small as a legend key row: about 12 x 1.5 mm at 8 pt, with three numbers. A guide or breaks
# the plot sets itself are kept.
.compact_colourbars <- function(plot, direction) {
  scale_by <- ggplot2::calc_element("legend.text", .full_theme(plot))$size / 5.5
  built <- ggplot2::ggplot_build(plot)
  for (a in c("colour", "fill", "size")) {
    scale <- built$plot$scales$get_scales(a)
    guide <- .current_guide(plot, a)
    if (a == "size") {
      if (!is.null(scale) && !scale$is_discrete()) plot <- .three_breaks(plot, a, ggplot2::scale_size_continuous)
      next
    }
    if (is.null(scale) || scale$is_discrete() || !(is.null(guide) || identical(guide, "colourbar"))) next
    long <- grid::unit(12 * scale_by, "mm")
    thin <- grid::unit(1.5 * scale_by, "mm")
    sizes <- if (direction == "horizontal") list(legend.key.width = long, legend.key.height = thin)
             else list(legend.key.width = thin, legend.key.height = long)
    plot <- plot + do.call(ggplot2::guides, stats::setNames(list(ggplot2::guide_colourbar(
      direction = direction, theme = do.call(ggplot2::theme, sizes))), a))
    plot <- .three_breaks(plot, a, if (a == "colour") ggplot2::scale_colour_continuous else ggplot2::scale_fill_continuous)
  }
  plot
}

.three_breaks <- function(plot, a, default) {
  if (is.null(plot$scales$get_scales(a))) plot <- plot + default()
  own <- plot$scales$get_scales(a)
  if (inherits(own$breaks, "waiver") && is.null(own$n.breaks)) {
    own <- own$clone()
    # At most three numbers: n.breaks is only a hint, and some ranges still give four or five.
    own$breaks <- function(limits) {
      b <- pretty(limits, 2)
      b <- b[b >= min(limits) & b <= max(limits)]
      if (length(b) > 3L) b[c(1L, ceiling(length(b) / 2), length(b))] else b
    }
    plot$scales <- plot$scales$clone()
    plot$scales$scales[[which(vapply(plot$scales$scales, function(s) a %in% s$aesthetics, logical(1)))]] <- own
  }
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
  over <- width / 2 - (1 - positions[keep][last]) * utils::tail(.panel_mm(plot, size_mm)$widths, 1)
  margin <- ggplot2::calc_element("plot.margin", .full_theme(plot))
  right <- grid::convertWidth(margin[2], "mm", TRUE)
  if (over + .5 > right) plot + ggplot2::theme(plot.margin = ggplot2::margin(grid::convertHeight(margin[1], "mm", TRUE), over + .5,
    grid::convertHeight(margin[3], "mm", TRUE), grid::convertWidth(margin[4], "mm", TRUE), unit = "mm")) else plot
}

fit_to_size <- function(plot, size_mm, min_pt = 5) {
  current <- grDevices::dev.cur()
  # Measured on a Cairo device where there is one: it finds installed font families as the PDF and SVG exports do.
  scratch <- tempfile(fileext = ".pdf")
  if (isTRUE(capabilities("cairo"))) grDevices::cairo_pdf(scratch, width = size_mm[[1]] / 25.4, height = size_mm[[2]] / 25.4)
  else grDevices::pdf(NULL, width = size_mm[[1]] / 25.4, height = size_mm[[2]] / 25.4)
  on.exit({ grDevices::dev.off(); unlink(scratch); if (current > 1) grDevices::dev.set(current) })
  plot <- .embedding_axes(plot, size_mm)
  plot <- .fit_point_sizes(plot, size_mm)
  plot <- .fit_legend(plot, size_mm)
  plot <- .fit_axis(plot, size_mm, "x", min_pt)
  plot <- .fit_axis(plot, size_mm, "y", min_pt)
  .edge_margin(plot, size_mm)
}

# Dots sized by a value (enrichment and marker dot plots) at ggplot2's default range of 1 to 6 mm overlap their
# neighbours on a small canvas, and the largest is cut at the panel edge. Unless the plot sets its own size scale,
# the largest dot is made to fit one row (or column) of a discrete axis, and a continuous axis is widened by its
# radius.
.fit_point_sizes <- function(plot, size_mm) {
  built <- ggplot2::ggplot_build(plot)
  scale <- built$plot$scales$get_scales("size")
  dots <- any(vapply(plot$layers, function(l) inherits(l$geom, "GeomPoint"), logical(1)))
  if (!dots || is.null(scale) || scale$is_discrete() || !is.null(plot$scales$get_scales("size"))) return(plot)
  measured <- .panel_mm(plot, size_mm)
  params <- built$layout$panel_params[[1]]
  flip <- inherits(plot$coordinates, "CoordFlip")
  extent <- c(x = measured$panel[[1]], y = measured$panel[[2]])
  discrete <- c(x = built$layout$panel_scales_x[[1]]$is_discrete(), y = built$layout$panel_scales_y[[1]]$is_discrete())
  if (flip) discrete <- stats::setNames(rev(discrete), c("x", "y"))
  pitch <- min(c(Inf, vapply(names(which(discrete)), function(a) extent[[a]] / max(1, length(params[[a]]$get_breaks())), numeric(1))))
  largest <- min(6, .9 * pitch)
  plot <- plot + ggplot2::scale_size_continuous(range = c(min(1, largest / 3), largest))
  for (a in names(which(!discrete))) {
    aesthetic <- if (flip) setdiff(c("x", "y"), a) else a
    if (!is.null(plot$scales$get_scales(aesthetic))) next
    span <- diff(params[[a]]$continuous_range) / 1.1  # the range without ggplot2's default 5% each side
    add <- largest / 2 / extent[[a]] * span * 1.1
    # The inferred scale is copied, so a date, time or log axis keeps its transformation and labels.
    widened <- built$plot$scales$get_scales(aesthetic)$clone()
    widened$expand <- ggplot2::expansion(mult = .05, add = add)
    plot <- plot + widened
  }
  plot
}
