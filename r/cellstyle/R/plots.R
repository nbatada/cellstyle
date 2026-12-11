.require_optional <- function(package) {
  if (!requireNamespace(package, quietly = TRUE))
    stop("This helper requires the optional package '", package, "'. Install it with install.packages('", package, "').", call. = FALSE)
}
.columns <- function(data, x, y) {
  if (!is.data.frame(data)) stop("data must be a data frame.", call. = FALSE)
  for (column in list(x, y)) {
    if (!is.character(column) || length(column) != 1L || is.na(column) || !column %in% names(data))
      stop("x and y must name existing data-frame columns.", call. = FALSE)
  }
  if (!is.numeric(data[[y]]) || any(!is.finite(data[[y]]) & !is.na(data[[y]])))
    stop("y must be numeric, with finite values or NA.", call. = FALSE)
}

replicate_distribution <- function(data, x, y, order = NULL, palette = NULL, alpha = 1, point_size = 1.5, output = NULL) {
  .require_optional("ggbeeswarm")
  .columns(data, x, y)
  .scalar_number(alpha, "alpha", 0, 1)
  .scalar_number(point_size, "point_size", .Machine$double.eps)
  groups <- data[[x]]
  if (!is.atomic(groups) || anyNA(groups)) stop("x must contain nonmissing categorical identities.", call. = FALSE)
  if (is.null(order)) {
    order <- if (is.factor(groups)) levels(groups) else if (is.numeric(groups)) sort(unique(groups)) else unique(groups)
  }
  order <- as.character(order)
  if (!length(order) || anyNA(order) || anyDuplicated(order) || !all(as.character(groups) %in% order))
    stop("order must contain every observed identity exactly once; additional empty levels are allowed.", call. = FALSE)
  if (is.null(palette)) palette <- stats::setNames(editorial_vivid(length(order)), order)
  palette <- .identity_values(palette)
  if (!all(order %in% names(palette))) stop("palette must name every displayed identity.", call. = FALSE)
  d <- data.frame(.cellstyle_group = factor(as.character(groups), levels = order), .cellstyle_value = data[[y]])
  summary <- do.call(rbind, lapply(order, function(group) {
    v <- d$.cellstyle_value[d$.cellstyle_group == group]
    v <- v[!is.na(v)]
    if (!length(v)) return(NULL)
    q <- stats::quantile(v, c(.25, .5, .75), type = 7, names = FALSE)
    data.frame(.cellstyle_group = group, q1 = q[1], median = q[2], q3 = q[3])
  }))
  if (is.null(summary)) summary <- data.frame(.cellstyle_group = character(), q1 = numeric(), median = numeric(), q3 = numeric())
  summary$.cellstyle_group <- factor(summary$.cellstyle_group, levels = order)
  p <- ggplot2::ggplot(d, ggplot2::aes(x = .data$.cellstyle_group, y = .data$.cellstyle_value)) +
    ggbeeswarm::geom_beeswarm(ggplot2::aes(colour = .data$.cellstyle_group), method = "swarm", alpha = alpha, size = point_size, show.legend = FALSE) +
    ggplot2::geom_linerange(data = summary, ggplot2::aes(x = .data$.cellstyle_group, ymin = .data$q1, ymax = .data$q3), inherit.aes = FALSE, colour = "#000000", linewidth = .55) +
    ggplot2::geom_point(data = summary, ggplot2::aes(x = .data$.cellstyle_group, y = .data$median), inherit.aes = FALSE, shape = 21, fill = "white", colour = "#000000", size = 2, stroke = .4) +
    scale_colour_cellstyle(palette) + ggplot2::scale_x_discrete(limits = order, drop = FALSE) +
    ggplot2::labs(x = x, y = y)
  attr(p, "cellstyle_size_mm") <- c(width = 90 + 15 * max(0, length(order) - 3), height = 60)
  style_plot(p, output = output)
}

quantitative_scatter <- function(data, x, y, color = "#1764AB", alpha = 1, point_size = 1.5, fit = FALSE, output = NULL) {
  .columns(data, x, y)
  if (!is.numeric(data[[x]]) || any(!is.finite(data[[x]]) & !is.na(data[[x]]))) stop("x must be numeric, with finite values or NA.", call. = FALSE)
  .scalar_number(alpha, "alpha", 0, 1)
  .scalar_number(point_size, "point_size", .Machine$double.eps)
  if (!is.logical(fit) || length(fit) != 1L || is.na(fit)) stop("fit must be TRUE or FALSE.", call. = FALSE)
  p <- ggplot2::ggplot(data, ggplot2::aes(x = .data[[x]], y = .data[[y]])) + ggplot2::geom_point(shape = 21, fill = color, colour = "#000000", stroke = .35 / 2.845276, alpha = alpha, size = point_size) + ggplot2::labs(x = x, y = y)
  if (fit) {
    usable <- stats::complete.cases(data[c(x, y)])
    if (sum(usable) < 2L || length(unique(data[[x]][usable])) < 2L) stop("A linear fit requires at least two distinct complete x values.", call. = FALSE)
    note <- .fit_note(data, x, y)
    fit <- is.finite(note$table$p)
    # The line and band are drawn from the model the note reports, so a scale added later cannot change the fit.
    model <- stats::lm(.y ~ .x, data.frame(.x = data[[x]][usable], .y = data[[y]][usable]))
    drawn <- data.frame(.x = seq(min(data[[x]][usable]), max(data[[x]][usable]), length.out = 100L))
    drawn <- cbind(drawn, suppressWarnings(stats::predict(model, drawn, interval = "confidence", level = .95)))
    if (all(is.finite(drawn$lwr))) p <- p + ggplot2::geom_ribbon(data = drawn, ggplot2::aes(x = .data$.x, ymin = .data$lwr, ymax = .data$upr),
                                                               inherit.aes = FALSE, fill = "#000000", alpha = .12)
    p <- p + ggplot2::geom_line(data = drawn, ggplot2::aes(x = .data$.x, y = .data$fit), inherit.aes = FALSE, colour = "#000000", linewidth = .5)
    if (fit) p <- p + ggplot2::annotate("text", x = if (note$left) -Inf else Inf, y = Inf, hjust = if (note$left) -.1 else 1.1, vjust = 1.2,
                        label = note$label, size = 7.5 / ggplot2::.pt, lineheight = 1, colour = "#000000")
  }
  attr(p, "cellstyle_size_mm") <- c(width = 90, height = 48)
  p <- style_plot(p, output = output)
  if (fit) {
    attr(p, "cellstyle_stats") <- note$table
    attr(p, "cellstyle_caption") <- note$caption
  }
  p
}

repel_labels <- function(data, mapping, ..., seed = 0L, max.overlaps = Inf) {
  .require_optional("ggrepel")
  ggrepel::geom_text_repel(data = data, mapping = mapping, ..., seed = seed, max.overlaps = max.overlaps, inherit.aes = FALSE)
}
