$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
docker info | Out-Null
if ($LASTEXITCODE -ne 0) { throw "Start Docker Desktop with Linux containers first." }
docker compose up -d --pull missing
if ($LASTEXITCODE -ne 0) { throw "Container startup failed." }
$binding = @(docker compose port gentactix 8080)
if ($LASTEXITCODE -ne 0 -or $binding.Count -ne 1) { throw "Could not determine the published GenTactix port." }
$published = [regex]::Match($binding[0].Trim(), '^\S+:([1-9][0-9]{0,4})$')
if (-not $published.Success -or ([int]$published.Groups[1].Value -gt 65535)) {
  throw "Could not determine the published GenTactix port. Check docker compose port gentactix 8080."
}
$port = $published.Groups[1].Value
$url = "http://localhost:$port"
for ($i=0; $i -lt 90; $i++) {
  try {
    $response = Invoke-RestMethod "$url/api/health"
    if ($response.status -eq "ok") {
      Write-Host "GenTactix: $url"
      Start-Process $url
      exit 0
    }
  } catch {}
  Start-Sleep -Seconds 2
}
docker compose logs --tail=80
throw "Startup timed out; inspect container logs."
