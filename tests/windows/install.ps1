# Installs a package with the install.ps1 of this repository, as somebody does who copies the line of the guide: tests/windows/install.ps1 ZeroDRAM-windows.zip
# Only for throw-away computers, since it changes the start menu and the path of the user.
param([string]$package = 'ZeroDRAM-windows.zip')
$bad = 0
function Check($ok, $text) { if ($ok) { "ok     $text" } else { "WRONG  $text"; $script:bad++ } }
function Answers($url) { (curl.exe -s -o NUL -w '%{http_code}' $url) -eq '200' }
function Until($what) { for ($i = 0; $i -lt 300; $i++) { if (& $what) { return $true }; Start-Sleep -Milliseconds 200 }; $false }

$there = "$env:TEMP\there"; New-Item -ItemType Directory -Force $there | Out-Null
Copy-Item $package "$there\ZeroDRAM-windows.zip"; Copy-Item "$PSScriptRoot\..\..\install.ps1" $there
function Sums($sum) { [IO.File]::WriteAllText("$there\SHA256SUMS", "$('0' * 64)  ZeroDRAM-mac.zip`n$sum  ZeroDRAM-windows.zip`n") }
$from = 'http://127.0.0.1:8123'; $env:ZERODRAM_FROM = $from
$server = Start-Process python "-m http.server 8123 --bind 127.0.0.1 -d `"$there`"" -PassThru -WindowStyle Hidden
Until { Answers "$from/install.ps1" } | Out-Null
function Install { powershell -NoProfile -ExecutionPolicy Restricted -Command "irm $from/install.ps1 | iex" 2>&1 | Out-String } # the PowerShell of Windows, where scripts may not run

$to = "$env:LOCALAPPDATA\Programs\ZeroDRAM"; $page = 'http://127.0.0.1:47381/'
Sums ('1' * 64); $said = Install
Check ($said -match 'not the one of the release' -and -not (Test-Path $to)) 'another file is refused'
Sums (Get-FileHash "$there\ZeroDRAM-windows.zip").Hash.ToLower(); $said = Install; $said.Trim()
Check ((Test-Path "$to\ZeroDRAM.exe") -and (& "$to\terminal\zerodram.exe" version)) 'it is in its folder'
Check (Test-Path "$([Environment]::GetFolderPath('Programs'))\ZeroDRAM.lnk") 'it is in the start menu'
Check (([Environment]::GetEnvironmentVariable('Path', 'User') -split ';') -contains "$to\terminal") 'zerodram is a command'
Check (-not (Get-Item "$to\ZeroDRAM.exe" -Stream Zone.Identifier -ErrorAction SilentlyContinue)) 'the file has no mark, so Windows does not warn'
Check (Until { Answers $page }) 'it was opened'
Check ((Install) -match 'is open') 'while it is open, it is not replaced'
Get-Process ZeroDRAM, msedge -ErrorAction SilentlyContinue | Stop-Process -Force; Start-Sleep 2
$path = [Environment]::GetEnvironmentVariable('Path', 'User'); Set-Content "$to\before.txt" 'the version from before'
Check ((Install) -match 'is in the start menu' -and -not (Test-Path "$to\before.txt")) 'the same line renews it'
Check ([Environment]::GetEnvironmentVariable('Path', 'User') -eq $path) 'the path has not changed again'
Check (-not (Test-Path "$to.new") -and -not (Test-Path "$to.old")) 'nothing is left'
Get-Process ZeroDRAM, msedge -ErrorAction SilentlyContinue | Stop-Process -Force; Stop-Process $server
if ($bad) { "$bad things are wrong"; exit 1 }
exit 0
