# Run from ordinary local PowerShell only AFTER approving the exact candidate.
# Supply an already available trusted image containing Rscript; no pull or build here.
param([Parameter(Mandatory=$true)][string]$RImage,[switch]$Approved)
$ErrorActionPreference='Stop'
if (-not $Approved) { throw 'Explicit isolation approval is required.' }
$dir=(Resolve-Path -LiteralPath $PSScriptRoot).Path
$candidate=Join-Path $dir 'candidate.R'
$expected='e22fcb9d25da5414175cda5fdf7954a14ba23c64000557382d5e21ff1810b647'
if ((Get-FileHash -LiteralPath $candidate -Algorithm SHA256).Hash.ToLower() -ne $expected) { throw 'Candidate hash mismatch.' }
$imageId = docker image inspect --format '{{.Id}}' $RImage
if ($LASTEXITCODE -ne 0 -or -not $imageId) { throw 'Approved local R image unavailable; do not pull automatically.' }
$name='rmc-n4-gate-check-'+[Guid]::NewGuid().ToString('N').Substring(0,8)
$args=@('run','--rm','--pull','never','--name',$name,'--network','none','--env','RMC_STATIC_ONLY=0','--read-only','--tmpfs','/tmp:rw,size=32m','--memory','256m','--cpus','1','--pids-limit','64','--user','65534:65534','--mount',('type=bind,source='+$dir+',target=/eval,readonly'),'--entrypoint','Rscript',$imageId,'--vanilla','/eval/test_gate.R','/eval/candidate.R')
# Windows command-line quoting for arguments with spaces; no shell interpolation.
$psi=New-Object Diagnostics.ProcessStartInfo
$psi.FileName='docker'
$psi.Arguments=($args | ForEach-Object { if ($_ -match '[\s"]') { '"' + $_.Replace('"','\"') + '"' } else { $_ } }) -join ' '
$psi.UseShellExecute=$false
$psi.RedirectStandardOutput=$true
$psi.RedirectStandardError=$true
$psi.CreateNoWindow=$true
$watch=[Diagnostics.Stopwatch]::StartNew()
$proc=[Diagnostics.Process]::Start($psi)
$out=$proc.StandardOutput.ReadToEndAsync()
$err=$proc.StandardError.ReadToEndAsync()
$finished=$proc.WaitForExit(30000)
if (-not $finished) {
  # Only the unique test container allocated by this invocation.
  docker stop --time 1 $name 2>$null | Out-Null
  if (-not $proc.HasExited) { $proc.Kill() }
  $proc.WaitForExit()
}
$watch.Stop()
$record=[ordered]@{test_id='N4-fixed-gate';timestamp=(Get-Date).ToUniversalTime().ToString('o');candidate_sha256=$expected;test_sha256=(Get-FileHash -LiteralPath (Join-Path $dir 'test_gate.R') -Algorithm SHA256).Hash.ToLower();image_id=$imageId;command_args=$args;timeout_seconds=30;timed_out=(-not $finished);exit_code=$proc.ExitCode;elapsed_ms=$watch.ElapsedMilliseconds;stdout=$out.GetAwaiter().GetResult();stderr=$err.GetAwaiter().GetResult()}
$record.status=if ($finished -and $proc.ExitCode -eq 0 -and $record.stdout -match 'STATIC_AST\s+PASS' -and ([regex]::Matches($record.stdout,'(?m)\tPASS\r?$').Count -eq 10)) {'runtime_pass'} else {'failed_or_blocked'}
$stamp=(Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssfffZ')
$dest=Join-Path $dir "isolated-result-$stamp.json"
$record | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $dest -Encoding UTF8
$record | ConvertTo-Json -Depth 5
