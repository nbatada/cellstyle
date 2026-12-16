#' Apply manuscript styling to a native ggplot
#' @param plot A ggplot, including a single Seurat ggplot.
#' @param size_mm Optional width and height in millimetres.
#' @param output Optional new PDF, SVG or PNG path.
#' @param group_titles Keep the title of an axis whose ticks are names (cell types, arms, gene sets).
#'   FALSE hides it: the names say what the axis shows. Numeric axes always keep their title.
#' @param target "paper" (8 pt, 90 x 60 mm) or "slide" (18 pt, 300 x 150 mm, heavier lines).
#' @param fit Fit tick labels and legends to the final size: rotate tick labels only where they collide,
#'   shrink crowded labels to no less than 5 pt (paper), move or wrap a legend that does not fit.
#' @return The styled ggplot, with planned physical size in cellstyle_size_mm.
#' @export
style_plot <- function(plot, size_mm = NULL, output = NULL, group_titles = FALSE, target = c("paper", "slide"), fit = TRUE, print_mm = NULL) {
  if (!inherits(plot, "ggplot")) stop("plot must be a ggplot.", call. = FALSE)
  if (inherits(plot, "patchwork")) stop("style_plot requires one native ggplot; style patchwork panels separately.", call. = FALSE)
  if (is.null(size_mm)) size_mm <- attr(plot, "cellstyle_size_mm")
  target <- match.arg(target)
  if (is.null(size_mm) && target == "slide") size_mm <- c(width = 300, height = 150)
  if (is.null(size_mm)) {
    size_mm <- c(width = 90, height = 60)
    if (!inherits(plot$facet, "FacetNull")) {
      layout <- ggplot2::ggplot_build(plot)$layout$layout
      columns <- max(layout$COL)
      rows <- max(layout$ROW)
      if (nrow(layout) > 1L)
        size_mm <- c(width = max(90, 45 * columns + 35),
                     height = max(60, 35 * rows + 25))
    }
  }
  if (!is.numeric(size_mm) || length(size_mm) != 2L || anyNA(size_mm) ||
      any(!is.finite(size_mm)) || any(size_mm <= 0))
    stop("size_mm must contain positive finite width and height in millimetres.", call. = FALSE)
  size_mm <- stats::setNames(as.numeric(size_mm), c("width", "height"))
  if (!is.null(output)) .check_output(output)
  # A canvas saved large and shrunk to print_mm wide: text and axis lines are drawn size / print_mm times larger,
  # so they print at 8 pt and 0.8 pt. Marks are left as drawn for the canvas.
  k <- if (is.null(print_mm) || target == "slide") 1 else size_mm[[1]] / print_mm
  base <- if (target == "slide") 18 else 8 * k
  styled <- plot + theme_cellstyle(if (target == "slide") "presentation" else "manuscript", base_size = base) + attr(plot, "cellstyle_theme")
  if (k != 1) styled <- styled + ggplot2::theme(axis.line = ggplot2::element_line(linewidth = .8 * k / ggplot2::.pt),
                                               axis.ticks = ggplot2::element_line(linewidth = .8 * k / ggplot2::.pt))
  if (!group_titles) {
    layout <- ggplot2::ggplot_build(plot)$layout
    named <- c(layout$panel_scales_x[[1]]$is_discrete(), layout$panel_scales_y[[1]]$is_discrete())
    if (inherits(plot$coordinates, "CoordFlip")) named <- rev(named)
    if (named[[1]]) styled <- styled + ggplot2::theme(axis.title.x = ggplot2::element_blank())
    if (named[[2]]) styled <- styled + ggplot2::theme(axis.title.y = ggplot2::element_blank())
  }
  if (fit) styled <- fit_to_size(.fit_data_text(styled, .role_size(base, .72), ggplot2::calc_element("legend.text", .full_theme(styled))$size),
                                  size_mm, if (target == "slide") 12 else 5 * k)
  styled <- .under_colours(.direct_colours(styled))
  attr(styled, "cellstyle_size_mm") <- size_mm
  if (!is.null(output)) .save_plot(styled, output, size_mm)
  if (!is.null(output)) return(invisible(styled))
  styled
}

.check_output <- function(output) {
  if (!is.character(output) || length(output) != 1L || is.na(output) || !nzchar(output))
    stop("output must be one nonempty file path.", call. = FALSE)
  extension <- tolower(tools::file_ext(output))
  if (!extension %in% c("pdf", "svg", "png")) stop("output must end in .pdf, .svg or .png.", call. = FALSE)
  if (!dir.exists(dirname(output))) stop("output parent directory does not exist.", call. = FALSE)
  if (file.exists(output)) stop("output already exists; choose a new path.", call. = FALSE)
  if (extension == "svg") .require_optional("svglite")
  extension
}

.save_plot <- function(styled, output, size_mm) {
  extension <- .check_output(output)
  if (extension == "pdf" && !capabilities("cairo"))
    stop("PDF export requires a Cairo PDF device to preserve scientific Unicode text.", call. = FALSE)
  device <- switch(extension, pdf = grDevices::cairo_pdf, svg = svglite::svglite, png = "png")
  candidate <- tempfile("cellstyle-save-", tmpdir = dirname(output), fileext = paste0(".", extension))
  on.exit(unlink(candidate), add = TRUE)
  ggplot2::ggsave(candidate, plot = styled, device = device,
                  width = size_mm[[1]], height = size_mm[[2]], units = "mm",
                  dpi = if (extension == "png") 300 else 72, bg = "white")
  if (!file.link(candidate, output)) stop("Output appeared while saving; no existing file was replaced.", call. = FALSE)
}
