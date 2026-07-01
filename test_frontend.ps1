$pages = @('/', '/athletes', '/athletes/new', '/sessions', '/sessions/new', '/assessments', '/sessions/new?athlete_id=9fff9f74-e75b-46c8-8fba-8f877121ac61')
foreach ($p in $pages) {
    try {
        $r = Invoke-WebRequest -Uri "http://localhost:3000$p" -UseBasicParsing -TimeoutSec 15
        Write-Host "OK  $p  ->  $($r.StatusCode)  |  $($r.RawContent.Length) bytes"
    } catch {
        Write-Host "FAIL $p  ->  $($_.Exception.Message)"
    }
}

# Backend API check
Write-Host "`n=== Backend API ==="
$apiRoutes = @('health', 'athletes', 'assessments', 'sessions', 'cameras/detect')
foreach ($route in $apiRoutes) {
    try {
        $r = Invoke-WebRequest -Uri "http://localhost:8001/api/v1/$route" -UseBasicParsing -TimeoutSec 10
        Write-Host "OK  /api/v1/$route  ->  $($r.StatusCode)"
    } catch {
        Write-Host "FAIL /api/v1/$route  ->  $($_.Exception.Message)"
    }
}
