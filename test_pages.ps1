$pages = @('/', '/athletes', '/athletes/new', '/sessions', '/sessions/new', '/assessments', '/sessions/new?athlete_id=9fff9f74-e75b-46c8-8fba-8f877121ac61')
foreach ($p in $pages) {
    try {
        $r = Invoke-WebRequest -Uri "http://localhost:3000$p" -UseBasicParsing -TimeoutSec 20
        $title = ""
        if ($r.RawContent -match '<title>(.*?)</title>') { $title = $matches[1] }
        Write-Host "OK  $p  ->  $($r.StatusCode)  |  $($r.RawContent.Length) bytes  |  $title"
    } catch {
        Write-Host "FAIL $p  ->  $($_.Exception.Message)"
    }
}
