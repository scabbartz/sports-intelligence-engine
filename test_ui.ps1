$pages = @(
    @{url='http://localhost:3000/'; desc='Dashboard'},
    @{url='http://localhost:3000/athletes'; desc='Athletes List'},
    @{url='http://localhost:3000/athletes/new'; desc='NEW: Create Athlete'},
    @{url='http://localhost:3000/athletes/9fff9f74-e75b-46c8-8fba-8f877121ac61'; desc='Athlete Detail'},
    @{url='http://localhost:3000/sessions'; desc='Sessions List'},
    @{url='http://localhost:3000/sessions/new'; desc='NEW: Create Session'},
    @{url='http://localhost:3000/sessions/new?athlete_id=9fff9f74-e75b-46c8-8fba-8f877121ac61'; desc='Create Session (pre-filled)'},
    @{url='http://localhost:3000/assessments'; desc='Assessments'}
)

foreach ($p in $pages) {
    try {
        $r = Invoke-WebRequest -Uri $p.url -UseBasicParsing -TimeoutSec 25
        $title = ''
        if ($r.RawContent -match '<title>(.*?)</title>') { $title = $matches[1] }
        $size = $r.RawContent.Length
        $markers = @()
        if ($r.RawContent -match 'StatusBadge') { $markers += 'components' }
        if ($r.RawContent -match 'DSHOW|Camera 0|camera.*detect') { $markers += 'camera' }
        $markerStr = if ($markers.Count -gt 0) { " [$($markers -join ', ')]" } else { '' }
        Write-Host "OK  $($p.desc)  ->  $($r.StatusCode)  |  ${size}B$markerStr"
    } catch {
        $msg = $_.Exception.Message
        if ($msg.Length -gt 80) { $msg = $msg.Substring(0, 80) + '...' }
        Write-Host "FAIL $($p.desc)  ->  $msg"
    }
}
