# Opens ZeroDRAM.exe as the Explorer does, and looks at what somebody sees: tests/windows/window.ps1 FOLDER [PICTURES]
# With a model in the folder of the models the program has to open it by itself and to answer.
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
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr w);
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

'-- opened'
$shell.ShellExecute($exe)
$t = After 60 { (& $chats).Count }; Check ($t -ge 0) "its window is there after $t s"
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
    Start-Sleep 3; $w = (& $chats)[0]; [Screen2]::SetForegroundWindow($w.Handle) | Out-Null; Start-Sleep 1
    [System.Windows.Forms.SendKeys]::SendWait('What is the capital of Italy? One word.{ENTER}')
    $t = After 120 { (curl.exe -s "$page/engine" | ConvertFrom-Json).work.tokens -gt 20 }; Check ($t -ge 0) "it writes after $t s"
    Start-Sleep 30; Shot 'answer'
}

'-- closed'
foreach ($w in & $chats) { [Screen2]::PostMessage($w.Handle, 16, [IntPtr]::Zero, [IntPtr]::Zero) | Out-Null }
$t = After 30 { -not (& $programs).Count }; Check ($t -ge 0) "the program has ended $t s after its window"
Shot 'closed'
Get-Process msedge -ErrorAction SilentlyContinue | Measure-Object | ForEach-Object { "       $($_.Count) processes of the browser are left" }
if ($script:bad) { "$($script:bad) things are wrong"; exit 1 }
exit 0
