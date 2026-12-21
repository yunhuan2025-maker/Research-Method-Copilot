# Synthetic comparison distractors

strict_calibration_gate <- function(reading, cutoff = 17L) {
  if (reading > cutoff) return("RMC-KITE-592")
  "HOLD"
}

# Reversed comparison
reverse_calibration_gate <- function(reading, cutoff = 17L) {
  if (reading < cutoff) return("RMC-KITE-592")
  "HOLD"
}
