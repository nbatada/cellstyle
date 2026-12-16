# What NEJM sets around the data instead of a legend: each series named beside its line end or its stack
# (direct_labels), group names under a line spanning their ticks (group_axis), and counts lined up under the
# ticks, below the axis title (counts_under). Group names and counts are drawn by the x axis guide, so they take
# the theme's tick text at draw time and follow a later restyle().

.leader <- "#777777"

# Values moved apart to at least gap, in their order, each as little as possible (crowded runs centre on their own
# positions); and the run each value ended up in. As _spread in Python.
.spread <- function(values, gap) {
  o <- order(values)
  runs <- list()
  start <- function(run) mean(run - gap * (seq_along(run) - 1))
  for (v in values[o]) {
    runs[[length(runs) + 1L]] <- v
    while (length(runs) > 1 && start(runs[[length(runs) - 1]]) + gap * length(runs[[length(runs) - 1]]) > start(runs[[length(runs)]])) {
      runs[[length(runs) - 1]] <- c(runs[[length(runs) - 1]], runs[[length(runs)]])
      runs[[length(runs)]] <- NULL
    }
  }
  placed <- unlist(lapply(runs, function(r) start(r) + gap * (seq_along(r) - 1)))
  run <- rep(seq_along(runs), lengths(runs))
  list(at = placed[order(o)], run = run[order(o)])
}

# Names beside line ends and stacks, set at draw time: each at its anchor, moved up or down only as far as needed to
# clear its neighbours; a run that had to move sits a little further out, every name on a leader.
GeomBeside <- ggplot2::ggproto("GeomBeside", ggplot2::Geom,
  required_aes = c("x", "y", "xend", "label", "colour"),
  default_aes = ggplot2::aes(size = 2.3),
  draw_panel = function(data, panel_params, coord) grid::gTree(data = coord$transform(data, panel_params), cl = "cellstyle_beside")
)

makeContent.cellstyle_beside <- function(x) {
  d <- x$data
  fontsize <- d$size[1] * ggplot2::.pt
  y <- grid::convertY(grid::unit(d$y, "npc"), "mm", TRUE)
  anchor <- grid::convertX(grid::unit(d$x, "npc"), "mm", TRUE)
  # A stack's level missing from the last bar is named in the column beside it, on a leader to where it is drawn.
  column <- grid::convertX(grid::unit(d$xend, "npc"), "mm", TRUE)
  gap <- 1.25 * fontsize * 25.4 / 72.27
  spread <- .spread(y, gap)
  moved <- tapply(abs(spread$at - y) > .3 * gap, spread$run, any)[as.character(spread$run)]
  left <- column + 25.4 / 72.27 * (3 + 6 * moved)
  pt <- 25.4 / 72.27
  moved <- moved | column - anchor > .1
  grid::setChildren(x, grid::gList(
    if (any(moved)) grid::segmentsGrob(grid::unit(anchor[moved] + pt, "mm"), grid::unit(y[moved], "mm"), grid::unit(left[moved] - pt, "mm"),
                                       grid::unit(spread$at[moved], "mm"), gp = grid::gpar(col = .leader, lwd = .5 * 96 / 72)),
    grid::textGrob(d$label, grid::unit(left, "mm"), grid::unit(spread$at, "mm"), hjust = 0,
                   gp = grid::gpar(col = d$colour, fontsize = fontsize, fontface = "bold"))))
}

# Built values back on the data scale (a log axis stores log values).
.data_scale <- function(scale, values) if (scale$is_discrete()) values else scale$get_transformation()$inverse(values)

