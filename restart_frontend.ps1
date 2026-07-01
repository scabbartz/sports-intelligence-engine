$pid = (Get-NetTCPConnection -LocalPort 3000 -State Listen -ErrorAction SilentlyContinue).OwningProcess
if ($pid) { Stop-Process -Id $pid -Force -ErrorAction SilentlyContinue; Start-Sleep 3 }
Set-Location 'C:\Users\Admin\Documents\Khelo Tech Projects\motion_capture\sie\frontend'
Start-Process powershell.exe -ArgumentList '-NoExit', '-Command', 'npx next dev --port 3000' -WindowStyle Minimized
Write-Host "Restarted"
