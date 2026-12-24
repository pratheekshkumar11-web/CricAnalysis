<#
.SYNOPSIS
    Runs an authorized, non-destructive OWASP ZAP Baseline scan strictly against local CricAnalysis.
.NOTES
    Never run this script against third-party systems without explicit written authorization.
    Requires Docker Desktop (or local ZAP installation) on the host machine.
#>
param(
    [string]$TargetUrl = "http://host.docker.internal:8000"
)

$ErrorActionPreference = "Stop"
if ($TargetUrl -notmatch "^http://(127\.0\.0\.1|localhost|host\.docker\.internal)(:\d+)?") {
    throw "Refusing to scan non-local target URL: $TargetUrl"
}

$ReportDir = Join-Path $PSScriptRoot "..\security_reports"
New-Item -ItemType Directory -Force -Path $ReportDir | Out-Null

if (Get-Command docker -ErrorAction SilentlyContinue) {
    Write-Host "Running OWASP ZAP baseline scan against $TargetUrl ..."
    docker run --rm -v "${ReportDir}:/zap/wrk:rw" ghcr.io/zaproxy/zaproxy:stable `
        zap-baseline.py -t $TargetUrl -r zap_baseline_report.html -J zap_baseline_report.json
    Write-Host "Reports saved to: $ReportDir"
} else {
    Write-Warning "Docker / OWASP ZAP is not installed on this machine."
    Write-Host "Install Docker Desktop (https://www.docker.com/products/docker-desktop/) or OWASP ZAP (https://www.zaproxy.org/download/) and re-run this script."
}
