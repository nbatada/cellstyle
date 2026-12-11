# Honeycomb plots, as cs.pl.honeycomb in Python: one packed hexagon of dots per group, each dot a cell.

.hc_lattice <- function(n) {
  k <- floor(sqrt(n)) + 2
  grid <- expand.grid(i = -k:k, j = -k:k)
  x <- round(grid$i + grid$j / 2, 9)
  y <- round(grid$j * sqrt(3) / 2, 9)
  ring <- pmax(abs(grid$i), abs(grid$j), abs(grid$i + grid$j))
  keep <- order(ring, sqrt(x^2 + y^2), atan2(y, x))[seq_len(n)]
  points <- cbind(x[keep], y[keep])
  points[order(points[, 1], points[, 2]), , drop = FALSE]
}

.hc_pack <- function(radii, targets = matrix(0, length(radii), 2)) {
  centres <- matrix(0, length(radii), 2)
  centres[1, ] <- targets[1, ]
  for (n in seq_along(radii)[-1]) {
    r <- radii[n]
    placed <- seq_len(n - 1)
    pairs <- if (length(placed) > 1) t(utils::combn(placed, 2)) else matrix(integer(), 0, 2)
    a <- pairs[, 1]; b <- pairs[, 2]
    da <- radii[a] + r; db <- radii[b] + r
    gap <- centres[b, , drop = FALSE] - centres[a, , drop = FALSE]
    d <- sqrt(rowSums(gap^2))
    near <- d < da + db
    a <- a[near]; da <- da[near]; db <- db[near]; gap <- gap[near, , drop = FALSE]; d <- d[near]
    along <- (da^2 - db^2 + d^2) / (2 * d)
    unit <- gap / d
    side <- sqrt(pmax(da^2 - along^2, 0)) * cbind(-unit[, 2], unit[, 1])
    base <- centres[a, , drop = FALSE] + along * unit
    reach <- max(sqrt(rowSums(sweep(centres[placed, , drop = FALSE], 2, centres[1, ])^2)) + radii[placed])
    spots <- rbind(base + side, base - side, centres[1, ] + c(reach + r, 0))
    free <- apply(spots, 1, function(s) all(sqrt(colSums((t(centres[placed, , drop = FALSE]) - s)^2)) >= radii[placed] + r - 1e-9))
    spots <- spots[free, , drop = FALSE]
    centres[n, ] <- spots[which.min(sqrt(rowSums(sweep(spots, 2, targets[n, ])^2))), ]
  }
  centres
}

.hc_tint <- function(colour, share) {
  rgb <- grDevices::col2rgb(colour)[, 1] / 255
  grDevices::rgb(t(rgb + (1 - rgb) * share))
}

