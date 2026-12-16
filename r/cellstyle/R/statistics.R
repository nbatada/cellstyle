# Statistics drawn on the plot, with the same defaults as the Python package: two-sided tests, exact P,
# exact n and Holm adjustment over the comparisons drawn (Nature reporting summary).
.format_p <- function(p) {
  if (p >= .001) {
    digits <- 2L
    while ((as.numeric(sprintf("%.*g", digits, p)) < .05) != (p < .05)) digits <- digits + 1L
    return(sprintf("P = %.*g", digits, p))
  }
  if (p == 0) return("P < 10^-300")
  parts <- strsplit(sprintf("%.0e", p), "e", fixed = TRUE)[[1L]]
  sprintf("P = %s \u00d7 10^%d", parts[1L], as.integer(parts[2L]))
}

.listed <- function(values) {
  values <- as.character(values)
  if (length(values) == 1L) values else paste(paste(values[-length(values)], collapse = ", "), "and", values[length(values)])
}

compare_groups <- function(plot, data, x, y, pairs = TRUE, unit = NULL, pair = NULL, test = NULL, max_replicates = 100) {
  if (!inherits(plot, "ggplot")) stop("plot must be a ggplot object.", call. = FALSE)
  .columns(data, x, y)
  tests <- c(welch = "Welch's t-test", "mann-whitney" = "Mann-Whitney U test", "paired-t" = "paired t-test",
             wilcoxon = "Wilcoxon signed-rank test")
  # Without a stated replicate nothing is tested: cells of one donor are not independent, and the data cannot say so.
  # unit = "row" states that every row is one. Naming the unit does not make the test right for every design.
  if (is.null(unit) && is.null(pair)) {
    warning("No P values drawn: the independent replicate of ", x, " is not stated. Pass unit (the donor, mouse or ",
            "culture column; unit = \"row\" when every row is one) or pair for matched samples. Cells, wells or spots ",
            "of one donor are not independent, and cellstyle cannot tell from the data.", call. = FALSE)
    return(plot)
  }
  # unit = "row" always means every row is one replicate; a column named "row" would make it ambiguous.
  if (identical(unit, "row") && "row" %in% names(data))
    stop("unit = \"row\" means every row is an independent replicate, but the data also has a column named \"row\". ",
         "Rename that column to use it as the replicate, or drop it.", call. = FALSE)
  per_row <- identical(unit, "row")
  # The same donor in several groups (blood and lung of each patient): the groups are matched, not independent.
  # Matching is judged on the groups being compared: donors shared by other groups do not pair these.
  asked <- !is.na(data[[y]]) & (if (is.list(pairs)) as.character(data[[x]]) %in% unlist(pairs) else TRUE)
  shared <- is.null(pair) && !per_row && any(tapply(as.character(data[[x]])[asked], data[[unit]][asked],
                                                    function(g) length(unique(g))) > 1, na.rm = TRUE)
  if (shared && (is.null(test) || test %in% c("paired-t", "wilcoxon"))) {
    pair <- unit
    if (is.null(test)) warning("The same ", unit, " appears in several groups of ", x, ": tested as paired (one mean per ", unit,
                               " and group). Pass test to choose the paired test.", call. = FALSE)
  } else if (shared) {
    warning("The same ", unit, " appears in several groups of ", x, ", but test = \"", test, "\" treats the groups as ",
            "independent; a paired test (pair) fits matched samples.", call. = FALSE)
  }
  if (is.null(test)) test <- if (is.null(pair)) "welch" else "paired-t"
  if (!test %in% names(tests) || is.null(pair) != (test %in% c("welch", "mann-whitney")))
    stop("test must be one of ", paste(names(tests), collapse = ", "), ", and paired tests need pair.", call. = FALSE)
  by <- if (!is.null(pair)) pair else if (per_row) NULL else unit
  # Matched measurements nested in fewer independent units: pair the unit means.
  if (!is.null(pair) && !is.null(unit) && !per_row && length(unique(data[[unit]])) < length(unique(data[[pair]]))) by <- unit
  levels <- if (is.factor(data[[x]])) levels(droplevels(data[[x]])) else as.character(unique(data[[x]]))
  scale <- ggplot2::ggplot_build(plot)$layout$panel_scales_x[[1]]
  # A discrete axis: only the groups the plot shows are tested and labelled, in its order.
  if (inherits(scale, "ScaleDiscrete")) levels <- intersect(as.character(scale$get_limits()), levels)
  data <- data[!is.na(data[[y]]), , drop = FALSE]
  if (!is.null(by)) data <- stats::aggregate(data[y], data[c(x, by)], mean)
  values <- lapply(stats::setNames(levels, levels), function(level) {
    rows <- as.character(data[[x]]) == level
    if (is.null(pair)) data[[y]][rows] else stats::setNames(data[[y]][rows], data[[by]][rows])
  })
  counts <- lengths(values)
  if (is.null(by) && max(counts) > max_replicates) {
    warning("No P values drawn: groups of ", x, " have up to ", max(counts), " observations, which are rarely ",
            "independent replicates, although unit = \"row\" says each row is one. Pass unit (the donor, mouse or culture column) to test one mean per replicate.", call. = FALSE)
    return(plot)
  }
  if (isTRUE(pairs)) {
    pairs <- utils::combn(levels, 2L, simplify = FALSE)
    if (length(pairs) > 4L) pairs <- lapply(levels[-1L], function(level) c(levels[1L], level))
  } else if (is.character(pairs) && length(pairs) == 1L) {
    if (!pairs %in% levels) stop("reference level is not a group of ", x, call. = FALSE)
    pairs <- lapply(setdiff(levels, pairs), function(level) c(pairs, level))
  }
  rows <- lapply(pairs, function(ab) {
    a <- values[[ab[1L]]]; b <- values[[ab[2L]]]
    if (!is.null(pair)) { shared <- intersect(names(a), names(b)); a <- a[shared]; b <- b[shared] }
    if (min(length(a), length(b)) < 3L) {
      warning(ab[1L], " vs ", ab[2L], " not tested: fewer than three replicates.", call. = FALSE)
      return(NULL)
    }
    result <- tryCatch(switch(test, welch = stats::t.test(a, b), "paired-t" = stats::t.test(a, b, paired = TRUE),
                     "mann-whitney" = stats::wilcox.test(a, b), wilcoxon = stats::wilcox.test(a, b, paired = TRUE)),
                       error = function(e) NULL)
    if (is.null(result) || !is.finite(result$p.value)) {
      warning(ab[1L], " vs ", ab[2L], " not tested: the values do not vary, so the test is undefined.", call. = FALSE)
      return(NULL)
    }
    data.frame(group_a = ab[1L], group_b = ab[2L], n_a = length(a), n_b = length(b), test = tests[[test]],
               statistic = unname(result$statistic), p = result$p.value)
  })
  table <- do.call(rbind, rows)
  if (!is.null(table)) {
    table$p_adjusted <- stats::p.adjust(table$p, "holm")
    table$label <- vapply(table$p_adjusted, .format_p, character(1))
    # Narrow brackets first, so wider ones pass above them.
    span <- abs(match(table$group_a, levels) - match(table$group_b, levels))
    plot <- add_comparisons(plot, table[order(span), ], step_fraction = .1, bracket_height_fraction = 0)
  }
  labels <- stats::setNames(sprintf("%s\nn = %d", levels, counts), levels)
  plot <- suppressMessages(plot + ggplot2::scale_x_discrete(limits = levels, labels = labels))
  sentence <- c(if (!is.null(table)) paste0("Two-sided ", tests[[test]],
                  if (nrow(table) > 1L) sprintf(" with Holm adjustment for %d comparisons", nrow(table))),
                paste0("n = ", .listed(counts), if (!is.null(unit) && !per_row) sprintf(" (%s; tested on the mean of each)", unit)
                       else if (per_row && is.null(pair)) " (rows, stated as independent replicates)" else if (!is.null(by)) sprintf(" (%s)", by), " for ", .listed(levels)))
  # Unmatched replicates are drawn but not tested: say how many pairs each test used.
  if (!is.null(pair) && !is.null(table) && any(table$n_a < counts[table$group_a] | table$n_a < counts[table$group_b]))
    sentence <- c(sentence, paste0("complete pairs tested: ", .listed(sprintf("%d for %s vs %s", table$n_a, table$group_a, table$group_b))))
  attr(plot, "cellstyle_stats") <- table
  attr(plot, "cellstyle_caption") <- paste0(paste(sentence, collapse = "; "), ".")
  plot
}

