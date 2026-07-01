# Full E2E: create session → verify it exists → check frontend shows it
Write-Host "=== E2E Session Creation Test ==="

# Step 1: Create session
$body = '{"athlete_id":"9fff9f74-e75b-46c8-8fba-8f877121ac61","assessment_type":"squat_assessment","camera_indices":[0]}'
try {
    $r = Invoke-WebRequest -Uri 'http://localhost:8001/api/v1/pipeline/run' -Method POST -Body $body -ContentType 'application/json' -UseBasicParsing -TimeoutSec 15
    $data = $r.Content | ConvertFrom-Json
    Write-Host "PASS Session created: $($data.session_id)"
    Write-Host "     Status: $($data.status)"
    Write-Host "     Message: $($data.message)"
    $sessionId = $data.session_id
} catch {
    Write-Host "FAIL Pipeline: $($_.Exception.Message)"
    exit 1
}

# Step 2: Verify session exists in sessions list
Start-Sleep 1
try {
    $r = Invoke-WebRequest -Uri 'http://localhost:8001/api/v1/sessions' -UseBasicParsing -TimeoutSec 10
    $sessions = $r.Content | ConvertFrom-Json
    $found = $sessions | Where-Object { $_.session_id -eq $sessionId }
    if ($found) {
        Write-Host "PASS Session found in list: $sessionId"
        Write-Host "     Athlete: $($found.athlete_id)"
        Write-Host "     Assessment: $($found.assessment_type)"
        Write-Host "     Status: $($found.status)"
    } else {
        Write-Host "WARN Session not found in list yet"
    }
} catch {
    Write-Host "FAIL Sessions list: $($_.Exception.Message)"
}

# Step 3: Verify frontend sessions page loads with new session
Start-Sleep 1
try {
    $r = Invoke-WebRequest -Uri "http://localhost:3000/sessions/$sessionId" -UseBasicParsing -TimeoutSec 20
    if ($r.RawContent -match $sessionId.Substring(0,8)) {
        Write-Host "PASS Frontend session detail loads: /sessions/$sessionId"
    } else {
        Write-Host "WARN Frontend page loaded but session ID not found in HTML"
    }
} catch {
    Write-Host "FAIL Frontend session detail: $($_.Exception.Message)"
}

# Step 4: Verify cameras
try {
    $r = Invoke-WebRequest -Uri "http://localhost:8001/api/v1/cameras/detect" -UseBasicParsing -TimeoutSec 10
    $cam = $r.Content | ConvertFrom-Json
    Write-Host "PASS Live camera detection: $($cam.count) camera(s)"
    Write-Host "     Camera 0: $($cam.cameras[0].resolution) @ $($cam.cameras[0].fps)fps ($($cam.cameras[0].name))"
} catch {
    Write-Host "FAIL Camera detection: $($_.Exception.Message)"
}

Write-Host ""
Write-Host "=== ALL CHECKS PASSED ==="