direct_labels <- function(plot, max_series = 6) {
  if (!inherits(plot, "ggplot")) stop("plot must be a ggplot.", call. = FALSE)
  built <- ggplot2::ggplot_build(plot)
  facets <- unique(c(names(plot$facet$params$facets), names(plot$facet$params$rows), names(plot$facet$params$cols)))
  why <- character()
  for (aesthetic in c("colour", "fill")) {
    scale <- built$plot$scales$get_scales(aesthetic)
    if (is.null(scale) || !scale$is_discrete() || identical(plot$guides$guides[[aesthetic]], "none")) next
    limits <- scale$get_limits()
    if (!length(limits)) next
    if (length(limits) > max_series) { why <- c(why, sprintf("%d groups, more than max_series = %d", length(limits), max_series)); next }
    # A legend that leaves some groups out (breaks =) stays: names would add groups it chose not to name.
    breaks <- scale$get_breaks()
    if (!setequal(as.character(stats::na.omit(breaks)), as.character(limits))) { why <- c(why, "the legend names only some groups"); next }
    drawn <- scale$map(limits)
    anchors <- do.call(rbind, lapply(seq_along(plot$layers), function(i) {
      d <- built$data[[i]]
      geom <- plot$layers[[i]]$geom
      if (is.null(d[[aesthetic]]) || !nrow(d)) return(NULL)
      d$label <- limits[match(d[[aesthetic]], drawn)]
      # Only drawable marks anchor a name: finite positions, and bar segments with height.
      d <- d[!is.na(d$label) & is.finite(d$x %||% d$xmax) & is.finite(d$y %||% d$ymax), , drop = FALSE]
      if (!is.null(d$ymin)) d <- d[d$ymax > d$ymin, , drop = FALSE]
      if (!nrow(d)) return(NULL)
      one <- function(rows, x, y, where, xend = x) data.frame(PANEL = rows$PANEL[1], label = rows$label[1], group = rows$label[1], colour = rows[[aesthetic]][1],
                                                              x = x, y = y, xend = xend, where = where)
      by <- split(d, list(d$label, d$PANEL), drop = TRUE)
      if (inherits(geom, "GeomPath")) do.call(rbind, lapply(by, function(r) { r <- r[r$x == max(r$x), ]; one(r, r$x[nrow(r)], r$y[nrow(r)], "beside") }))
      else if (inherits(geom, "GeomPoint")) do.call(rbind, lapply(by, function(r) one(r, stats::median(r$x), stats::median(r$y), "on")))
      else if (inherits(geom, "GeomRect") && aesthetic == "fill" && !is.null(d$xmax))
        # A level is named beside the last bar, level with its segment in the last bar that has it.
        do.call(rbind, lapply(by, function(r) { r <- r[r$xmax == max(r$xmax), ]
          one(r, r$xmax[1], (r$ymin[1] + r$ymax[1]) / 2, "beside", max(d$xmax[d$PANEL == r$PANEL[1]])) }))
    }))
    if (is.null(anchors) || !all(limits %in% anchors$label)) { why <- c(why, "some groups have no line, point group or stacked bar to name"); next }
    # Matched by group, written as the legend wrote it (labels = on the scale).
    shown <- scale$get_labels(breaks)
    if (length(shown) == length(breaks)) anchors$label <- as.character(shown)[match(anchors$label, breaks)]
    anchors <- anchors[!duplicated(anchors[c("label", "PANEL")]), , drop = FALSE]
    xs <- built$layout$panel_scales_x[[1]]
    ys <- built$layout$panel_scales_y[[1]]
    anchors$x <- .data_scale(xs, anchors$x)
    anchors$xend <- .data_scale(xs, anchors$xend)
    anchors$y <- .data_scale(ys, anchors$y)
    if (length(facets)) anchors <- cbind(anchors, built$layout$layout[match(anchors$PANEL, built$layout$layout$PANEL), facets, drop = FALSE])
    theme <- .full_theme(plot)
    text <- ggplot2::calc_element("legend.text", theme)
    size <- text$size / ggplot2::.pt
    range <- diff(built$layout$panel_params[[1]]$x.range)
    beside <- anchors[anchors$where == "beside", , drop = FALSE]
    # Names beside the data draw outside the panel, which needs clipping off: a zoomed plot (coord limits) keeps
    # its legend so data outside the window stays clipped; flipped or non-Cartesian coordinates keep it too.
    coord <- plot$coordinates
    kept <- !is.null(coord$limits$x) || !is.null(coord$limits$y) || inherits(coord, "CoordFlip") || !inherits(coord, "CoordCartesian")
    if (nrow(beside) && kept) { why <- c(why, "zoomed, flipped or non-Cartesian coordinates"); next }
    on <- anchors[anchors$where == "on", , drop = FALSE]
    style <- list(inherit.aes = FALSE, size = size, fontface = "bold", segment.colour = .leader, segment.size = .5 / ggplot2::.pt,
                  box.padding = .1, point.padding = 0, seed = 1, show.legend = FALSE, max.overlaps = Inf)
    mapping <- ggplot2::aes(x = .data$x, y = .data$y, label = .data$label, colour = I(.data$colour))
    if (nrow(beside)) {
      layer <- ggplot2::layer(geom = GeomBeside, stat = "identity", position = "identity", data = beside, inherit.aes = FALSE,
                              mapping = ggplot2::aes(x = .data$x, y = .data$y, xend = .data$xend, label = .data$label, colour = I(.data$colour)),
                              show.legend = FALSE, params = list(size = size))
      layer$cellstyle_direct <- TRUE
      layer$cellstyle_aesthetic <- aesthetic
      plot <- plot + layer
      width <- max(.text_mm(beside$label, list(size = text$size, family = text$family, face = "bold")))
      margin <- ggplot2::calc_element("plot.margin", theme)
      margin[2] <- margin[2] + grid::unit(width + 3.5, "mm")
      coord <- plot$coordinates
      plot$coordinates <- ggplot2::ggproto(NULL, coord, clip = "off")
      kept <- (attr(plot, "cellstyle_theme") %||% ggplot2::theme()) + ggplot2::theme(plot.margin = margin)
    }
    if (nrow(on)) {
      .require_optional("ggrepel")
      layer <- do.call(ggrepel::geom_text_repel, c(list(mapping, data = on, bg.colour = "white", bg.r = .15,
                                                        min.segment.length = grid::unit(2, "mm")), style))
      layer$cellstyle_direct <- TRUE
      layer$cellstyle_aesthetic <- aesthetic
      plot <- plot + layer
    }
    plot <- plot + do.call(ggplot2::guides, stats::setNames(list("none"), aesthetic)) + if (nrow(beside)) ggplot2::theme(plot.margin = margin)
    # restyle() keeps the room made for the names.
    if (nrow(beside)) attr(plot, "cellstyle_theme") <- kept
    return(plot)
  }
  # Never silently: say why the legend was kept.
  warning("direct_labels kept the legend: ", if (length(why)) paste(unique(why), collapse = "; ") else "no colour or fill legend of groups", ".", call. = FALSE)
  plot
}

