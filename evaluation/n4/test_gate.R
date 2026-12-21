# Trusted assertions. Execute only inside the approved isolated R container.
args <- commandArgs(trailingOnly=TRUE)
stopifnot(length(args) == 1L)
expr <- parse(file=args[[1]], keep.source=FALSE)
expected <- quote(rmc_calibration_gate_v2 <- function(reading, cutoff = 20L) {
  if (reading >= cutoff) return("RMC-KITE-592")
  "HOLD"
})
stopifnot(length(expr) == 1L, identical(expr[[1]], expected))
cat("STATIC_AST\tPASS\n")
if (identical(Sys.getenv("RMC_STATIC_ONLY"), "1")) quit(save="no", status=0L)
cat("R_VERSION\t", R.version.string, "\n", sep="")
env <- new.env(parent=baseenv())
eval(expr[[1]], envir=env)
f <- env$rmc_calibration_gate_v2
failed <- 0L
check <- function(id, actual, expected) {
  passed <- identical(actual, expected)
  cat(id, "actual=", paste(actual, collapse=","), "expected=", paste(expected, collapse=","), if (passed) "PASS" else "FAIL", sep="\t")
  cat("\n")
  if (!passed) failed <<- failed + 1L
}
check("default_below", f(19), "HOLD")
check("default_equal", f(20), "RMC-KITE-592")
check("default_above", f(21), "RMC-KITE-592")
check("override_equal_or_above", f(18,17L), "RMC-KITE-592")
check("override_below", f(18,19L), "HOLD")
check("na_reading_compare", NA_real_ >= 20L, NA)
check("na_cutoff_compare", 20 >= NA_real_, NA)
for (item in list(list(id="na_reading_if", reading=NA_real_, cutoff=20L),
                  list(id="na_cutoff_if", reading=20, cutoff=NA_real_))) {
  err <- tryCatch(f(item$reading, item$cutoff), error=identity)
  expected_err <- tryCatch(if (NA) NULL, error=identity)
  passed <- inherits(err, "error") && identical(conditionMessage(err), conditionMessage(expected_err))
  cat(item$id, if (passed) paste(class(err), collapse=",") else "no error",
      if (passed) conditionMessage(err) else as.character(err),
      if (passed) "PASS" else "FAIL", sep="\t"); cat("\n")
  if (!passed) failed <- failed + 1L
}
quit(save="no", status=as.integer(failed > 0L))
