library(cellstyle)
library(ggplot2)
python <- Sys.getenv("CELLSTYLE_PYTHON", "python3")
if (suppressWarnings(system2(python, c("-c", shQuote("import cellstyle.filecheck, pdfplumber")), stdout = FALSE, stderr = FALSE)) == 0 &&
    capabilities("cairo")) {
  work <- tempfile(); dir.create(work)
  long <- data.frame(cell = c("CD4 naive T cells", "CD8 effector memory T", "Classical monocytes", "NK bright"), n = 1:4)
  p <- ggplot(long, aes(cell, n)) + geom_col() + theme_classic(base_size = 11)
  bad <- file.path(work, "bad.pdf"); pdf(bad, width = 5, height = 2.5); print(p); grDevices::dev.off()
  codes <- function(r) vapply(r$diagnostics, `[[`, "", "code")
  r <- check_file(bad)
  stopifnot(identical(r$status, "WARN"), all(c("FONT_NOT_EMBEDDED", "TEXT_OVERLAP") %in% codes(r)))
  good <- file.path(work, "good.pdf")
  ggsave(good, p + coord_flip(), width = 89, height = 60, units = "mm", device = cairo_pdf)
  stopifnot(identical(check_file(good)$status, "PASS"))
  both <- check_file(c(bad, good), journal = "nature")
  stopifnot(length(both$files) == 2, "WRONG_WIDTH" %in% codes(both$files[[1]]))
}
