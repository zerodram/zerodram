# Lets Microsoft Defender look at files, as strictly as it can and with its cloud: tests/windows/scan.ps1 FILE...
# Only for throw-away computers, since it changes the settings of the scanner.
$ErrorActionPreference = 'Continue'
$scanner = "$env:ProgramFiles\Windows Defender\MpCmdRun.exe"
# On a computer that has just started the scanner can be late.
for ($i = 0; $i -lt 30 -and -not (Get-MpComputerStatus -ErrorAction SilentlyContinue).AMServiceEnabled; $i++) { Start-Service WinDefend -ErrorAction SilentlyContinue; Start-Sleep 10 }
$out = (Get-MpPreference).ExclusionPath; if ($out) { Remove-MpPreference -ExclusionPath $out } # GitHub leaves out whole disks
Set-MpPreference -DisableRealtimeMonitoring $false -DisableIOAVProtection $false -DisableArchiveScanning $false -DisableBlockAtFirstSeen $false -MAPSReporting 2 -SubmitSamplesConsent 3 -CloudBlockLevel 2 -CloudExtendedTimeout 50 -PUAProtection 1
& $scanner -SignatureUpdate | Select-Object -Last 1
& $scanner -ValidateMapsConnection | Select-Object -Last 1
"signatures $((Get-MpComputerStatus).AntivirusSignatureVersion)"
$bad = 0
function Scan($file) { & $scanner -Scan -ScanType 3 -File $file -DisableRemediation | Where-Object { $_ -match 'Threat  |found' } | ForEach-Object { $_.Trim() }; $script:code = $LASTEXITCODE }
$test = "$env:TEMP\scan.txt" # the harmless file that every scanner has to find
try { [IO.File]::WriteAllText($test, 'X5O!P%@AP[4\PZX54(P^)7CC)7}$' + 'EICAR-STANDARD-' + 'ANTIVIRUS-TEST-FILE!$H+H*') } catch {}
Scan $test; if (-not $code) { 'the scanner does not work here'; $bad++ }
Remove-Item $test -Force -ErrorAction SilentlyContinue
foreach ($file in $args) { Scan (Resolve-Path $file).Path; if ($code) { $bad++ } }
exit $bad
