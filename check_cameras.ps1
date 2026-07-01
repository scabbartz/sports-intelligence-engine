try {
    $r = Invoke-WebRequest -Uri 'http://localhost:8001/api/v1/cameras/detect' -UseBasicParsing -TimeoutSec 10
    $data = $r.Content | ConvertFrom-Json
    Write-Host "Cameras found: $($data.count)"
    foreach ($cam in $data.cameras) {
        Write-Host "  Index $($cam.index): $($cam.name)  [$($cam.resolution) @ $($cam.fps)fps]"
    }
} catch {
    Write-Host "FAIL: $($_.Exception.Message)"
}