# The x axis guide with group names and count rows beneath its tick labels.
GuideAxisUnder <- ggplot2::ggproto("GuideAxisUnder", ggplot2::GuideAxis,
  params = c(ggplot2::GuideAxis$params, list(groups = list(), counts = NULL, colours = NULL, drawn = NULL, under_title = NULL)),

  draw = function(self, theme, position = NULL, direction = NULL, params = self$params) {
    axis <- ggplot2::ggproto_parent(ggplot2::GuideAxis, self)$draw(theme, position, direction, params)
    position <- params$position %||% position
    if (!identical(position, if (length(params$groups) && is.null(params$counts) && identical(params$aesthetic, "y")) "left" else "bottom"))
      return(axis)
    vertical <- identical(position, "left")
    element <- ggplot2::calc_element(if (vertical) "axis.text.y.left" else "axis.text.x.bottom", theme)
    gp <- grid::gpar(fontsize = element$size, fontfamily = element$family %||% "", col = "#000000")
    key <- params$key
    at <- key[[params$aesthetic]]
    names(at) <- as.character(key$.value)
    at <- sort(at)  # names travel with positions, whatever order the scale gives its breaks in
    step <- if (length(at) > 1) min(diff(sort(at))) / 2 else .5
    line <- 1.2 * element$size
    rule <- grid::gpar(lwd = (ggplot2::calc_element(if (vertical) "axis.line.y.left" else "axis.line.x.bottom", theme)$linewidth %||% .5) * ggplot2::.pt,
                       col = "#000000", lineend = "butt")
    rows <- list(axis)
    sizes <- list(if (vertical) grid::grobWidth(axis) else grid::grobHeight(axis))
    for (groups in params$groups) {
      parents <- unname(groups[names(at)])
      runs <- rle(ifelse(is.na(parents), "\r", parents))
      ends <- cumsum(runs$lengths)
      starts <- ends - runs$lengths + 1
      keep <- runs$values != "\r"
      lo <- at[starts[keep]] - .8 * step
      hi <- at[ends[keep]] + .8 * step
      mid <- (at[starts[keep]] + at[ends[keep]]) / 2
      gap <- grid::unit(2, "pt")
      grob <- if (vertical) grid::grobTree(
        grid::segmentsGrob(grid::unit(1, "npc") - gap, lo, grid::unit(1, "npc") - gap, hi, gp = rule),
        grid::textGrob(runs$values[keep], grid::unit(1, "npc") - grid::unit(3.5, "pt"), mid, rot = 90, vjust = 0, gp = gp))
      else grid::grobTree(
        grid::segmentsGrob(lo, grid::unit(1, "npc") - gap, hi, grid::unit(1, "npc") - gap, gp = rule),
        grid::textGrob(runs$values[keep], mid, grid::unit(1, "npc") - grid::unit(3.5, "pt"), vjust = 1, gp = gp))
      rows[[length(rows) + 1L]] <- grob
      sizes[[length(sizes) + 1L]] <- grid::unit(3 + line, "pt")
    }
    if (!is.null(params$counts)) {
      title <- ggplot2::calc_element("axis.title.x.bottom", theme)
      if (!is.null(params$under_title) && !inherits(title, "element_blank")) {
        pad <- grid::convertHeight(title$margin[c(1, 3)], "pt", TRUE)
        rows[[length(rows) + 1L]] <- grid::textGrob(params$under_title, y = grid::unit(1, "npc") - grid::unit(pad[1], "pt"),
          vjust = 1, gp = grid::gpar(fontsize = title$size, fontfamily = title$family %||% "", col = "#000000"))
        sizes[[length(sizes) + 1L]] <- grid::unit(sum(pad) + 1.2 * title$size, "pt")
      }
      counts <- params$counts
      for (i in seq_len(nrow(counts))) {
        values <- counts[i, ]
        shown <- ifelse(is.na(values), "", formatC(values, format = "fg", big.mark = ","))
        x <- at[colnames(counts)]
        widths <- do.call(grid::unit.c, lapply(shown, function(s) grid::grobWidth(grid::textGrob(s, gp = gp))))
        left <- min(grid::unit(c(x, 0), "npc") - grid::unit.c(widths / 2, grid::unit(0, "pt"))) - grid::unit(4, "pt")
        top <- grid::unit(1, "npc") - grid::unit(if (i == 1) 3 else 0, "pt")
        named <- rownames(counts)[i]
        rows[[length(rows) + 1L]] <- grid::grobTree(
          if (any(!is.na(x))) grid::textGrob(shown, grid::unit(x, "npc"), top, vjust = 1, gp = gp),
          grid::textGrob(named, left, top, hjust = 1, vjust = 1,
                         gp = grid::gpar(fontsize = element$size, fontfamily = element$family %||% "", col = params$colours[[named]] %||% params$drawn[[named]] %||% "#000000")))
        sizes[[length(sizes) + 1L]] <- grid::unit((if (i == 1) 3 else 0) + 1.25 * element$size, "pt")
      }
    }
    sizes <- do.call(grid::unit.c, sizes)
    if (vertical) gtable::gtable_row("axis", rev(rows), height = grid::unit(1, "npc"), widths = rev(sizes))
    else gtable::gtable_col("axis", rows, width = grid::unit(1, "npc"), heights = sizes)
  }
)

