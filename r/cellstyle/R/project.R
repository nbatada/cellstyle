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

# Colours given to group names this session that cellstyle.json does not name, so a group keeps its colour in
# every later figure. cellstyle.json colours always win and are never handed out again.
.session <- new.env()
.palette <- c("#0072B2", "#D55E00", "#009E73", "#E69F00", "#56B4E9", "#CC79A7", "#882255", "#332288",
              "#44AA99", "#999933", "#AA4499", "#117733", "#E31A1C", "#6A3D9A", "#B15928", "#1F78B4",
              "#33A02C", "#FF7F00", "#661100", "#6699CC", "#DDCC77", "#FB9A99", "#A6CEE3", "#CAB2D6")

group_colours <- function(groups, path = NULL) {
  groups <- as.character(groups)
  named <- project_theme(path)$colors
  known <- c(named, .session$colours[setdiff(names(.session$colours), names(named))])
  # New groups take colours in sorted (C locale) order, as in Python: the same names get the same colours
  # whatever order a plot lists them in.
  new <- sort(setdiff(groups, names(known)), method = "radix")
  if (length(new)) {
    free <- .palette[!.palette %in% toupper(known)]
    # Past the fixed palette, golden-angle hues: each new group gets a hue no earlier group has.
    if (length(free) < length(new))
      free <- c(free, grDevices::hcl(((length(known) + seq_len(length(new) - length(free))) * 137.508) %% 360, 90, 55))
    added <- stats::setNames(free[seq_along(new)], new)
    .session$colours <- c(.session$colours, added)
    known <- c(known, added)
  }
  known[groups]
}

.mapped_groups <- function(plot, aesthetic) {
  values <- list()
  for (i in 0:length(plot$layers)) {
    quo <- if (i) plot$layers[[i]]$mapping[[aesthetic]] else plot$mapping[[aesthetic]]
    if (i && is.null(quo) && isTRUE(plot$layers[[i]]$inherit.aes)) quo <- plot$mapping[[aesthetic]]
    if (i && isTRUE(plot$layers[[i]]$cellstyle_direct)) next  # names direct_labels() wrote, coloured by hand
    if (i && is.function(plot$layers[[i]]$data)) return(NULL)
    data <- if (i && is.data.frame(plot$layers[[i]]$data)) plot$layers[[i]]$data else plot$data
    if (is.null(quo) || !is.data.frame(data)) next
    value <- tryCatch(rlang::eval_tidy(quo, data), error = function(e) NULL)
    if (is.character(value) || is.factor(value) || is.logical(value)) values[[length(values) + 1L]] <- value
    else return(NULL)  # numeric, or computed by a stat: the groups are not known here
  }
  if (!length(values)) return(NULL)
  levels <- unique(unlist(lapply(values, function(v) if (is.factor(v)) levels(droplevels(v)) else sort(unique(as.character(v))))))
  ordered <- all(vapply(values, function(v) !is.factor(v) || identical(levels(v), sort(levels(v))), logical(1)))
  list(levels = levels[!is.na(levels)], alphabetical = ordered)
}

.user_scale <- function(plot, aesthetic) !is.null(plot$scales$get_scales(aesthetic))

# The project order for these groups: the first order list in cellstyle.json naming them all, unless a factor
# already puts them in a deliberate (non-alphabetical) order.
.project_order <- function(groups, theme) {
  if (!groups$alphabetical) return(NULL)
  for (order in theme$order) if (all(groups$levels %in% order)) return(intersect(order, groups$levels))
  NULL
}

# Restyle an existing ggplot in one call: the cellstyle look for a paper or a slide at its final size, the same
# colour and order for each group in every figure (cellstyle.json first, then colours kept for the session),
# and tick labels and legends fitted to that size. A colour scale the plot already sets is kept.
restyle <- function(plot, target = c("paper", "slide"), size_mm = NULL, output = NULL, group_titles = FALSE, path = NULL,
                    print_mm = NULL) {
  if (!inherits(plot, "ggplot")) stop("plot must be a ggplot.", call. = FALSE)
  target <- match.arg(target)
  # Seurat returns a single plot wrapped as a one-panel patchwork.
  if (inherits(plot, "patchwork") && !length(plot$patches$plots)) {
    plot$patches <- NULL
    class(plot) <- setdiff(class(plot), "patchwork")
  }
  theme <- project_theme(path)
  for (aesthetic in c("colour", "fill")) {
    groups <- .mapped_groups(plot, aesthetic)
    if (is.null(groups) || !length(groups$levels) || .user_scale(plot, aesthetic)) next
    missing <- setdiff(groups$levels, names(theme$colors))
    if (length(missing) && length(missing) < length(groups$levels))
      warning(paste(missing, collapse = ", "), " not in cellstyle.json: given colours for this session only. ",
              "Add them to cellstyle.json to keep them in every session.", call. = FALSE)
    scale <- if (aesthetic == "colour") ggplot2::scale_colour_manual else ggplot2::scale_fill_manual
    order <- .project_order(groups, theme)
    plot <- plot + scale(values = group_colours(groups$levels, path), breaks = if (is.null(order)) ggplot2::waiver() else
                           local({ fixed <- order; function(levels) c(intersect(fixed, levels), levels[is.na(levels)]) }),
                         na.value = "#BDBDBD")
  }
  for (aesthetic in c("x", "y")) {
    groups <- .mapped_groups(plot, aesthetic)
    if (is.null(groups) || !is.null(plot$scales$get_scales(aesthetic))) next
    order <- .project_order(groups, theme)
    # A limits function keeps free facet scales free: each panel shows its own groups, in project order.
    if (!is.null(order)) plot <- plot + (if (aesthetic == "x") ggplot2::scale_x_discrete else ggplot2::scale_y_discrete)(
      limits = local({ fixed <- order; function(levels) c(intersect(fixed, levels), levels[is.na(levels)]) }))
  }
  style_plot(plot, size_mm = size_mm, output = output, group_titles = group_titles, target = target, print_mm = print_mm)
}
