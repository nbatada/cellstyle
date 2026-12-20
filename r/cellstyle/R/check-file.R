# check_file(files): check saved figures (PDF or SVG, from ggplot2, ComplexHeatmap, Seurat or anything else) at their
# print size: fonts embedded, text size, text overlap, text off the page, typefaces, line widths, image resolution, and
# whether several figures agree. Uses the same checker as Python's cs.check_file, so it needs Python cellstyle
# (pip install "cellstyle[export]"); set CELLSTYLE_PYTHON to pick the Python.
check_file <- function(files, journal = NULL, width_mm = NULL, min_pt = NULL,
                       python = Sys.getenv("CELLSTYLE_PYTHON", "python3")) {
  if (!requireNamespace("jsonlite", quietly = TRUE)) stop("check_file() needs the jsonlite package.", call. = FALSE)
  args <- c("-c", shQuote("import sys; from cellstyle.filecheck import main; sys.exit(main())"), "--json", shQuote(normalizePath(files, mustWork = TRUE)),
            if (!is.null(journal)) c("--journal", journal), if (!is.null(width_mm)) c("--width-mm", width_mm),
            if (!is.null(min_pt)) c("--min-pt", min_pt))
  err <- tempfile()
  report <- tryCatch(jsonlite::fromJSON(paste(suppressWarnings(system2(python, args, stdout = TRUE, stderr = err)), collapse = "\n"),
                                        simplifyVector = FALSE),
                     error = function(e) stop("The checker did not run. Install it with: pip install \"cellstyle[export]\"\n",
                                              paste(c(conditionMessage(e), utils::tail(if (file.exists(err)) readLines(err), 3)), collapse = "\n"),
                                              call. = FALSE))
  if (length(files) == 1) report$files[[1]] else report
}