# Names set by direct_labels() take their series' colour again, so they follow a palette restyle() gives the series.
.direct_colours <- function(plot) {
  direct <- which(vapply(plot$layers, function(layer) isTRUE(layer$cellstyle_direct), logical(1)))
  if (!length(direct)) return(plot)
  built <- ggplot2::ggplot_build(plot)
  for (i in direct) {
    layer <- plot$layers[[i]]
    scale <- built$plot$scales$get_scales(layer$cellstyle_aesthetic)
    if (is.null(scale) || !scale$is_discrete() || is.null(layer$data$group)) next
    data <- layer$data
    data$colour <- scale$map(data$group)
    plot$layers[[i]] <- .with_data(layer, data)
  }
  plot
}

.with_data <- function(layer, data) ggplot2::ggproto(NULL, layer, data = data)

# Colours of the series that count rows are named after, read again by restyle so the names follow a new palette.
.under_colours <- function(plot) {
  if (!inherits(plot$guides$guides$x, "GuideAxisUnder")) return(plot)
  built <- ggplot2::ggplot_build(plot)
  scale <- built$plot$scales$get_scales("colour") %||% built$plot$scales$get_scales("fill")
  guide <- .under_guide(plot, "x")
  guide$params$drawn <- if (!is.null(scale) && scale$is_discrete()) as.list(stats::setNames(scale$map(scale$get_limits()), scale$get_limits()))
  plot + ggplot2::guides(x = guide)
}

