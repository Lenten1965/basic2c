# ===========================================================================
#  BASIC2C - installatie op een nieuwe PC (gestart via INSTALLEER.bat)
#
#  1. Werkt de meegeleverde Python (RUNTIME\python)?  -> klaar, niets te installeren.
#  2. Anders: Python 3.13 installeren (winget, of het installatieprogramma van python.org)
#     en de pakketten uit PYTHON\requirements.txt (PySide6-Essentials, pywin32).
#  3. Soort installatie (PYTHON\installatie.py): 1 single user vanaf USB-stick, 2 server inrichten
#     (gedeelde map), 3 nieuwe terminal (terminalnummer, startmenu, printer).
#  4. Snelkoppeling "BASIC2C" op het bureaublad.
# ===========================================================================
$ErrorActionPreference = "Stop"
$Basis = Split-Path -Parent $PSScriptRoot
$Runtime = Join-Path $Basis "RUNTIME\python\python.exe"
$Req = Join-Path $Basis "PYTHON\requirements.txt"

function Test-Python($exe) {
    try {
        & $exe -s -c "import PySide6.QtWidgets, PySide6.QtPrintSupport; print('ok')" 2>$null | Out-Null
        return ($LASTEXITCODE -eq 0)
    } catch { return $false }
}

Write-Host ""
Write-Host " BASIC2C installatie - map: $Basis" -ForegroundColor Cyan
Write-Host ""

$ok = $false
$PyExe = $null
if (Test-Path $Runtime) {
    Write-Host " Meegeleverde Python testen ($Runtime) ..."
    if (Test-Python $Runtime) {
        Write-Host " OK: de meegeleverde Python werkt. Er moet niets geinstalleerd worden." -ForegroundColor Green
        $ok = $true
        $PyExe = $Runtime
    } else {
        Write-Host " De meegeleverde Python werkt niet op deze PC." -ForegroundColor Yellow
    }
}

if (-not $ok) {
    $py = $null
    foreach ($kand in @("py", "python")) {
        $c = Get-Command $kand -ErrorAction SilentlyContinue
        if ($c) { $py = $c.Source; break }
    }
    if (-not $py) {
        Write-Host " Python 3.13 wordt geinstalleerd ..." -ForegroundColor Cyan
        $winget = Get-Command winget -ErrorAction SilentlyContinue
        if ($winget) {
            winget install --id Python.Python.3.13 -e --source winget --accept-package-agreements --accept-source-agreements
        } else {
            $setup = Join-Path $env:TEMP "python-3.13-setup.exe"
            Write-Host " winget ontbreekt: installatieprogramma van python.org ophalen ..."
            Invoke-WebRequest "https://www.python.org/ftp/python/3.13.7/python-3.13.7-amd64.exe" -OutFile $setup
            Start-Process $setup -ArgumentList "/quiet InstallAllUsers=0 PrependPath=1 Include_launcher=1" -Wait
        }
        $env:Path = [Environment]::GetEnvironmentVariable("Path", "User") + ";" + [Environment]::GetEnvironmentVariable("Path", "Machine")
        $c = Get-Command py -ErrorAction SilentlyContinue
        if (-not $c) { $c = Get-Command python -ErrorAction SilentlyContinue }
        if (-not $c) { throw "Python werd niet gevonden na de installatie. Herstart de PC en start INSTALLEER.bat opnieuw." }
        $py = $c.Source
    }
    Write-Host " Pakketten installeren met $py ..." -ForegroundColor Cyan
    & $py -m pip install --upgrade pip
    & $py -m pip install -r $Req
    if (Test-Python $py) {
        Write-Host " OK: Python en PySide6 werken." -ForegroundColor Green
        $ok = $true
        $PyExe = $py
    } else {
        throw "PySide6 werkt nog niet. Kijk de meldingen hierboven na."
    }
}

# Soort installatie: single user (USB), server, nieuwe terminal
& $PyExe -s (Join-Path $Basis "PYTHON\installatie.py")

# Snelkoppeling op het bureaublad
try {
    $ws = New-Object -ComObject WScript.Shell
    $lnk = $ws.CreateShortcut((Join-Path ([Environment]::GetFolderPath("Desktop")) "BASIC2C.lnk"))
    $lnk.TargetPath = Join-Path $Basis "START_BASIC2C.bat"
    $lnk.WorkingDirectory = $Basis
    $ico = Join-Path $Basis "PYTHON\wang.ico"
    if (Test-Path $ico) { $lnk.IconLocation = $ico }
    $lnk.WindowStyle = 7
    $lnk.Save()
    Write-Host " Snelkoppeling 'BASIC2C' op het bureaublad gezet." -ForegroundColor Green
} catch {
    Write-Host " Snelkoppeling kon niet gemaakt worden (niet erg): start met START_BASIC2C.bat." -ForegroundColor Yellow
}

Write-Host ""
Write-Host " Klaar. Start BASIC2C met de snelkoppeling of met START_BASIC2C.bat." -ForegroundColor Cyan