figure_caption <- function(plot) {
  caption <- attr(plot, "cellstyle_caption")
  if (is.null(caption)) "" else caption
}

.fit_note <- function(data, x, y) {
  usable <- stats::complete.cases(data[c(x, y)])
  model <- stats::lm(data[[y]][usable] ~ data[[x]][usable])
  result <- summary(model)
  interval <- stats::confint(model)[2L, ]
  slope <- unname(stats::coef(model)[2L])
  list(label = sprintf("R\u00b2 = %.2f\n%s\nn = %d", result$r.squared, if (is.finite(result$coefficients[2L, 4L])) .format_p(result$coefficients[2L, 4L]) else "", sum(usable)),
       left = slope >= 0,
       caption = sprintf("Line, least-squares fit with 95%% confidence band; R\u00b2 = %.2f, slope = %.3g (95%% CI %.3g to %.3g), n = %d.",
                         result$r.squared, slope, interval[1L], interval[2L], sum(usable)),
       table = data.frame(fit = "linear", n = sum(usable), r_squared = result$r.squared, p = result$coefficients[2L, 4L],
                          slope = slope, slope_low = interval[1L], slope_high = interval[2L], row.names = NULL))
}

pca_plot <- function(data, meta = NULL, colour = NULL, shape = NULL, label = NULL, components = c(1L, 2L),
                     scale = FALSE, top = NULL, output = NULL) {
  values <- as.matrix(data)
  if (!is.numeric(values) || any(!is.finite(values))) stop("data must be a finite numeric samples x features matrix.", call. = FALSE)
  spread <- apply(values, 2L, stats::var)
  values <- values[, order(spread, decreasing = TRUE)[seq_len(min(if (is.null(top)) Inf else top, sum(spread > 0)))], drop = FALSE]
  fit <- stats::prcomp(values, center = TRUE, scale. = scale)
  ratio <- fit$sdev^2 / sum(fit$sdev^2)
  names <- if (is.null(rownames(values))) as.character(seq_len(nrow(values))) else rownames(values)
  d <- data.frame(.x = fit$x[, components[1L]], .y = fit$x[, components[2L]], .name = names)
  if (!is.null(meta)) d <- cbind(d, meta[names, , drop = FALSE])
  mapping <- ggplot2::aes(x = .data$.x, y = .data$.y)
  if (!is.null(colour)) mapping$colour <- rlang::quo(.data[[!!colour]])
  if (!is.null(shape)) mapping$shape <- rlang::quo(.data[[!!shape]])
  p <- ggplot2::ggplot(d, mapping) + ggplot2::geom_point(size = 1.6) + ggplot2::coord_equal() +
    ggplot2::labs(x = sprintf("PC%d (%.0f%% of variance)", components[1L], 100 * ratio[components[1L]]),
                  y = sprintf("PC%d (%.0f%% of variance)", components[2L], 100 * ratio[components[2L]]))
  if (!is.null(colour)) {
    groups <- unique(as.character(d[[colour]]))
    p <- p + scale_colour_cellstyle(stats::setNames(editorial_vivid(length(groups)), groups))
  }
  if (isTRUE(label) || (is.null(label) && nrow(d) <= 20L))
    p <- p + repel_labels(d, ggplot2::aes(x = .data$.x, y = .data$.y, label = .data$.name), size = 6 / ggplot2::.pt, colour = "#000000")
  attr(p, "cellstyle_size_mm") <- c(width = if (is.null(colour) && is.null(shape)) 58 else 75, height = 56)
  p <- style_plot(p, output = output)
  attr(p, "cellstyle_pca") <- list(scores = fit$x, variance_ratio = ratio, loadings = fit$rotation)
  attr(p, "cellstyle_caption") <- sprintf("PCA of %d samples on %s features%s, %s.", nrow(values), format(ncol(values), big.mark = ","),
    if (!is.null(top)) " (the most variable)" else "", if (scale) "centred and scaled to unit variance" else "centred, not scaled")
  p
}