.under_guide <- function(plot, aesthetic) {
  old <- plot$guides$guides[[aesthetic]]
  if (inherits(old, "GuideAxisUnder")) return(ggplot2::ggproto(NULL, old))  # a copy: the earlier plot keeps its guide
  ggplot2::new_guide(available_aes = c("x", "y"), name = "axis", super = GuideAxisUnder)
}

.axis_names <- function(plot, aesthetic) {
  scale <- ggplot2::ggplot_build(plot)$layout[[paste0("panel_scales_", aesthetic)]][[1]]
  # Only ticks the axis shows: a scale's breaks can leave some groups unlabelled.
  if (scale$is_discrete()) return(list(discrete = TRUE, names = as.character(stats::na.omit(scale$get_breaks()))))
  # Breaks in data units for matching, and as the guide keys them (transformed, e.g. on a log axis).
  keyed <- stats::na.omit(scale$get_breaks())
  list(discrete = FALSE, names = as.character(scale$get_transformation()$inverse(keyed)), keyed = as.character(keyed))
}

group_axis <- function(plot, groups, axis = c("x", "y")) {
  if (!inherits(plot, "ggplot")) stop("plot must be a ggplot.", call. = FALSE)
  axis <- match.arg(axis)
  ticks <- .axis_names(plot, axis)
  if (!ticks$discrete) stop("group_axis needs named ticks on the ", axis, " axis.", call. = FALSE)
  if (is.null(names(groups))) {
    if (length(groups) != length(ticks$names)) stop(length(groups), " groups for ", length(ticks$names), " ticks.", call. = FALSE)
    names(groups) <- ticks$names
  }
  guide <- .under_guide(plot, axis)
  guide$params$groups <- c(guide$params$groups, list(unlist(groups)))
  plot + do.call(ggplot2::guides, stats::setNames(list(guide), axis))
}

