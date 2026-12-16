# Start the CricAnalysis Next.js frontend in development mode
$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location (Join-Path $RepoRoot "frontend")
npm run dev
