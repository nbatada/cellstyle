# check_plot(plot): the R side of Python's cs.check. Reads a built ggplot and reports what can mislead a reader:
# colours that differ from cellstyle.json, bars not starting at zero, bars hiding the observations, rainbow colour
# scales, too many colours, and P values drawn by hand over many observations. Nothing is changed. status is WARN
# with any diagnostic, PARTIAL when something could not be verified, else PASS (only the listed checks passed).
.p_text <- "^\\s*(\\*{1,4}|n\\.?s\\.?|(adj(usted)?\\.?\\s*)?[pP](\\s*adj\\.?|\\s*value)?\\s*[=<\u2264]\\s*[0-9.].*)\\s*$"

check_plot <- function(plot, path = NULL) {
  if (inherits(plot, "patchwork")) {
    parts <- c(plot$patches$plots, list(.unpatched(plot)))
    reports <- lapply(Filter(function(p) inherits(p, "ggplot") && !inherits(p, "spacer"), parts), check_plot, path = path)
    diagnostics <- do.call(c, lapply(reports, `[[`, "diagnostics"))
    limitations <- unique(unlist(lapply(reports, `[[`, "limitations")))
    return(list(status = if (length(diagnostics)) "WARN" else if (any(vapply(reports, function(r) r$status == "PARTIAL", logical(1)))) "PARTIAL" else "PASS",
                diagnostics = diagnostics, limitations = limitations))
  }
  if (!inherits(plot, "ggplot")) stop("plot must be a ggplot.", call. = FALSE)
  built <- ggplot2::ggplot_build(plot)
  geoms <- vapply(plot$layers, function(l) class(l$geom)[1], character(1))
  diagnostics <- list()
  partial <- FALSE
  limitations <- "Text overlap and clipping are not measured here; look at the figure at its final size."
  warn <- function(code, message) diagnostics[[length(diagnostics) + 1L]] <<- list(code = code, message = message)
  colours <- project_theme(path)$colors
  for (a in c("colour", "fill")) {
    scale <- built$plot$scales$get_scales(a)
    if (is.null(scale)) next
    if (scale$is_discrete()) {
      limits <- stats::na.omit(scale$get_limits())
      shown <- !identical(.current_guide(plot, a), "none") && !identical(scale$guide, "none")
      if (shown && length(limits) > 8)
        warn("TOO_MANY_COLOURS", paste0("More than eight ", a, "s in one legend cannot be told apart reliably; label groups on the data or facet."))
      # Compared as RGB: "red" and "#FF0000" are one colour.
      hex <- function(x) grDevices::rgb(t(grDevices::col2rgb(x)), maxColorValue = 255)
      drawn <- stats::setNames(hex(scale$map(limits)), limits)
      for (name in intersect(names(colours), limits)) if (!identical(drawn[[name]], hex(colours[[name]])))
        warn("THEME_COLOUR_CONFLICT", paste0('"', name, '" is drawn in ', drawn[[name]], " but cellstyle.json gives it ",
                                             colours[[name]], ". Call restyle(p), or use scale_", a, "_project()."))
    } else {
      # Hues sweeping round the wheel with lightness going up and down: jet, rainbow, turbo.
      ramp <- grDevices::convertColor(t(grDevices::col2rgb(scale$map(seq(min(scale$get_limits()), max(scale$get_limits()), length.out = 9)))) / 255, "sRGB", "Luv")
      hue <- atan2(ramp[, 3], ramp[, 2]) * 180 / pi
      travel <- sum(abs((diff(hue) + 180) %% 360 - 180))
      if (travel > 180 && length(unique(sign(diff(ramp[, 1])))) > 1)
        warn("RAINBOW_COLORMAP", paste0("The ", a, " scale runs through the rainbow: it is not perceptually uniform and fails for colour-blind readers; use viridis or a diverging scale."))
    }
  }
  bars <- geoms %in% c("GeomBar", "GeomCol")
  if (any(bars)) {
    params <- built$layout$panel_params[[1]]
    flipped <- inherits(plot$coordinates, "CoordFlip") || any(vapply(built$data[bars], function(d) isTRUE(d$flipped_aes[1]), logical(1)))
    value <- if (flipped) params$x else params$y
    scale <- built$plot$scales$get_scales(if (inherits(plot$coordinates, "CoordFlip") || !flipped) "y" else "x")
    linear <- is.null(scale) || identical(scale$get_transformation()$name, "identity")
    if (!is.null(value$continuous_range) && linear && min(value$continuous_range) > 0)
      warn("BAR_NOT_FROM_ZERO", "Bar length encodes the value, so the value axis must start at zero; start at zero or draw points instead.")
    if (any(geoms %in% c("GeomErrorbar", "GeomLinerange", "GeomPointrange")) && !any(geoms == "GeomPoint"))
      warn("BARS_HIDE_OBSERVATIONS", "Bars with error bars hide the observations; show every point or state n per group.")
  }
  texts <- unlist(lapply(seq_along(plot$layers), function(i) if (grepl("Text|Label", geoms[i])) as.character(built$data[[i]]$label)))
  if (is.null(attr(plot, "cellstyle_stats")) && any(grepl(.p_text, texts, perl = TRUE))) {
    # Points are counted per group only on an axis of group names; a numeric x has no groups to count.
    grouped <- built$layout$panel_scales_x[[1]]$is_discrete()
    many <- any(geoms == "GeomViolin") || grouped && any(vapply(which(geoms == "GeomPoint"), function(i) {
      d <- built$data[[i]]
      nrow(d) && max(table(d$PANEL, round(d$x))) > 100  # per group within each facet
    }, logical(1)))
    if (many) warn("P_VALUE_FROM_CELLS", "A P value is drawn over a distribution of many observations (a violin, or more than 100 points per group): it usually comes from testing cells, which are not independent. Test one value per donor (compare_groups(..., unit = )).")
    else { partial <- TRUE; limitations <- c(limitations, "P values drawn by hand: the test and its n are not verified.") }
  }
  list(status = if (length(diagnostics)) "WARN" else if (partial) "PARTIAL" else "PASS", diagnostics = diagnostics, limitations = limitations)
}