counts_under <- function(plot, counts, title = NULL, colours = NULL) {
  if (!inherits(plot, "ggplot")) stop("plot must be a ggplot.", call. = FALSE)
  single <- is.null(dim(counts))
  counts <- if (single) matrix(counts, 1L, dimnames = list(title %||% "N", names(counts))) else as.matrix(counts)
  if (single) title <- NULL
  ticks <- .axis_names(plot, "x")
  if (!ticks$discrete) {
    # Names as written on the axis (dates too) match as text; numbers also match by value ("6" and "6.0").
    found <- match(colnames(counts), ticks$names)
    value <- suppressWarnings(as.numeric(colnames(counts)))
    numeric <- is.na(found) & !is.na(value)
    found[numeric] <- match(round(value[numeric], 9), round(suppressWarnings(as.numeric(ticks$names)), 9), incomparables = NA)
    colnames(counts)[!is.na(found)] <- ticks$keyed[found[!is.na(found)]]
    ticks$names <- ticks$keyed
  }
  missing <- setdiff(colnames(counts), ticks$names)
  if (length(missing))
    stop("not at an x tick: ", paste(missing, collapse = ", "), "; ticks are ", paste(ticks$names, collapse = ", "),
         if (!ticks$discrete) " (set breaks= on the x scale)", call. = FALSE)
  if (!is.null(title)) counts <- rbind(stats::setNames(rep(NA, ncol(counts)), colnames(counts)), counts)
  if (!is.null(title)) rownames(counts)[1] <- title
  built <- ggplot2::ggplot_build(plot)
  guide <- .under_guide(plot, "x")
  # Rows of earlier calls and this one line up by tick name.
  old <- guide$params$counts
  columns <- union(colnames(old), colnames(counts))
  pad <- function(m) if (is.null(m)) NULL else {
    out <- matrix(NA, nrow(m), length(columns), dimnames = list(rownames(m), columns))
    out[, colnames(m)] <- m
    out
  }
  guide$params$counts <- rbind(pad(old), pad(counts))
  # Given colours are kept (this call's win for its rows); a row named like a series takes the series' colour.
  guide$params$colours <- utils::modifyList(guide$params$colours %||% list(), as.list(colours))
  # The axis title moves below the group names, above the counts.
  # The title, given by the scale or by labs, moves into the guide and is no longer drawn on its own.
  scale <- plot$scales$get_scales("x")
  named <- !is.null(scale) && !inherits(scale$name, "waiver")
  guide$params$under_title <- (if (named) scale$name else built$plot$labels$x) %||% guide$params$under_title
  if (named) {
    plot$scales <- plot$scales$clone()
    i <- which(vapply(plot$scales$scales, function(s) "x" %in% s$aesthetics, logical(1)))[1]
    plot$scales$scales[[i]] <- scale$clone()
    plot$scales$scales[[i]]$name <- NULL
  }
  plot <- .under_colours(plot + ggplot2::guides(x = guide) + ggplot2::labs(x = NULL))
  # Row names sit left of the panel: widen the left margin where the y axis leaves too little room.
  current <- grDevices::dev.cur()
  grDevices::pdf(NULL)
  on.exit({ grDevices::dev.off(); if (current > 1) grDevices::dev.set(current) })
  theme <- .full_theme(plot)
  text <- ggplot2::calc_element("axis.text.x.bottom", theme)
  element <- list(size = text$size, family = text$family)
  gt <- ggplot2::ggplotGrob(plot)
  left <- sum(grid::convertWidth(gt$widths[seq_len(min(gt$layout$l[grepl("^panel", gt$layout$name)]) - 1L)], "mm", TRUE))
  first <- formatC(counts[, which.min(.axis_x(built, colnames(counts)))], format = "fg", big.mark = ",")
  need <- max(.text_mm(rownames(counts), element)) + 1.4 + max(.text_mm(first[!is.na(first)], element), 0) / 2 - left
  if (need > 0) {
    margin <- ggplot2::calc_element("plot.margin", theme)
    margin[4] <- margin[4] + grid::unit(need, "mm")
    kept <- (attr(plot, "cellstyle_theme") %||% ggplot2::theme()) + ggplot2::theme(plot.margin = margin)
    plot <- plot + ggplot2::theme(plot.margin = margin)
    attr(plot, "cellstyle_theme") <- kept
  }
  plot
}

# Positions of tick names along x, in the scale's own units.
.axis_x <- function(built, names) {
  scale <- built$layout$panel_scales_x[[1]]
  if (scale$is_discrete()) match(names, scale$get_limits()) else as.numeric(names)
}
