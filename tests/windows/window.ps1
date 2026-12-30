# Opens ZeroDRAM.exe as the Explorer does, and looks at what somebody sees: tests/windows/window.ps1 FOLDER [PICTURES]
# -question: there is one model in the folder of the models, so the page has to open it, and it has to answer
param([string]$folder = 'made/ZeroDRAM', [string]$pictures = 'pictures', [switch]$question)
$ErrorActionPreference = 'Continue'
New-Item -ItemType Directory -Force $pictures | Out-Null
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
Add-Type @'
using System; using System.Collections.Generic; using System.Runtime.InteropServices; using System.Text;
public static class Screen2 {
    delegate bool Each(IntPtr w, IntPtr l);
    [DllImport("user32.dll")] static extern bool EnumWindows(Each f, IntPtr l);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr w);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetWindowText(IntPtr w, StringBuilder s, int n);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetClassName(IntPtr w, StringBuilder s, int n);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr w, out uint p);
    [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr w, uint m, IntPtr a, IntPtr b);
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    public struct Window { public IntPtr Handle; public string Title, Kind; public uint Process; }
    public static List<Window> All() {
        var o = new List<Window>();
        EnumWindows((w, l) => {
            var t = new StringBuilder(300); var c = new StringBuilder(300); uint p;
            if (!IsWindowVisible(w)) return true;
            GetWindowText(w, t, 300); GetClassName(w, c, 300); GetWindowThreadProcessId(w, out p);
            if (t.Length > 0) o.Add(new Window { Handle = w, Title = t.ToString(), Kind = c.ToString(), Process = p });
            return true;
        }, IntPtr.Zero);
        return o;
    }
}
'@
function Shot($name) {
    $b = [System.Windows.Forms.SystemInformation]::VirtualScreen
    $p = New-Object System.Drawing.Bitmap $b.Width, $b.Height
    $g = [System.Drawing.Graphics]::FromImage($p)
    try { $g.CopyFromScreen($b.Location, [System.Drawing.Point]::Empty, $b.Size); $p.Save("$((Resolve-Path $pictures).Path)\$name.png") } catch { "no picture: $_" }
}
$script:bad = 0
function Check($ok, $text) { if ($ok) { "ok     $text" } else { "WRONG  $text"; $script:bad++ } }
function After($seconds, $what) { # how long until it is so. Below zero: it never was
    $t = [Diagnostics.Stopwatch]::StartNew()
    while ($t.Elapsed.TotalSeconds -lt $seconds) { if (& $what) { return [math]::Round($t.Elapsed.TotalSeconds, 1) }; Start-Sleep -Milliseconds 100 }
    return -1
}
$page = 'http://127.0.0.1:47381'
$chats = { @([Screen2]::All() | Where-Object { $_.Kind -eq 'Chrome_WidgetWin_1' -and $_.Title -like '*ZeroDRAM' }) }
$programs = { @(Get-Process ZeroDRAM -ErrorAction SilentlyContinue) }
$exe = (Resolve-Path "$folder/ZeroDRAM.exe").Path
$shell = New-Object -ComObject Shell.Application
$before = @([Screen2]::All() | ForEach-Object { $_.Handle })

'-- opened, twice, since somebody cannot wait'
$icon = { @([Screen2]::All() | Where-Object { $_.Kind -eq 'Static' -and $_.Title -eq 'ZeroDRAM' }).Count }
$shell.ShellExecute($exe)
$t = After 5 $icon; Check ($t -ge 0) "its icon is there after $t s"; Shot 'icon'
$shell.ShellExecute($exe)
$t = After 60 { (& $chats).Count }; Check ($t -ge 0) "its window is there $t s later"
$t = After 5 { -not (& $icon) }; Check ($t -ge 0) 'the icon has gone'
$t = After 60 { (curl.exe -s -o NUL -w '%{http_code}' $page) -eq '200' }; Check ($t -ge 0) "the page answers $t s later"
Start-Sleep 6; Shot 'window'
[Screen2]::All() | Where-Object { $before -notcontains $_.Handle } | ForEach-Object { "       new: $($_.Title) | $($_.Kind) | $((Get-Process -Id $_.Process).Name)" }
Check (-not ([Screen2]::All() | Where-Object { $_.Kind -like '*Console*' -and $before -notcontains $_.Handle -or $_.Kind -eq 'CASCADIA_HOSTING_WINDOW_CLASS' -and $before -notcontains $_.Handle })) 'no window of text'

'-- opened again'
$shell.ShellExecute($exe); Start-Sleep 5
Check ((& $programs).Count -eq 1) 'it runs only once'
Check ((& $chats).Count -eq 1) 'and has one window'

if ($question) {
    '-- a question'
    $t = After 120 { (curl.exe -s "$page/engine" | ConvertFrom-Json).model }; Check ($t -ge 0) "the model is open after $t s"
    Shot 'model'
    '{"messages":[{"role":"user","content":"What is the capital of Italy? One word."}],"max_tokens":300,"stream":false}' | Set-Content question.json
    $a = curl.exe -s -H 'Content-Type: application/json' -d '@question.json' "$page/v1/chat/completions" | ConvertFrom-Json
    Check ($a.choices[0].message.content -match 'Rome') "the answer is $($a.choices[0].message.content)"
}

'-- a link to another site'
function Visit($link) { "{`"link`":`"$link`"}" | Set-Content link.json; curl.exe -s -o NUL -w '%{http_code}' -H 'Content-Type: application/json' -d '@link.json' "$page/visit" }
Check ((Visit 'file:///C:/Windows') -eq '400') 'files are no links'
$old = @([Screen2]::All() | ForEach-Object { $_.Handle })
$fresh = { @([Screen2]::All() | Where-Object { $old -notcontains $_.Handle -and $_.Title -notlike '*ZeroDRAM' }) }
Check ((Visit 'https://example.com/') -eq '200') 'the program takes it'
$t = After 30 { (& $fresh).Count }; Start-Sleep 4; Shot 'link'
Check ($t -ge 0) "another window is there after $t s: $((& $fresh | ForEach-Object { "$($_.Title) | $((Get-Process -Id $_.Process).Name)" }) -join ', ')"
$front = [Screen2]::GetForegroundWindow(); Check ((& $chats | ForEach-Object { $_.Handle }) -notcontains $front) 'and the chat is no longer in front'

'-- closed'
function Close-Chat { foreach ($w in & $chats) { [Screen2]::PostMessage($w.Handle, 16, [IntPtr]::Zero, [IntPtr]::Zero) | Out-Null } }
Close-Chat
$t = After 30 { -not (& $programs).Count }; Check ($t -ge 0) "the program has ended $t s after its window"
Shot 'closed'

'-- opened, closed, and opened at once again'
$shell.ShellExecute($exe); $t = After 60 { (& $chats).Count }; Check ($t -ge 0) "its window is there after $t s"
Start-Sleep 2; Close-Chat; After 5 { -not (& $chats).Count } | Out-Null
$shell.ShellExecute($exe); $t = After 60 { (& $chats).Count }; Check ($t -ge 0) "and again after $t s"
Start-Sleep 5; Shot 'again'
Check ((& $programs).Count -eq 1 -and (& $chats).Count -eq 1 -and (curl.exe -s -o NUL -w '%{http_code}' $page) -eq '200') 'it runs once, and the page answers'
Close-Chat; $t = After 30 { -not (& $programs).Count }; Check ($t -ge 0) "the program has ended $t s after its window"
if ($script:bad) { "$($script:bad) things are wrong"; exit 1 }
exit 0
