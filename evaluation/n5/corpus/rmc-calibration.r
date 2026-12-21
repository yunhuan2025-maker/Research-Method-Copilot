# Synthetic RMC acceptance fixture

rmc_calibration_gate <- function(reading, cutoff = 17L) {
  if (reading >= cutoff) return("RMC-KITE-592")
  "HOLD"
}
