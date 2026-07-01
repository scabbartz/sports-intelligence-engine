# Check page content for real data
$checks = @(
    @{url='http://localhost:3000/athletes'; expect='Abhishek'},
    @{url='http://localhost:3000/sessions'; expect='squat_assessment'},
    @{url='http://localhost:3000/assessments'; expect='Balance Assessment'},
    @{url='http://localhost:3000/sessions/new?athlete_id=9fff9f74-e75b-46c8-8fba-8f877121ac61'; expect='Squat'},
    @{url='http://localhost:8001/api/v1/cameras/detect'; expect='DSHOW'}
)

foreach ($c in $checks) {
    try {
        $r = Invoke-WebRequest -Uri $c.url -UseBasicParsing -TimeoutSec 15
        $body = $r.RawContent
        $found = $body -match [regex]::Escape($c.expect)
        if ($found) {
            Write-Host "PASS $($c.url)  ->  found '$($c.expect)'"
        } else {
            $preview = $body.Substring(0, [Math]::Min(300, $body.Length))
            Write-Host "MISS $($c.url)  ->  '$($c.expect)' NOT found. Preview: $preview"
        }
    } catch {
        Write-Host "ERR  $($c.url)  ->  $($_.Exception.Message)"
    }
}

# Check session creation flow
Write-Host "`n=== Session Creation Test ==="
$body = '{"athlete_id":"9fff9f74-e75b-46c8-8fba-8f877121ac61","assessment_type":"squat_assessment","camera_indices":[0]}'
try {
    $r = Invoke-WebRequest -Uri 'http://localhost:8001/api/v1/pipeline/run' -Method POST -Body $body -ContentType 'application/json' -UseBasicParsing -TimeoutSec 15
    Write-Host "Pipeline run: $($r.StatusCode)"
    Write-Host $r.Content
} catch {
    Write-Host "Pipeline run FAIL: $($_.Exception.Message)"
}
