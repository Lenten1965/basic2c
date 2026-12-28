@echo off
rem ==========================================================================
rem  BASIC2C - vanuit "BASIC2C Pi" (de webversie) afdrukken op de printers van DEZE PC
rem
rem  Dubbelklikken, een keer per PC en per Windows-gebruiker. Geen beheerdersrechten nodig.
rem  Daarna in BASIC2C Pi bovenaan LOKALE PRINTERS aanvinken.
rem  Dit ene bestand volstaat; de map BASIC2C en Python zijn op die PC niet nodig.
rem  Wel nodig: WANGprint, dat er al staat op elke PC waar global5 op werkt.
rem
rem  Ander adres:  BASIC2C_LOKAAL_AFDRUKKEN.bat http://ADRES-VAN-DE-PI:8000/BASIC2C/
rem  Weer weg:     BASIC2C_LOKAAL_AFDRUKKEN.bat WEG
rem ==========================================================================
setlocal
set "SLEUTEL=HKCU\Software\Classes\basic2cprint"
if /i "%~1"=="WEG" (
    reg delete "%SLEUTEL%" /f >nul 2>nul
    echo  Het afdrukken vanuit BASIC2C Pi is op deze PC uitgezet.
    goto einde
)
set "ADRES=%~1"
if not defined ADRES set "ADRES=https://hs-adcom.giradns.com/BASIC2C/"
set "DOEL=%LocalAppData%\BASIC2C"
set "BRON=%~f0"
if not exist "%DOEL%" mkdir "%DOEL%"

rem het printprogramma (PowerShell) staat onderaan in dit bestand
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; $t=[IO.File]::ReadAllText($env:BRON); $i=$t.LastIndexOf('#==PRINTPROGRAMMA=='); [IO.File]::WriteAllText((Join-Path $env:DOEL 'basic2cprint.ps1'),$t.Substring($i)); [IO.File]::WriteAllText((Join-Path $env:DOEL 'adres.txt'),$env:ADRES.TrimEnd('/')+'/')"
if errorlevel 1 (
    echo.
    echo  Installeren is niet gelukt in %DOEL%
    goto einde
)
rem link-type basic2cprint: enkel voor deze gebruiker (zoals bckassa: van de QR-betaling)
reg add "%SLEUTEL%" /ve /d "URL:BASIC2C afdrukken" /f >nul
reg add "%SLEUTEL%" /v "URL Protocol" /d "" /f >nul
reg add "%SLEUTEL%\shell\open\command" /ve /d "powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File \"%DOEL%\basic2cprint.ps1\" \"%%1\"" /f >nul
if errorlevel 1 (
    echo.
    echo  Installeren is niet gelukt: Windows kent de link basic2cprint: niet.
    goto einde
)

echo.
echo  Klaar. Printers van deze PC:
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%DOEL%\basic2cprint.ps1" TEST
echo.
echo  Vink nu in BASIC2C Pi bovenaan LOKALE PRINTERS aan. Vraagt de browser of hij
echo  "BASIC2C afdrukken" of PowerShell mag openen: vink ALTIJD TOESTAAN aan en kies OPENEN.

:einde
echo.
if not defined STIL pause
exit /b

#==PRINTPROGRAMMA==
# basic2cprint.ps1 - drukt een afdruk van BASIC2C Pi af met WANGprint op een printer van deze pc.
# Windows start dit script voor de link  basic2cprint:<sleutel>  (gemaakt door BASIC2C_LOKAAL_AFDRUKKEN.bat).
# Het haalt enkel afdrukken op van het adres in adres.txt, en geeft WANGprint enkel de argumenten hieronder.
param([string]$Link)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$hier = Split-Path -Parent $MyInvocation.MyCommand.Path
$log = Join-Path $hier 'afdrukken.log'
Add-Type -AssemblyName System.Drawing
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

function Schrijf($tekst) {
    try {
        if ((Test-Path $log) -and (Get-Item $log).Length -gt 500KB) { Remove-Item $log }
        Add-Content -Path $log -Value ('{0:yyyy-MM-dd HH:mm:ss} {1}' -f (Get-Date), $tekst) -Encoding UTF8
    } catch { }
}

function Printers { @([System.Drawing.Printing.PrinterSettings]::InstalledPrinters | ForEach-Object { [string]$_ }) }

function WangPrint {
    foreach ($m in @($env:ProgramFiles, ${env:ProgramFiles(x86)})) {
        if ($m) {
            $p = Join-Path $m 'Dhollander\WANGprint\WANGprint.exe'
            if (Test-Path $p) { return $p }
        }
    }
    return $null
}