.abbreviate_term <- function(text) {
  rules <- c("^(GOBP|GOCC|GOMF|HALLMARK|REACTOME|KEGG|WP|BIOCARTA|PID)_" = "", "\\s*[\\(\\[]?\\b(GO:\\d{7}|R-[A-Z]{3}-\\d+|hsa\\d{5}|WP\\d+)\\b[\\)\\]]?" = "",
             "\\s*-\\s*(Homo sapiens|Mus musculus)\\s*\\([a-z ]+\\)$" = "", "_" = " ",
             "-positive\\b,?" = "+", "-negative\\b,?" = "\u2212", "\\balpha-beta\\b" = "\u03b1\u03b2", "\\bgamma-delta\\b" = "\u03b3\u03b4",
             "\\bnatural killer\\b" = "NK", "\\bplasmacytoid dendritic cells?\\b" = "pDC", "\\bconventional dendritic cells?\\b" = "cDC",
             "\\bdendritic cells?\\b" = "DC", "\\bregulatory T cells?\\b" = "Treg", "\\bT[- ]helper (\\d+)\\b" = "Th\\1",
             "\\bhematopoietic stem cells?\\b" = "HSC", "\\binnate lymphoid cells?\\b" = "ILC",
             "\\bmucosal[- ]associated invariant T\\b" = "MAIT", "\\bpositive regulation of\\b" = "pos. reg. of", "\\bnegative regulation of\\b" = "neg. reg. of",
             "\\bregulation of\\b" = "reg. of", "\\bcellular response to\\b" = "cell. response to", "\\bsignaling pathway\\b" = "signaling",
             "\\bbiosynthetic process\\b" = "biosynthesis", "\\bcatabolic process\\b" = "catabolism", "\\bmetabolic process\\b" = "metabolism",
             "\\binvolved in\\b" = "in", "\\bdifferentiation\\b" = "diff.", "\\bproliferation\\b" = "prolif.", "\\bdevelopment\\b" = "dev.",
             "\\bmediated by\\b" = "via", "\\band\\b" = "&", "\\s+" = " ")
  for (pattern in names(rules)) text <- gsub(pattern, rules[[pattern]], text, ignore.case = TRUE, perl = TRUE)
  trimws(text)
}

