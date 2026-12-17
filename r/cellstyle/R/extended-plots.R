.marker_label <- function(label) {
  if (!is.character(label) || length(label) != 1L || is.na(label) || !nzchar(trimws(label)))
    stop("Supply a nonempty measurement or interval label.", call. = FALSE)
}

.readable_linear_breaks <- function(limits) {
  lo <- limits[[1]]
  hi <- limits[[2]]
  if (lo == hi) {
    padding <- max(abs(lo), 1) * .05
    lo <- lo - padding
    hi <- hi + padding
  }
  target <- (hi - lo) / 2
  unit <- 10^floor(log10(target))
  choices <- c(1, 2, 2.5, 5, 10) * unit
  step <- max(choices[choices <= target])
  first <- ceiling(lo / step - 1e-9) * step
  last <- floor(hi / step + 1e-9) * step
  seq(first, last + step * .1, by = step)
}

forest_plot <- function(data, label, estimate, lower, upper, interval_label, reference = NULL,
                        log_scale = FALSE, output = NULL) {
  .marker_label(interval_label)
  if (!is.data.frame(data) || !nrow(data) || !all(c(label, estimate, lower, upper) %in% names(data)))
    stop("Supply a nonempty data frame and existing columns.", call. = FALSE)
  if (anyNA(data[[label]]) || anyDuplicated(as.character(data[[label]])))
    stop("Supply one clearly identified row per estimate.", call. = FALSE)
  for (nm in c(estimate, lower, upper))
    if (!is.numeric(data[[nm]]) || any(!is.finite(data[[nm]])))
      stop("Estimates and bounds must be finite numeric values.", call. = FALSE)
  if (any(data[[lower]] > data[[upper]])) stop("Bounds must be ordered.", call. = FALSE)
  if (!is.null(reference)) .scalar_number(reference, "reference")
  if (log_scale && any(c(data[[lower]], data[[estimate]], reference) <= 0))
    stop("A log scale requires positive values and reference.", call. = FALSE)
  d <- data.frame(id = factor(data[[label]], levels = rev(data[[label]])), value = data[[estimate]],
                  lo = data[[lower]], hi = data[[upper]])
  p <- ggplot2::ggplot(d, ggplot2::aes(.data$value, .data$id))
  if (!is.null(reference)) p <- p + ggplot2::geom_vline(xintercept = reference, linetype = 2, colour = "#777777")
  p <- p + ggplot2::geom_segment(ggplot2::aes(x = .data$lo, xend = .data$hi, yend = .data$id)) +
    ggplot2::geom_point(colour = "#1764AB", size = 2) +
    ggplot2::labs(x = paste0(estimate, " (", interval_label, ")"), y = NULL)
  if (log_scale) p <- p + ggplot2::scale_x_log10()
  style_plot(p, size_mm = c(120, max(48, 22 + 5*nrow(d))), output = output)
}

.distribution_rows <- function(data, x, y, hue = NULL) {
  .columns(data, x, y)
  if (!nrow(data) || any(!is.finite(data[[y]])) || anyNA(data[[x]]))
    stop("Supply finite measurements and identified groups.", call. = FALSE)
  category <- function(v) {
    if (is.factor(v)) return(v)
    levels <- if (is.numeric(v) || inherits(v, c("Date", "POSIXct", "POSIXlt"))) sort(unique(v)) else unique(v)
    factor(v, levels = levels)
  }
  d <- data.frame(group = category(data[[x]]), value = data[[y]])
  if (!is.null(hue)) {
    if (!hue %in% names(data) || anyNA(data[[hue]]) || hue %in% c(x,y))
      stop("hue must identify a separate nonmissing group column.", call. = FALSE)
    d$id <- category(data[[hue]])
  } else d$id <- d$group
  d
}

paired_distribution <- function(data, pair, x, y, order = NULL, output = NULL) {
  d <- .distribution_rows(data, x, y)
  if (!pair %in% names(data) || anyNA(data[[pair]]) || pair %in% c(x,y))
    stop("Supply a separate, nonmissing pair identifier.", call. = FALSE)
  d$id <- data[[pair]]
  if (anyDuplicated(d[c("id","group")])) stop("Duplicate pair and condition.", call. = FALSE)
  if (!is.null(order)) {
    if (anyNA(order) || anyDuplicated(order) || !all(as.character(d$group) %in% order))
      stop("order must include each observed condition once.", call. = FALSE)
    d$group <- factor(d$group, levels = order)
  }
  if (nlevels(d$group) < 2) stop("Supply at least two conditions.", call. = FALSE)
  d$slot <- as.integer(d$group)
  # A segment requires measurements at both adjacent visits for the same ID.
  next_visit <- transform(d, slot = d$slot - 1L)
  edges <- merge(d, next_visit, by = c("id", "slot"), suffixes = c("", ".next"))
  p <- ggplot2::ggplot(d, ggplot2::aes(.data$slot, .data$value)) +
    ggplot2::geom_segment(data = edges, ggplot2::aes(xend = .data$slot + 1L, yend = .data$value.next),
                           linewidth = .35, colour = "#999999") +
    ggplot2::geom_point(colour = "#1764AB", size = 1.6) +
    ggplot2::stat_summary(ggplot2::aes(group = .data$slot), fun.min = function(v) stats::quantile(v,.25),
              fun.max = function(v) stats::quantile(v,.75), geom = "linerange", orientation = "x") +
    ggplot2::stat_summary(ggplot2::aes(group = .data$slot), fun = stats::median, geom = "point",
                          shape = 21, fill = "white", orientation = "x") +
    ggplot2::scale_x_continuous(breaks = seq_len(nlevels(d$group)), labels = levels(d$group),
                                limits = c(.5,nlevels(d$group)+.5)) +
    ggplot2::scale_y_continuous(breaks = .readable_linear_breaks) +
    ggplot2::labs(x = x, y = y)
  style_plot(p, output = output)
}