function DrukAf($bestand, $opties) {
    # geeft de printernaam terug, of een fout
    $exe = WangPrint
    if (-not $exe) { throw 'WANGprint.exe NIET GEVONDEN OP DEZE PC' }
    $printer = $null
    $arg = @($(if ($bestand.Contains(' ')) { '"' + $bestand + '"' } else { $bestand }))
    foreach ($o in $opties) {
        if ($o -match '^/pn=([^"]{1,200})$') {
            $naam = $Matches[1]
            # WANGprint neemt de laatste printer waarvan de naam zo begint; bestaat er geen, dan niet afdrukken
            $printer = Printers | Where-Object { $_.StartsWith($naam, [StringComparison]::Ordinal) } | Select-Object -Last 1
            if (-not $printer) { throw "PRINTER $naam NIET GEVONDEN OP DEZE PC" }
        } elseif ($o -notmatch '^/(k=\d{1,2}|f=\d{1,2}|p=\d{1,3}|LC|LS|A3)$') {
            throw "ONBEKENDE OPDRACHT $o"
        }
        if ($o.Contains(' ')) { $arg += '"' + $o + '"' } else { $arg += $o }
    }
    if (-not $printer) { throw 'GEEN PRINTER OPGEGEVEN' }
    $p = Start-Process -FilePath $exe -ArgumentList ($arg -join ' ') -WorkingDirectory $druk -PassThru
    $null = $p.Handle
    if ($p.WaitForExit(120000) -and $p.ExitCode -ne 0) { throw "WANGprint STOPTE MET FOUT $($p.ExitCode)" }
    return $printer
}

if ($Link -eq 'TEST') {
    foreach ($p in Printers) { Write-Host "    $p" }
    if (-not (WangPrint)) {
        Write-Host ''
        Write-Host '  LET OP: WANGprint.exe staat niet op deze PC. Zonder WANGprint kan er niet afgedrukt worden.'
    }
    exit 0
}

$sleutel = ($Link -replace '^basic2cprint:/*', '').Trim('/')
$druk = Join-Path $hier 'druk'
$adres = ''
try {
    $adres = [IO.File]::ReadAllText((Join-Path $hier 'adres.txt')).Trim()
    if (-not (Test-Path $druk)) { New-Item -ItemType Directory -Path $druk | Out-Null }
    Get-ChildItem $druk -Filter *.TXT | Where-Object { $_.LastWriteTime -lt (Get-Date).AddDays(-7) } | Remove-Item
} catch { Schrijf "FOUT: $_" }

while ($sleutel -match '^[A-Za-z0-9_-]{20,64}$') {
    $url = $adres + 'druk/' + $sleutel
    $naam = ''
    try {
        $tijdelijk = Join-Path $druk ($sleutel + '.TXT')
        $r = Invoke-WebRequest -Uri $url -OutFile $tijdelijk -PassThru -UseBasicParsing -TimeoutSec 60
        $m = [string]$r.Headers['X-Druk'] | ConvertFrom-Json
    } catch {
        Schrijf "OPHALEN MISLUKT: $_"
        exit 1
    }
    try {
        if ($m.soort -eq 'printers') {
            Remove-Item $tijdelijk
            $ok = [bool](WangPrint)
            if ($ok) { $tekst = '' } else { $tekst = 'WANGprint.exe NIET GEVONDEN OP DEZE PC' }
        } else {
            $naam = [string]$m.naam -replace '[^A-Za-z0-9_.-]', '_'
            $bestand = Join-Path $druk $naam
            Move-Item $tijdelijk $bestand -Force
            $tekst = DrukAf $bestand @($m.args)
            $ok = $true
        }
    } catch {
        $ok = $false
        $tekst = [string]$_.Exception.Message
    }
    Schrijf "$naam $(if ($ok) { 'OK' } else { 'FOUT' }) $tekst"
    try {
        $inhoud = @{ ok = $ok; melding = $tekst; printers = @(Printers) } | ConvertTo-Json -Compress
        $r = Invoke-WebRequest -Uri $url -Method Post -Body ([Text.Encoding]::UTF8.GetBytes($inhoud)) -ContentType 'application/json' -UseBasicParsing -TimeoutSec 60
        $sleutel = if ($r.Content -is [byte[]]) { [Text.Encoding]::ASCII.GetString($r.Content) } else { [string]$r.Content }
    } catch {
        Schrijf "MELDEN MISLUKT: $_"
        exit 1
    }
}
