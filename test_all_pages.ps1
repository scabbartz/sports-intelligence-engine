$pages = @(
    @{url='http://localhost:3000/'; desc='Home'},
    @{url='http://localhost:3000/athletes'; desc='Athletes List'},
    @{url='http://localhost:3000/athletes/new'; desc='New Athlete'},
    @{url='http://localhost:3000/sessions'; desc='Sessions List'},
    @{url='http://localhost:3000/sessions/new'; desc='NEW: Create Session'},
    @{url='http://localhost:3000/sessions/new?athlete_id=9fff9f74-e75b-46c8-8fba-8f877121ac61'; desc='NEW: Create Session (pre-filled)'},
    @{url='http://localhost:3000/assessments'; desc='Assessments'}
)

foreach ($p in $pages) {
    try {
        $r = Invoke-WebRequest -Uri $p.url -UseBasicParsing -TimeoutSec 20
        $title = ''
        if ($r.RawContent -match '<title>(.*?)</title>') { $title = $matches[1] }
        $hasCamera = $r.RawContent -match 'DSHOW' -or $r.RawContent -match 'detect' -or $r.RawContent -match 'Camera 0'
        $cameraNote = if ($hasCamera) { ' [camera UI present]' } else { '' }
        Write-Host "OK  $($p.desc)  ->  $($r.StatusCode)  |  $($r.RawContent.Length) bytes$cameraNote"
    } catch {
        Write-Host "FAIL $($p.desc) @ $($p.url)  ->  $($_.Exception.Message)"
    }
}