enrichment_dotplot <- function(table, term, x, p = NULL, size = NULL, group = NULL, top = 15L, wrap = 38L, output = NULL) {
  if (!is.data.frame(table) || !all(c(term, x, p, size, group) %in% names(table))) stop("table must contain the named columns.", call. = FALSE)
  number <- function(v) if (is.numeric(v)) v else vapply(strsplit(as.character(v), "/", fixed = TRUE), function(parts) {
    parts <- as.numeric(parts); if (length(parts) == 2L) parts[1L] / parts[2L] else parts[1L] }, numeric(1))
  table[[x]] <- number(table[[x]])
  rank <- if (!is.null(p)) table[[p]] else -abs(table[[x]])
  if (!is.null(group) && is.null(p)) stop("group needs p: colour shows each term's adjusted P in each group.", call. = FALSE)
  if (is.null(group)) {
    table <- table[order(rank)[seq_len(min(top, nrow(table)))], ]
    terms <- table[[term]][order(table[[x]])]
  } else {
    groups <- if (is.factor(table[[group]])) levels(table[[group]]) else unique(as.character(table[[group]]))
    keep <- unlist(lapply(groups, function(g) { rows <- which(table[[group]] == g); rows[order(rank[rows])][seq_len(min(top, length(rows)))] }))
    best <- table[keep[order(match(table[[group]][keep], groups), rank[keep])], ]
    terms <- rev(unique(best[[term]]))
    table <- table[table[[term]] %in% terms, ]
    table[[group]] <- factor(table[[group]], levels = groups)
  }
  # Long terms: wrap; if any still needs more than two lines, abbreviate standard GO wording for all.
  shown <- vapply(terms, function(t) paste(strwrap(t, wrap), collapse = "\n"), character(1))
  if (any(lengths(strsplit(shown, "\n", fixed = TRUE)) > 2L))
    shown <- vapply(terms, function(t) paste(utils::head(strwrap(.abbreviate_term(t), wrap), 2L), collapse = "\n"), character(1))
  table$.term <- factor(table[[term]], levels = terms)
  area <- if (!is.null(size)) size else if (!is.null(group)) x else NULL
  mapping <- ggplot2::aes(x = if (is.null(group)) .data[[x]] else .data[[group]], y = .data$.term)
  if (!is.null(p)) { table$.strength <- -log10(pmax(table[[p]], 1e-300)); mapping$colour <- rlang::quo(.data$.strength) }
  if (!is.null(area)) mapping$size <- rlang::quo(.data[[!!area]])
  plot <- ggplot2::ggplot(table, mapping)
  if (is.null(group) && min(table[[x]]) > 0)
    plot <- plot + ggplot2::geom_segment(ggplot2::aes(x = 0, xend = .data[[x]], y = .data$.term, yend = .data$.term),
                                         inherit.aes = FALSE, colour = "#D0D0D0", linewidth = .2)
  plot <- plot + (if (is.null(p)) ggplot2::geom_point(colour = "#0072B2") else ggplot2::geom_point()) +
    ggplot2::scale_y_discrete(labels = stats::setNames(shown, terms)) + ggplot2::scale_size_area(max_size = 3.2) +
    ggplot2::labs(x = if (is.null(group)) x else NULL, y = NULL, size = area, colour = if (!is.null(p)) paste0("-log10 ", p))
  if (!is.null(p)) plot <- plot + ggplot2::scale_colour_gradientn(colours = c("#FFE9A8", "#FDB14B", "#F0592B", "#B5123E", "#5A0A4A"), limits = c(0, NA))
  if (is.null(group) && min(table[[x]]) < 0 && max(table[[x]]) > 0) plot <- plot + ggplot2::geom_vline(xintercept = 0, colour = "#909090", linewidth = .2)
  attr(plot, "cellstyle_size_mm") <- c(width = if (is.null(group)) 100 else 70 + 8 * length(groups), height = max(42, 14 + 5.5 * length(terms)))
  styled <- style_plot(plot, output = NULL) + ggplot2::theme(axis.line.y = ggplot2::element_blank(), axis.ticks.y = ggplot2::element_blank(),
    legend.key.size = grid::unit(3, "mm"))
  if (!is.null(group)) styled <- styled + ggplot2::theme(axis.text.x = ggplot2::element_text(angle = 45, hjust = 1))
  attr(styled, "cellstyle_size_mm") <- attr(plot, "cellstyle_size_mm")
  if (!is.null(output)) style_plot(styled, output = output)
  styled
}

