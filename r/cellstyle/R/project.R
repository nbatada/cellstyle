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

# Restyle an existing ggplot: the cellstyle look plus the project theme's colours wherever a mapped
# colour or fill takes only values the theme names. The theme enters as a scale, so the data and the legend
# change together; a scale with values the theme lacks is left as drawn, with a warning.
restyle <- function(plot, ..., path = NULL) {
  if (!inherits(plot, "ggplot")) stop("plot must be a ggplot.", call. = FALSE)
  colours <- project_theme(path)$colors
  mappings <- c(list(plot$mapping), lapply(plot$layers, function(layer) layer$mapping))
  for (aesthetic in c("colour", "fill")) {
    values <- unlist(lapply(seq_along(mappings), function(i) {
      quo <- mappings[[i]][[aesthetic]]
      data <- if (i > 1L && is.data.frame(plot$layers[[i - 1L]]$data)) plot$layers[[i - 1L]]$data else plot$data
      if (is.null(quo) || !is.data.frame(data)) NULL else as.character(unique(rlang::eval_tidy(quo, data)))
    }))
    if (length(values) && all(values %in% names(colours)))
      plot <- plot + (if (aesthetic == "colour") scale_colour_project(path = path) else scale_fill_project(path = path))
    else if (any(values %in% names(colours)))
      warning("restyle left the ", aesthetic, " scale as drawn: ", paste(setdiff(unique(values), names(colours)), collapse = ", "),
              " not in cellstyle.json, so ", paste(intersect(unique(values), names(colours)), collapse = ", "),
              " keep their drawn colours. Add the missing values to cellstyle.json.", call. = FALSE)
  }
  style_plot(plot, ...)
}
