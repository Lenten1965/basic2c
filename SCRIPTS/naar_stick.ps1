# BASIC2C -> USB-stick: alleen wat de nieuwe (Python-)programma's nodig hebben.
# Gebruik:  powershell -File SCRIPTS\naar_stick.ps1 [doelmap]   (standaard G:\BASIC2C)
param([string]$Doel = "G:\BASIC2C")
$Bron = Split-Path -Parent $PSScriptRoot
$Log = Join-Path $env:TEMP "basic2c_naar_stick.log"
"START $(Get-Date)" | Out-File $Log -Encoding utf8
function RC($van, $naar, [string[]]$extra) {
    robocopy $van $naar /MIR /R:1 /W:1 /NP /NFL /NDL /NJH /XJ @extra | Out-File $Log -Append -Encoding utf8
    "RC $LASTEXITCODE $naar" | Out-File $Log -Append -Encoding utf8
}
# Wat niet (meer) op de stick hoort
foreach ($w in "BASIC-2C Technical Reference Guide","CAT","CL","LIJSTEN","QR-Betaling","SRC","Wang Programmas","OUD","PDF") {
    $p = Join-Path $Doel $w; if (Test-Path $p) { Remove-Item $p -Recurse -Force; "weg: $w" | Out-File $Log -Append -Encoding utf8 }
}
foreach ($w in "wangtype.py","TXT2PROG.TXT","PROG2TXT.TXT") { Remove-Item (Join-Path $Doel $w) -Force -ErrorAction SilentlyContinue }
# Programma's en Python
RC "$Bron\PYTHON"    "$Doel\PYTHON"    @("/XD","cache","uitvoer","stations","__pycache__")
RC "$Bron\RUNTIME"   "$Doel\RUNTIME"   @("/XD","__pycache__")
RC "$Bron\WANGPRINT" "$Doel\WANGPRINT" @("/XD","__pycache__")
# Gegevens
RC "$Bron\BACKUP"    "$Doel\BACKUP"    @("/XF","PLAT66*")
RC "$Bron\EXPORT"    "$Doel\EXPORT"    @("/XD","SIM","/XF","*.LOG")
# Volledige SERVER2012-kopie (Alain, 9-12-2026): de Python-programma's lezen nu enkel UITGFACT,
# maar andere menu's (en global5) gebruiken ook de andere mappen van J:
# /E i.p.v. /MIR: PDF's die op de stick bewaard werden (LEVBON\PDF, WRKBON\PDF) blijven staan
robocopy "$Bron\SERVER2012" "$Doel\SERVER2012" /E /R:1 /W:1 /MT:8 /NP /NFL /NDL /NJH /XJ | Out-File $Log -Append -Encoding utf8
"RC $LASTEXITCODE $Doel\SERVER2012" | Out-File $Log -Append -Encoding utf8
# Installatie- en startscripts
New-Item -ItemType Directory -Force "$Doel\SCRIPTS" | Out-Null
Get-ChildItem "$Doel\SCRIPTS" -File | Where-Object Name -notin "installeer.ps1","installeer.sh","start.sh" | Remove-Item -Force
foreach ($f in "installeer.ps1","installeer.sh","start.sh") { Copy-Item "$Bron\SCRIPTS\$f" "$Doel\SCRIPTS\$f" -Force }
foreach ($f in "HANDLEIDING.html","HANDLEIDING.txt","INSTALLEER.bat","INSTALLEER.command","INSTALLEER.sh","START_BASIC2C.bat","BASIC2C_OP_DE_PI.bat","START_BASIC2C.command","START_BASIC2C.sh") { Copy-Item "$Bron\$f" "$Doel\$f" -Force }
"KLAAR $(Get-Date)" | Out-File $Log -Append -Encoding utf8
