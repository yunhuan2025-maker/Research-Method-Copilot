# Synthetic sequence operations

rolling_signal <- function(values, window = 3L) {
  result <- rep(NA_real_, length(values))
  if (length(values) >= window) {
    for (i in seq.int(window, length(values))) {
      result[i] <- mean(values[(i-window+1L):i])
    } }
  return(result)
}

# Non-rolling distractor
full_signal <- function(values, window = 3L) {
  result <- rep(mean(values), length(values))
  return(result)
  
}
