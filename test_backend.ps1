try {
    $r = Invoke-WebRequest -Uri 'http://localhost:8001/api/v1/health' -UseBasicParsing -TimeoutSec 5
    Write-Host "Health: $($r.StatusCode) - $($r.Content)"
} catch {
    Write-Host "Health FAIL: $($_.Exception.Message)"
}
try {
    $r = Invoke-WebRequest -Uri 'http://localhost:8001/api/v1/cameras/detect' -UseBasicParsing -TimeoutSec 5
    Write-Host "Cameras: $($r.StatusCode) - $($r.Content.Substring(0, [Math]::Min(200, $r.Content.Length)))"
} catch {
    Write-Host "Cameras FAIL: $($_.Exception.Message)"
}
