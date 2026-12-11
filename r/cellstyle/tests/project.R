library(cellstyle)
if (requireNamespace("jsonlite", quietly = TRUE)) {
folder <- tempfile(); dir.create(file.path(folder, "analysis"), recursive = TRUE)
writeLines('{"colors": {"PR": "#009E73", "SD": "#CC79A7", "PD": "#E69F00"}, "order": {"response": ["CR", "PR", "SD", "PD"]}}',
           file.path(folder, "cellstyle.json"))
old <- setwd(file.path(folder, "analysis"))
theme <- project_theme()
stopifnot(identical(unname(theme$colors[["SD"]]), "#CC79A7"), identical(theme$order$response, c("CR", "PR", "SD", "PD")))
data <- data.frame(response = c("PD", "SD", "PR"), n = 1:3)
plot <- restyle(ggplot2::ggplot(data, ggplot2::aes(response, n, fill = response)) + ggplot2::geom_col())
built <- ggplot2::ggplot_build(plot)
stopifnot(setequal(toupper(built$data[[1]]$fill), c("#009E73", "#CC79A7", "#E69F00")))
other <- restyle(ggplot2::ggplot(data.frame(g = c("a", "b"), n = 1:2), ggplot2::aes(g, n, fill = g)) + ggplot2::geom_col())
stopifnot(!any(toupper(ggplot2::ggplot_build(other)$data[[1]]$fill) %in% c("#009E73", "#CC79A7", "#E69F00")))
mixed <- data.frame(response = c("PR", "CR"), n = 1:2)
left <- tryCatch(restyle(ggplot2::ggplot(mixed, ggplot2::aes(response, n, fill = response)) + ggplot2::geom_col()),
                 warning = function(w) conditionMessage(w))
stopifnot(is.character(left), grepl("CR not in cellstyle.json", left))
setwd(old)
}