#' Honeycomb plot: one hexagon of dots per group, largest in the middle, each dot a cell
#'
#' Cells pooled across replicates: an overview of group size and condition balance, not evidence of a difference.
#' @param data A per-cell data frame (e.g. Seurat meta.data).
#' @param group Column of groups: cell type, cluster or clonotype.
#' @param color Categorical column (condition, tissue) drawn as contiguous blocks, or a numeric column drawn
#'   low to high left to right.
#' @param replicate Optional donor or sample column: each colour block is split by replicate, darkest first.
#' @param outline Optional logical column: its TRUE cells get a dark ring.
#' @param facet Optional column: one panel per value, a group keeps its position in every panel.
#' @param arrange "size" (largest in the middle), "bias" (two colours: first-enriched left, second-enriched right),
#'   or a named vector of group to lineage, so groups of one lineage sit together.
#' @param balance "scale" scales every colour (and panel) to the smallest total, "downsample" draws that many
#'   cells (seed), NULL draws the counts as they are.
#' @param per Cells per dot; default 1, or a round number that keeps the plot under about 5,000 dots.
#' @param min_size,top Groups below min_size cells or beyond the top largest are counted beneath the plot.
#' @param label Name the n largest groups, or a vector of groups. label_by: a column whose most common value
#'   per group is shown instead of the name (CDR3, V gene). Names that would cover another name or another
#'   group's dots are left out and counted.
#' @param mark "shared" rings groups found in more than one colour; or a named list, list(Known = groups).
#' @return A styled ggplot; figure_caption() states n, balancing and pooling.
#' @export
honeycomb <- function(data, group, color, replicate = NULL, outline = NULL, facet = NULL, arrange = "size",
                      order = NULL, palette = NULL, balance = "scale", per = NULL, min_size = 2, top = 100,
                      label = 10, label_by = NULL, mark = NULL, seed = 0, output = NULL) {
  keys <- c(group, replicate, outline, facet, label_by, color)
  if (!all(keys %in% names(data))) stop("Columns not found: ", paste(setdiff(keys, names(data)), collapse = ", "), call. = FALSE)
  if (anyNA(data[keys])) stop(paste(keys, collapse = ", "), " must not have missing values.", call. = FALSE)
  numeric <- is.numeric(data[[color]])
  levels <- if (numeric) "cells" else if (!is.null(order)) order else if (is.factor(data[[color]])) levels(droplevels(data[[color]])) else sort(unique(as.character(data[[color]])))
  if (!numeric && !is.null(order) && !all(unique(as.character(data[[color]])) %in% order))
    stop("order must include every observed ", color, " value.", call. = FALSE)
  data$.level <- if (numeric) "cells" else as.character(data[[color]])
  data$.rep <- if (is.null(replicate)) "" else as.character(data[[replicate]])
  data$.ring <- if (is.null(outline)) FALSE else as.logical(data[[outline]])
  data$.panel <- if (is.null(facet)) "" else as.character(data[[facet]])
  data$.group <- as.character(data[[group]])
  data <- data[data$.level %in% levels, ]
  panels <- if (is.null(facet)) "" else if (is.factor(data[[facet]])) levels(droplevels(data[[facet]])) else sort(unique(data$.panel))
  counts <- stats::aggregate(list(n = rep(1L, nrow(data))), data[c(".panel", ".group", ".level", ".rep", ".ring")], sum)
  raw <- tapply(counts$n, counts$.level, sum)
  levels <- levels[levels %in% names(raw)]
  cell <- paste(counts$.panel, counts$.level, sep = "\r")
  totals <- tapply(counts$n, cell, sum)
  depth <- min(totals)
  balanced <- !is.null(balance) && !numeric && any(totals != depth)
  if (balanced && balance == "scale") {
    counts$n <- round(counts$n * depth / totals[cell])
  } else if (balanced && balance == "downsample") {
    set.seed(seed)
    for (block in split(seq_len(nrow(counts)), list(counts$.panel, counts$.level), drop = TRUE)) {
      cells <- rep(block, counts$n[block])
      counts$n[block] <- tabulate(match(cells[sample.int(length(cells), depth)], block), length(block))
    }
  } else if (balanced) stop('balance must be "scale", "downsample" or NULL.', call. = FALSE)
  sizes <- sort(tapply(counts$n, counts$.group, sum), decreasing = TRUE)
  shown <- utils::head(names(sizes)[sizes >= min_size], top)
  if (is.null(per)) {
    need <- sum(sizes[shown]) / 5000
    steps <- as.vector(outer(c(1, 2, 5), 10^(0:11)))
    per <- if (need <= 1) 1 else steps[steps >= need][1]
  }
  counts$dots <- round(counts$n / per)
  counts <- counts[counts$.group %in% shown & counts$dots > 0, ]
  per_panel <- stats::aggregate(dots ~ .panel + .group, counts, sum)
  largest <- tapply(per_panel$dots, per_panel$.group, max)
  shown <- shown[shown %in% names(largest)]
  if (!length(shown)) stop("No ", group, " group has ", max(min_size, per), " or more cells; lower min_size or per.", call. = FALSE)
  radii <- vapply(shown, function(g) max(sqrt(rowSums(.hc_lattice(largest[[g]])^2))) + 1.5, numeric(1))
  named <- if (is.numeric(label)) utils::head(shown, label) else intersect(label, shown)
  text <- if (is.null(label_by)) stats::setNames(shown, shown) else
    vapply(split(as.character(data[[label_by]]), data$.group)[shown], function(v) names(which.max(table(v))), character(1))
  size <- .role_size(8, .72)
  panel_pt <- 45 / 25.4 * 72
  shares <- tapply(counts$dots, list(factor(counts$.group, shown), factor(counts$.level, levels)), sum)
  shares[is.na(shares)] <- 0
  lineage <- NULL
  if (identical(arrange, "bias")) {
    if (length(levels) != 2) stop('arrange = "bias" needs exactly two colour levels.', call. = FALSE)
    bias <- shares[, 2] / rowSums(shares) - .5
    targets <- function(room) cbind(bias * 2 * sqrt(sum(room^2)), 0)
  } else if (identical(arrange, "size")) {
    targets <- function(room) matrix(0, length(shown), 2)
  } else {
    lineage <- ifelse(shown %in% names(arrange), arrange[shown], "other")
    families <- unique(lineage)
    angle <- 2 * pi * (match(lineage, families) - 1) / length(families)
    targets <- function(room) .6 * sqrt(sum(room^2)) * cbind(cos(angle), sin(angle)) * (length(families) > 1)
  }
  # Labelled groups keep a band above the hexagon for their name, at the scale the packing ends up with.
  unit <- 2.2 * sqrt(sum(radii^2)) / panel_pt
  for (i in 1:4) {
    room <- radii + 1.6 * size * unit * (shown %in% named)
    centres <- .hc_pack(room, targets(room))
    previous <- unit
    unit <- max(diff(range(c(centres[, 1] - room, centres[, 1] + room))), diff(range(c(centres[, 2] - radii, centres[, 2] + room)))) / panel_pt
    if (abs(unit - previous) <= .02 * previous) break
  }
  rownames(centres) <- names(radii) <- names(room) <- shown
  ringed <- if (identical(mark, "shared")) shown[rowSums(shares > 0) > 1] else if (is.list(mark)) intersect(mark[[1]], shown) else intersect(mark, shown)
  colours <- if (is.null(palette)) {
    known <- project_theme()$colors
    free <- setdiff(.editorial, tolower(known))
    stats::setNames(ifelse(levels %in% names(known), known[levels], free[seq_along(levels)]), levels)
  } else .identity_values(palette)[levels]
  if (anyNA(colours)) stop("Supply a colour for each ", color, " value (palette =).", call. = FALSE)
  replicates <- sort(unique(data$.rep))
  tints <- stats::setNames(if (length(replicates) > 1) seq(0, .6, length.out = length(replicates)) else 0, replicates)
  counts <- counts[order(match(counts$.panel, panels), match(counts$.group, shown), match(counts$.level, levels), counts$.rep, counts$.ring), ]
  dots <- do.call(rbind, lapply(split(counts, list(counts$.panel, counts$.group), drop = TRUE), function(block) {
    g <- block$.group[1]
    points <- sweep(.hc_lattice(sum(block$dots)), 2, centres[g, ], "+")
    cells <- block[rep(seq_len(nrow(block)), block$dots), ]
    value <- if (numeric) unlist(lapply(seq_len(nrow(block)), function(i) {  # values stay with their replicate and outline
      v <- sort(data[[color]][data$.group == g & data$.panel == block$.panel[i] & data$.rep == block$.rep[i] & data$.ring == block$.ring[i]])
      vapply(split(v, ceiling(seq_along(v) * block$dots[i] / length(v))), mean, numeric(1))
    })) else NA
    data.frame(panel = block$.panel[1], x = points[, 1], y = points[, 2], ring = cells$.ring, value = value,
               fill = if (numeric) NA else mapply(function(l, r) .hc_tint(colours[[l]], tints[match(r, replicates)]), cells$.level, cells$.rep))
  }))
  dots$panel <- factor(dots$panel, panels)
  circle <- seq(0, 2 * pi, length.out = 13)[-13]
  polygons <- data.frame(panel = rep(dots$panel, each = 12), id = rep(seq_len(nrow(dots)), each = 12),
                         x = rep(dots$x, each = 12) + .45 * cos(circle), y = rep(dots$y, each = 12) + .45 * sin(circle),
                         ring = rep(dots$ring, each = 12), value = rep(dots$value, each = 12), fill = rep(dots$fill, each = 12))
  if (!numeric)  # a zero-area polygon per colour, so each condition keeps its legend key when every dot is tinted
    polygons <- rbind(polygons, data.frame(panel = polygons$panel[1], id = -seq_along(levels), x = polygons$x[1], y = polygons$y[1],
                                           ring = FALSE, value = NA, fill = vapply(levels, function(l) .hc_tint(colours[[l]], 0), character(1))))
  p <- ggplot2::ggplot(polygons, ggplot2::aes(.data$x, .data$y, group = .data$id)) + ggplot2::coord_fixed(clip = "off")
  p <- p + if (numeric) ggplot2::geom_polygon(ggplot2::aes(fill = .data$value, linewidth = .data$ring), colour = "#000000") else
    ggplot2::geom_polygon(ggplot2::aes(fill = .data$fill, linewidth = .data$ring), colour = "#000000")
  p <- p + ggplot2::scale_linewidth_manual(values = c(`FALSE` = 0, `TRUE` = .15), guide = "none") +
    ggplot2::guides(fill = if (numeric) "colourbar" else ggplot2::guide_legend(override.aes = list(linewidth = 0)))
  if (numeric) {
    p <- p + scale_fill_positive(name = color)
  } else {
    keys <- vapply(levels, function(l) .hc_tint(colours[[l]], 0), character(1))
    p <- p + ggplot2::scale_fill_identity(guide = "legend", breaks = keys, name = color,
                                          labels = sprintf("%s (%s)", levels, format(raw[levels], big.mark = ",", trim = TRUE)))
  }
  if (length(ringed)) {
    drawn <- unique(counts[counts$.group %in% ringed, c(".panel", ".group")])
    turn <- seq(0, 2 * pi, length.out = 49)
    rings <- data.frame(panel = factor(rep(drawn$.panel, each = 49), panels), id = rep(paste(drawn$.panel, drawn$.group), each = 49),
                        x = rep(centres[drawn$.group, 1], each = 49) + rep(radii[drawn$.group] - .9, each = 49) * cos(turn),
                        y = rep(centres[drawn$.group, 2], each = 49) + rep(radii[drawn$.group] - .9, each = 49) * sin(turn))
    p <- p + ggplot2::geom_path(data = rings, ggplot2::aes(.data$x, .data$y, group = .data$id), linewidth = .25, inherit.aes = FALSE)
  }
  # A name that would cover a larger group's name or another group's dots is left out.
  width <- function(s) .55 * size * unit * nchar(s)
  kept <- character(); dropped <- 0
  for (g in named) {
    box <- c(centres[g, 1] - width(text[[g]]) / 2, centres[g, 2] + radii[[g]] - .6,
             centres[g, 1] + width(text[[g]]) / 2, centres[g, 2] + radii[[g]] - .6 + 1.3 * size * unit)
    others <- setdiff(shown, g)
    nearest <- cbind(pmin(pmax(centres[others, 1], box[1]), box[3]), pmin(pmax(centres[others, 2], box[2]), box[4]))
    clash <- box[1] < min(centres[, 1] - room) || box[3] > max(centres[, 1] + room) || any(sqrt(rowSums((nearest - centres[others, , drop = FALSE])^2)) < radii[others] - 1) ||
      any(vapply(kept, function(k) abs(centres[k, 1] - centres[g, 1]) < (width(text[[k]]) + width(text[[g]])) / 2 &&
                   abs(centres[k, 2] + radii[[k]] - centres[g, 2] - radii[[g]]) < 1.3 * size * unit, logical(1)))
    if (clash) dropped <- dropped + 1 else kept <- c(kept, g)
  }
  if (length(kept)) {
    labels <- do.call(rbind, lapply(panels, function(panel) {
      here <- kept[kept %in% unique(counts$.group[counts$.panel == panel])]
      data.frame(panel = factor(rep(panel, length(here)), panels), x = centres[here, 1], y = centres[here, 2] + radii[here] - .6, text = text[here])
    }))
    p <- p + ggplot2::geom_text(data = labels, ggplot2::aes(.data$x, .data$y, label = .data$text), vjust = 0,
                                size = size / ggplot2::.pt, colour = "#000000", inherit.aes = FALSE)
  }
  if (!is.null(lineage) && length(unique(lineage)) > 1) {
    heads <- do.call(rbind, lapply(unique(lineage), function(family) {
      turn <- 2 * pi * (match(family, unique(lineage)) - 1) / length(unique(lineage))
      members <- lineage == family
      far <- max(centres[members, , drop = FALSE] %*% c(cos(turn), sin(turn)) + room[members])
      data.frame(x = far * cos(turn), y = far * sin(turn), text = family, h = (1 - sign(round(cos(turn), 1))) / 2, v = (1 - sign(round(sin(turn), 1))) / 2)
    }))
    p <- p + ggplot2::geom_text(data = heads, ggplot2::aes(.data$x, .data$y, label = .data$text, hjust = .data$h, vjust = .data$v),
                                size = size / ggplot2::.pt, fontface = "bold", colour = "#000000", inherit.aes = FALSE)
  }
  hidden <- length(sizes) - length(shown)
  notes <- c(if (dropped) sprintf("%d %s left out for space", dropped, if (dropped == 1) "name" else "names"),
             if (per > 1) sprintf("1 dot = %s cells", format(per, big.mark = ",")),
             if (hidden) sprintf("%s smaller groups not shown", format(hidden, big.mark = ",")),
             if (identical(arrange, "bias")) sprintf("\u2190 %s-enriched   %s-enriched \u2192", levels[1], levels[2]))
  if (!is.null(facet)) p <- p + ggplot2::facet_wrap(ggplot2::vars(.data$panel), nrow = 1, drop = FALSE)
  p <- p + ggplot2::labs(x = NULL, y = NULL, caption = if (length(notes)) paste(notes, collapse = "\n")) +
    theme_cellstyle("manuscript")
  attr(p, "cellstyle_theme") <- ggplot2::theme(legend.key.size = ggplot2::unit(2.5, "mm"), axis.line = ggplot2::element_blank(), axis.text = ggplot2::element_blank(), axis.ticks = ggplot2::element_blank(),
                   plot.caption = ggplot2::element_text(hjust = 0, size = size), strip.background = ggplot2::element_blank())
  described <- sprintf("Honeycomb: one dot per %s, grouped by %s, %d groups shown%s.", if (per == 1) "cell" else paste(format(per, big.mark = ","), "cells"),
                       group, length(shown), if (hidden) sprintf(" (%s smaller not shown)", format(hidden, big.mark = ",")) else "")
  if (!numeric) described <- paste0(described, " Cells per ", color, ": ", paste(levels, format(raw[levels], big.mark = ",", trim = TRUE), collapse = ", "), ".",
                                   if (balanced) sprintf(" %s to %s cells each%s.", if (balance == "scale") "Scaled" else sprintf("Downsampled (seed %d)", seed),
                                                         format(depth, big.mark = ","), if (is.null(facet)) "" else " per panel"))
  if (!is.null(replicate)) described <- paste0(described, " Shades within a colour: ", replicate, " ", paste(replicates, collapse = ", "), ", dark to light.")
  size_mm <- c(width = 70 + 50 * (length(panels) - 1), height = 60)
  styled <- style_plot(p, size_mm = size_mm, output = output)
  attr(styled, "cellstyle_caption") <- paste(described, "Cells pooled across replicates; descriptive only.")
  if (is.null(output)) styled else invisible(styled)
}
