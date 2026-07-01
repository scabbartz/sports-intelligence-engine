$conns = Get-NetTCPConnection -LocalPort 3000 -ErrorAction SilentlyContinue
if ($conns) {
    $conns | Select-Object LocalAddress, LocalPort, State, OwningProcess | Format-Table
    $pids = $conns | Where-Object { $_.State -eq 'Listen' } | Select-Object -ExpandProperty OwningProcess -Unique
    foreach ($pid in $pids) {
        Write-Host "Killing PID $pid..."
        Stop-Process -Id $pid -Force -ErrorAction SilentlyContinue
    }
} else {
    Write-Host "No connections on port 3000"
}
Start-Sleep 2
netstat -ano | findstr ':3000'
