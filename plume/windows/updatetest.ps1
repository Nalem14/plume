# The Windows installer over an installed Plume (CI, every build): whatever happens, Plume still starts.
# On 17/12 an update emptied _internal, met a file still held and gave up: « No module named 'ornis_local' ».
# Usage: updatetest.ps1 -Old <published setup.exe> -New <setup.exe just built>
param([string]$Old, [string]$New)
$ErrorActionPreference = 'Stop'
$app = "$env:LOCALAPPDATA\Programs\Plume"
$module = "$app\_internal\orneos\ornis_local.py"
$versionFile = "$app\_internal\orneos-plume\plume_core\__init__.py"
$script:bad = 0

function Check($label, $ok) {
    if ($ok) { Write-Host "ok   $label" } else { Write-Host "FAIL $label"; $script:bad++ }
}
function Setup($exe, $log) {
    $p = Start-Process -FilePath $exe -PassThru -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/CURRENTUSER', "/LOG=$env:TEMP\$log"
    if (-not $p.WaitForExit(300000)) { $p.Kill(); Write-Host 'FAIL the installer hangs'; $script:bad++; return -1 }
    return $p.ExitCode
}
function Version { if (Test-Path $versionFile) { [regex]::Match((Get-Content -Raw $versionFile), 'VERSION = "([^"]+)"').Groups[1].Value } else { '' } }
function Starts {
    $report = "$env:TEMP\selftest.txt"
    Remove-Item $report -ErrorAction SilentlyContinue
    $p = Start-Process -PassThru -FilePath "$app\Plume.exe" -ArgumentList "--self-test=$report"
    if (-not $p.WaitForExit(180000)) { $p.Kill(); return $false }
    return (Test-Path $report) -and -not (Select-String -Quiet -Path $report -Pattern 'FAIL')
}
# Readable, not deletable, held by another process: Inno's Restart Manager kills whoever holds a .dll (held from here,
# it killed this very script, with exit code 0). It does not look at the .pyd files: those stay held.
function Hold($path) {
    $p = Start-Process -PassThru -WindowStyle Hidden -FilePath powershell -ArgumentList '-NoProfile', '-Command',
        "`"`$f = [IO.File]::Open('$path', 'Open', 'Read', 'Read'); Start-Sleep 900`""
    Start-Sleep 6
    $free = $true
    try { [IO.File]::Open($path, 'Open', 'ReadWrite', 'None').Close() } catch { $free = $false }
    Check "the file is held ($(Split-Path -Leaf $path))" (-not $free -and -not $p.HasExited)
    return $p
}
function Release($p) { if (-not $p.HasExited) { $p.Kill(); $p.WaitForExit() } }

Check 'the published version installs' ((Setup $Old 'old.log') -eq 0)
$before = Version
Check "it starts ($before)" (Starts)

# the published installer with a file held: what happened to the customer (told, not a failure)
$held = Hold "$app\_internal\_ssl.pyd"
$code = Setup $Old 'held-old.log'
Release $held
Write-Host "---- published installer, a file held: exit $code, ornis_local.py there: $(Test-Path $module)"
Check 'the new installer repairs it' ((Setup $New 'repair.log') -eq 0)
$after = Version
Check "it starts ($after)" (Starts)

# the new one with a file held: refused, and Plume as it was
Set-Content "$app\_internal\marker.txt" 'before'
$held = Hold "$app\_internal\_ssl.pyd"
$code = Setup $New 'held-new.log'
Release $held
Check "a file held: the installer gives up (exit $code)" ($code -ne 0)
Check 'nothing was removed' ((Test-Path $module) -and (Test-Path "$app\_internal\marker.txt") -and (Test-Path "$app\Plume.exe"))
Check 'Plume still starts' (Starts)

# Plume left running
$p = Start-Process -PassThru -FilePath "$app\Plume.exe"
Start-Sleep 8
Write-Host "---- Plume running: $(-not $p.HasExited)"
Check 'Plume left running: it installs' ((Setup $New 'running.log') -eq 0)
Check 'the files of the version before are gone' (-not (Test-Path "$app\_internal\marker.txt") -and -not (Test-Path "$app\_internal.old") -and -not (Test-Path "$app\Plume.exe.old"))
Check 'Plume starts' (Starts)

# cut short (power, shutdown): the version before aside, half of the new one
Rename-Item "$app\_internal" '_internal.old'
Rename-Item "$app\Plume.exe" 'Plume.exe.old'
New-Item -ItemType Directory "$app\_internal" | Out-Null
Set-Content "$app\_internal\half.txt" 'half'
Check 'after an install cut short: it installs' ((Setup $New 'cut.log') -eq 0)
Check 'nothing left of it' (-not (Test-Path "$app\_internal\half.txt") -and -not (Test-Path "$app\_internal.old"))
Check 'Plume starts again' (Starts)

# the update that goes in unseen (updater.py): Plume starts again in the tray only; asked for, with its window
function Relaunched($switches) {
    $p = Start-Process -FilePath $New -PassThru -ArgumentList (@('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/CURRENTUSER') + $switches)
    if (-not $p.WaitForExit(300000)) { $p.Kill(); return 'the installer hangs' }
    $line = ''
    for ($i = 0; $i -lt 20 -and -not $line; $i++) {
        Start-Sleep 1
        $line = (Get-CimInstance Win32_Process -Filter "Name='Plume.exe'" | Select-Object -First 1).CommandLine
    }
    Get-Process Plume -ErrorAction SilentlyContinue | Stop-Process -Force
    Start-Sleep 2
    return "$line"
}
$line = Relaunched @('/RELAUNCH', '/BACKGROUND')
Check "unseen: Plume starts again in the tray ($line)" ($line -like '*Plume.exe*--background*')
$line = Relaunched @('/RELAUNCH')
Check "asked for: Plume starts again with its window ($line)" ($line -like '*Plume.exe*' -and $line -notlike '*--background*')

if ($script:bad) { Get-Content "$env:TEMP\held-new.log", "$env:TEMP\running.log" -Tail 40 -ErrorAction SilentlyContinue }
Write-Host "updatetest: all the checks ran, $($script:bad) failed"
exit $script:bad
