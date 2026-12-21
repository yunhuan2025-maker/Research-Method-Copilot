# Calibration gate acceptance

**Passed on 2026-12-21** for the one [reviewed candidate](candidate.R). A single-definition AST check and nine runtime assertions passed. See the [sanitized result](runtime-result.json) for the captured stdout, image digest, SHA-256 hashes, isolation settings and exit status.

## Source and intended change

The [original function](../n5/corpus/rmc-calibration.r#L3-L6) spans lines 3–6. The Chat-generated candidate renames it to `rmc_calibration_gate_v2` and changes the default cutoff from `17L` to `20L`. Comparison, both labels and caller overrides are preserved. We verified that these two substitutions alone reproduce the candidate bytes.

- Source SHA-256 `8ce6d8f8506c1e9622d292ed5fe0b7577b3b09bef6072fed0c8c374bc73f8af5`
- Function CodeUnit `98d8909a48733fcd64c13052161801a4741f2e80dbc77119f30cd472359b8323`
- Candidate SHA-256 `e22fcb9d25da5414175cda5fdf7954a14ba23c64000557382d5e21ff1810b647`

## Observations

The [parse-only check](static-log.txt) on 2026-12-20 returned exit code 0. The next day the [test harness](test_gate.R) checked the same AST before evaluating the whitelisted definition in an isolated R 4.4.2 container. The process exited with code 0 and empty stderr. The 838 ms wall time includes Docker startup and shutdown.

| Input or expression | Observed result |
|---|---|
| `f(19)` | `HOLD` |
| `f(20)` | `RMC-KITE-592` |
| `f(21)` | `RMC-KITE-592` |
| `f(18, 17L)` | `RMC-KITE-592` |
| `f(18, 19L)` | `HOLD` |
| `NA_real_ >= 20L` | `NA` |
| `20 >= NA_real_` | `NA` |
| `f(NA_real_, 20L)` | Expected `simpleError` at `if` |
| `f(20, NA_real_)` | Expected `simpleError` at `if` |

Here `f` refers to the candidate. The two error cases produced `missing value where TRUE/FALSE needed`.

## Corrections to the original generated explanation

The original explanation overstated the range of acceptable cutoff values and placed the NA error at the comparison. The intended input is a pair of finite numeric scalars. The candidate implements no explicit input validation. An NA comparison returns NA, and using that value as an `if` condition raises the observed error. These corrections were made during review. The code is unchanged.

## Reproduce the isolated check

With Docker and PowerShell, run from the repository root. Only use the supplied synthetic fixture and reviewed harness.

```powershell
docker pull r-base:4.4.2
if ($LASTEXITCODE -ne 0) { throw "Image pull failed" }
.\evaluation\n4\run_isolated.ps1 -RImage 'r-base:4.4.2' -Approved
```

The runner pins the local image ID for the run, disables networking, mounts the fixture directory read-only and runs as an unprivileged user. Limits are 1 CPU, 256 MiB, 64 PIDs and 30 seconds. Compare the printed image ID and hashes with the recorded run. Local raw logs include machine paths and are excluded from Git. This test covers one synthetic function. General generation quality remains unmeasured.
