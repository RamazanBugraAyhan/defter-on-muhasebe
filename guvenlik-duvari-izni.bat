@echo off
chcp 65001 >nul
rem Defter: yerel agdaki telefonlarin 8000 numarali porta baglanmasina izin verir.
rem Yalnizca ev/ofis agi adreslerine (192.168.x, 10.x, 172.16-31.x) acilir, internete acilmaz.
net session >nul 2>&1
if errorlevel 1 (
  echo Bu dosyaya sag tiklayip "Yonetici olarak calistir" secin.
  pause
  exit /b 1
)
echo Python icin daha once olusmus ENGELLEME kurallari kaldiriliyor...
powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-NetFirewallRule -Direction Inbound -Action Block -ErrorAction SilentlyContinue | Where-Object { ($_ | Get-NetFirewallApplicationFilter).Program -like *python* } | ForEach-Object { Write-Host (  kaldirildi:  + $_.DisplayName); Remove-NetFirewallRule -InputObject $_ }"
netsh advfirewall firewall delete rule name="Defter 8000" >nul 2>&1
netsh advfirewall firewall add rule name="Defter 8000" dir=in action=allow protocol=TCP localport=8000 remoteip=10.0.0.0/8,172.16.0.0/12,192.168.0.0/16 profile=any
echo.
echo Izin eklendi (Ozel ve Ortak aglarin ikisinde de gecerli).
echo Simdi telefonda-ac.bat dosyasini calistirin.
pause