annotated_heatmap <- function(matrix, col_annot = NULL, row_annot = NULL, split = NULL, row_split = NULL, cluster = FALSE,
                              zscore = NULL, label_rows = NULL, scale_label = NULL, palette = NULL) {
  .require_optional("ComplexHeatmap")
  values <- as.matrix(matrix)
  if (!is.null(zscore)) {
    values <- if (zscore == "rows") t(scale(t(values))) else scale(values)
    values[!is.finite(values) & !is.na(as.matrix(matrix))] <- 0
    if (is.null(scale_label)) scale_label <- if (zscore == "rows") "Row z-score" else "Column z-score"
  }
  if (is.null(scale_label)) scale_label <- "Value"
  diverging <- !is.null(zscore) || any(values < 0, na.rm = TRUE)
  limit <- max(abs(values), na.rm = TRUE)
  if (!is.null(zscore)) limit <- min(limit, max(2, ceiling(2 * stats::quantile(abs(values), .98, na.rm = TRUE)) / 2))
  if (limit == 0) limit <- 1
  .require_optional("circlize")
  colours <- if (diverging) circlize::colorRamp2(c(-limit, 0, limit), c("#2166AC", "#F7F7F7", "#B2182B"))
             else circlize::colorRamp2(seq(0, limit, length.out = length(.blues)), .blues)
  hues <- .editorial
  # Colour is rationed: yes/no tracks are black marks, numbers grey bars, ordered factors a grey ramp;
  # only unordered categories take hues, from one palette shared by every track.
  tracks <- function(annotation, which) {
    if (is.null(annotation) || !ncol(annotation)) return(NULL)
    arguments <- list(); track_colours <- list(); legends <- list()
    for (name in names(annotation)) {
      v <- annotation[[name]]
      if (is.logical(v)) {
        arguments[[name]] <- ifelse(v, "yes", "no"); track_colours[[name]] <- c(yes = "#000000", no = "#FFFFFF"); legends[[name]] <- FALSE
      } else if (is.numeric(v)) {
        arguments[[name]] <- if (which == "column") ComplexHeatmap::anno_barplot(v, border = FALSE, axis = FALSE, gp = grid::gpar(fill = "#606060", col = NA), height = grid::unit(2, "mm"))
                             else ComplexHeatmap::anno_barplot(v, which = "row", border = FALSE, axis = FALSE, gp = grid::gpar(fill = "#606060", col = NA), width = grid::unit(2, "mm"))
      } else {
        levels <- if (is.factor(v)) levels(v) else sort(unique(as.character(v)))
        if (is.ordered(v)) shades <- grDevices::gray(seq(.85, .1, length.out = length(levels)))
        else {
          shades <- if (!is.null(palette) && all(levels %in% names(palette))) unname(palette[levels]) else {
            if (length(levels) > length(hues)) stop("annotation tracks have more unordered categories than the eight shared colours; pass palette.", call. = FALSE)
            taken <- hues[seq_along(levels)]; hues <<- hues[-seq_along(levels)]; taken }
        }
        arguments[[name]] <- as.character(v); track_colours[[name]] <- stats::setNames(shades, levels); legends[[name]] <- TRUE
      }
    }
    do.call(ComplexHeatmap::HeatmapAnnotation, c(arguments, list(col = track_colours, which = which, show_legend = unlist(legends),
      simple_anno_size = grid::unit(2, "mm"), annotation_name_gp = grid::gpar(fontsize = 6.5), annotation_name_side = if (which == "column") "left" else "bottom",
      annotation_legend_param = list(labels_gp = grid::gpar(fontsize = 6.5), title_gp = grid::gpar(fontsize = 6.5)))))
  }
  take <- function(annotation, key, names) {
    if (is.null(key)) return(list(groups = NULL, rest = if (is.null(annotation)) NULL else annotation[names, , drop = FALSE]))
    if (is.null(annotation) || !key %in% names(annotation)) stop("split must be a column of the annotation table.", call. = FALSE)
    annotation <- annotation[names, , drop = FALSE]
    list(groups = annotation[[key]], rest = annotation[setdiff(names(annotation), key)])
  }
  columns <- take(col_annot, split, colnames(values)); rows <- take(row_annot, row_split, rownames(values))
  marked <- !is.null(label_rows) || nrow(values) > 50L
  right <- if (!is.null(label_rows)) ComplexHeatmap::rowAnnotation(mark = ComplexHeatmap::anno_mark(at = match(label_rows, rownames(values)),
    labels = label_rows, labels_gp = grid::gpar(fontsize = 6.5, fontface = "italic"), link_gp = grid::gpar(lwd = .4, col = "#606060"))) else NULL
  ComplexHeatmap::Heatmap(values, name = scale_label, col = colours, na_col = "#D9D9D9",
    cluster_rows = cluster %in% list(TRUE, "rows"), cluster_columns = cluster %in% list(TRUE, "columns"),
    show_row_dend = FALSE, show_column_dend = FALSE, cluster_row_slices = FALSE, cluster_column_slices = FALSE,
    column_split = columns$groups, row_split = rows$groups, column_gap = grid::unit(1.5, "mm"), row_gap = grid::unit(1.5, "mm"),
    top_annotation = tracks(columns$rest, "column"), left_annotation = tracks(rows$rest, "row"), right_annotation = right,
    show_row_names = !marked, row_names_side = "left", show_column_names = ncol(values) <= 50L, column_names_rot = 45,
    row_names_gp = grid::gpar(fontsize = 7), column_names_gp = grid::gpar(fontsize = 7),
    column_title_gp = grid::gpar(fontsize = 8), row_title_gp = grid::gpar(fontsize = 8), border = FALSE,
    heatmap_legend_param = list(title_gp = grid::gpar(fontsize = 6.5), labels_gp = grid::gpar(fontsize = 6.5),
                                grid_width = grid::unit(1.5, "mm"), legend_height = grid::unit(15, "mm")))
}
