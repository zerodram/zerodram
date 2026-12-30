# Installs the newest ZeroDRAM for Windows, or renews it. Without the rights of an administrator.
#
#   irm https://raw.githubusercontent.com/zerodram/zerodram/main/install.ps1 | iex
#
# It loads one file of https://github.com/zerodram/zerodram/releases/latest, compares it with the checksums there, puts it into
# %LOCALAPPDATA%\Programs\ZeroDRAM, makes an entry in the start menu, and opens it. zerodram is a command in every new terminal then.
# Models and chats stay as they are. To remove it, delete this folder and the entry.
# ZERODRAM_APPS: another folder, and nothing else happens. ZERODRAM_FROM: another address for the files.
& { # nothing happens before the last line is here
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue' # the PowerShell of Windows loads ten times slower with it
    $from = if ($env:ZERODRAM_FROM) { $env:ZERODRAM_FROM } else { 'https://github.com/zerodram/zerodram/releases/latest/download' }
    $to = Join-Path $(if ($env:ZERODRAM_APPS) { $env:ZERODRAM_APPS } else { "$env:LOCALAPPDATA\Programs" }) 'ZeroDRAM'
    $new = "$to.new"; $old = "$to.old"; $file = 'ZeroDRAM-windows.zip'
    function Remove($folder) { if (Test-Path $folder) { Remove-Item $folder -Recurse -Force } }
    function Move($a, $b) { # a virus scanner may still be reading
        for ($i = 0; ; $i++) { try { return Move-Item $a $b } catch { if ($i -gt 20) { throw }; Start-Sleep -Milliseconds 500 } }
    }
    try {
        if ([Environment]::OSVersion.Version.Major -lt 10 -or -not [Environment]::Is64BitOperatingSystem) { throw 'ZeroDRAM needs Windows 10 or 11 with 64 bits.' }
        if (Get-Process ZeroDRAM -ErrorAction SilentlyContinue | Where-Object { "$($_.Path)" -like "$to\*" }) { throw 'ZeroDRAM is open. Please close it, then start this again.' }
        [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
        Remove $new; Remove $old
        New-Item -ItemType Directory -Force $new | Out-Null
        Write-Host "Loading $file"
        foreach ($f in $file, 'SHA256SUMS') { Invoke-WebRequest "$from/$f" -OutFile "$new\$f" -UseBasicParsing }
        # Without commands that are scripts themselves: a new Windows does not let them run.
        $want = Get-Content "$new\SHA256SUMS" | ForEach-Object { $sum, $name = $_ -split '\s+'; if ($name -eq $file) { $sum } }
        $all = [IO.File]::OpenRead("$new\$file")
        try { $sum = [BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash($all)) -replace '-' } finally { $all.Dispose() }
        if (-not $want -or $sum -ne $want) { throw 'The file is not the one of the release. Nothing has changed. Please try it again.' }
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        [IO.Compression.ZipFile]::ExtractToDirectory("$new\$file", "$new\all")
        $version = & "$new\all\ZeroDRAM\terminal\zerodram.exe" version
        if (-not $version) { throw 'The program does not run here. Nothing has changed.' }
        if (Test-Path $to) { Move $to $old }
        try { Move "$new\all\ZeroDRAM" $to } catch { if (Test-Path $old) { Move $old $to }; throw }
        if ($env:ZERODRAM_APPS) { return Write-Host "$version is in $to" }
        $entry = (New-Object -ComObject WScript.Shell).CreateShortcut("$([Environment]::GetFolderPath('Programs'))\ZeroDRAM.lnk")
        $entry.TargetPath = "$to\ZeroDRAM.exe"; $entry.WorkingDirectory = $to; $entry.Save()
        $key = [Microsoft.Win32.Registry]::CurrentUser.CreateSubKey('Environment') # as it is written there, so that names in it stay names
        $path = "$($key.GetValue('Path', '', 'DoNotExpandEnvironmentNames'))"
        if (($path -split ';') -notcontains "$to\terminal") {
            $key.SetValue('Path', (@($path.TrimEnd(';'), "$to\terminal") -ne '' -join ';'), 'ExpandString')
            [Environment]::SetEnvironmentVariable('ZERODRAM_NEW', '1', 'User'); [Environment]::SetEnvironmentVariable('ZERODRAM_NEW', $null, 'User') # tells the other programs
        }
        $key.Dispose()
        Write-Host "$version is in the start menu. In a new terminal, zerodram is a command."
        Start-Process "$to\ZeroDRAM.exe"
    } catch {
        Write-Host $_.Exception.Message -ForegroundColor Red
    } finally {
        foreach ($f in $new, $old) { try { Remove $f } catch {} }
    }
}
