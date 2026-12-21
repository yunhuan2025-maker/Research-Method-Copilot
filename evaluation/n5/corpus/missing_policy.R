# Synthetic missing-value policies

skip_missing <- function(values) {
  keep <- !is.na(values)
  result <- values[keep]
  return(result)
}

# Alternative policy
fill_missing <- function(values) {
  missing <- is.na(values)
  values[missing] <- 0
  return(values)
}
