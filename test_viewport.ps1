$sid = 'ad8878ff-52a8-45fb-9934-60c431041110'
$pages = @(
    @{url="http://localhost:3000/sessions/$sid"; desc='Session Detail (with viewport)'},
    @{url='http://localhost:3000/sessions/new?athlete_id=9fff9f74-e75b-46c8-8fba-8f877121ac61'; desc='Create Session'},
    @{url='http://localhost:3000/'; desc='Dashboard'}
)

foreach ($p in $pages) {
    try {
        $r = Invoke-WebRequest -Uri $p.url -UseBasicParsing -TimeoutSec 20
        $markers = @()
        if ($r.RawContent -match 'live-viewport|LiveSessionViewport|Calibrate|Start Recording|Stop Recording') { $markers += 'viewport' }
        if ($r.RawContent -match 'canvas|Canvas|WebSocket|ws://') { $markers += 'canvas' }
        $m = if ($markers.Count -gt 0) { " [$($markers -join ', ')]" } else { '' }
        Write-Host "OK  $($p.desc)  ->  $($r.StatusCode)  |  $($r.RawContent.Length)B$m"
    } catch {
        Write-Host "FAIL $($p.desc)  ->  $($_.Exception.Message)"
    }
}
