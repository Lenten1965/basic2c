@echo off
cd /d C:\Users\adcom\Documents\BASIC2C\SRC\D52
findstr /I /C:"DATA LOAD DC OPEN" /C:"DATA SAVE DC OPEN" /C:"DATA LOAD DA" /C:"DATA SAVE DA" /C:"DATA LOAD BA" /C:"DATA SAVE BA" /C:"SELECT #" /C:"$DEVICE" *.TXT > C:\Users\adcom\Documents\BASIC2C\CAT\BESTANDSGEBRUIK.TXT
