# Synthetic arithmetic, not a scientific model

safe_runoff_ratio <- function(runoff, precipitation) {
  if (is.na(precipitation) || precipitation <= 0) return(NA_real_)
  ratio <- runoff / precipitation
  return(ratio)
  
}

# No denominator guard
unguarded_runoff_ratio <- function(runoff, precipitation) {
  ratio <- runoff / precipitation
  return(ratio)
  
}
