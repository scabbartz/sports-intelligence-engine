$pages = @('http://localhost:3000/', 'http://localhost:3000/sessions', 'http://localhost:3000/sessions/new')
foreach ($u in $pages) {
    try {
        $r = Invoke-WebRequest -Uri $u -UseBasicParsing -TimeoutSec 10
        $code = $r.StatusCode
        $len = $r.RawContent.Length
        Write-Host "OK  $u  ->  $code  |  $len bytes"
    } catch {
        Write-Host "FAIL $u  ->  $($_.Exception.Message)"
    }
}
