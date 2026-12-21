rmc_calibration_gate_v2 <- function(reading, cutoff = 20L) {
  if (reading >= cutoff) return("RMC-KITE-592")
  "HOLD"
}
