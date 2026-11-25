# Ish stolida "Sado" yorlig'ini yaratadi
$root = Split-Path -Parent $PSScriptRoot
$desk = [Environment]::GetFolderPath('Desktop')
$ws = New-Object -ComObject WScript.Shell
$lnk = $ws.CreateShortcut("$desk\Sado.lnk")
$lnk.TargetPath = "$root\.venv\Scripts\pythonw.exe"
$lnk.Arguments = "-m sado app"
$lnk.WorkingDirectory = $root
$lnk.IconLocation = "$root\assets\sado.ico,0"
$lnk.Description = "Sado - lab harakatidan ovoz (lokal, internetsiz)"
$lnk.Save()
Copy-Item "$desk\Sado.lnk" "$root\Sado.lnk" -Force
Write-Host "Yorliq: $desk\Sado.lnk"
