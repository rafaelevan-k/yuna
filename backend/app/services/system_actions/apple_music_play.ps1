# Putar satu lagu di aplikasi Apple Music (Windows) lewat UI Automation.
# Halaman album/lagu harus sudah dibuka (link musics://). Skrip ini menunggu baris lagunya muncul,
# membuka menu "More" baris itu, lalu memilih 'Play "<judul>"' — cara yang sama dengan klik manual.
# Judul dibaca dari env YUNA_TRACK. Exit 0 = lagunya benar-benar diputar.
param([int]$WaitSeconds = 20)
$ErrorActionPreference = 'Stop'
$title = $env:YUNA_TRACK
if (-not $title) { exit 2 }

Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
$A = [System.Windows.Automation.AutomationElement]
$TS = [System.Windows.Automation.TreeScope]
$Invoke = [System.Windows.Automation.InvokePattern]::Pattern
function Cond($prop, $value) { New-Object System.Windows.Automation.PropertyCondition($prop, $value) }

$rowPattern = '^Track \d+ ' + [regex]::Escape($title) + ' '
$listItem = Cond $A::ControlTypeProperty ([System.Windows.Automation.ControlType]::ListItem)
$deadline = (Get-Date).AddSeconds($WaitSeconds)
$proc = $null; $root = $null; $row = $null
while ((Get-Date) -lt $deadline -and -not $row) {
    try {
        $proc = Get-Process AppleMusic -ErrorAction SilentlyContinue | Where-Object MainWindowHandle -ne 0 | Select-Object -First 1
        if ($proc) {
            $root = $A::FromHandle($proc.MainWindowHandle)
            $row = $root.FindAll($TS::Descendants, $listItem) | Where-Object { $_.Current.Name -match $rowPattern } | Select-Object -First 1
        }
    } catch { $row = $null }
    if (-not $row) { Start-Sleep -Milliseconds 500 }
}
if (-not $row) { exit 3 }

$more = $row.FindFirst($TS::Descendants, (Cond $A::NameProperty 'More'))
if (-not $more) { exit 4 }
$more.GetCurrentPattern($Invoke).Invoke()

# Menu pop-up = jendela top-level terpisah milik proses yang sama.
$menuItem = Cond $A::ControlTypeProperty ([System.Windows.Automation.ControlType]::MenuItem)
$playItem = '^Play\s*[' + [char]0x201C + '"]'   # 'Play “Judul”', bukan 'Play Next'
$hit = $null
for ($i = 0; $i -lt 10 -and -not $hit; $i++) {
    Start-Sleep -Milliseconds 300
    foreach ($top in $A::RootElement.FindAll($TS::Children, [System.Windows.Automation.Condition]::TrueCondition)) {
        if ($top.Current.ProcessId -ne $proc.Id) { continue }
        $hit = $top.FindAll($TS::Descendants, $menuItem) | Where-Object { $_.Current.Name -match $playItem } | Select-Object -First 1
        if ($hit) { break }
    }
}
if (-not $hit) { exit 5 }
$hit.GetCurrentPattern($Invoke).Invoke()

# Pastikan benar-benar diputar: tombol transport berubah jadi "Pause".
$transport = $root.FindFirst($TS::Descendants, (Cond $A::AutomationIdProperty 'TransportControl_PlayPauseStop'))
for ($i = 0; $i -lt 16; $i++) {
    Start-Sleep -Milliseconds 250
    if ($transport -and $transport.Current.Name -eq 'Pause') { exit 0 }
}
exit 6
