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
                        label = note$label, size = 6 / ggplot2::.pt, lineheight = 1, colour = "#000000")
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
