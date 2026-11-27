$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$ConfigFile = Join-Path $PSScriptRoot "kind-config.yaml"

Write-Host "Checking Docker..."

docker info | Out-Null

if ($LASTEXITCODE -ne 0) {
    throw "Docker is not running."
}

Write-Host "Checking existing kind clusters..."

$clusters = kind get clusters

if ($clusters -contains "sre-lab") {
    Write-Host "Cluster sre-lab already exists."
    exit 0
}

Write-Host "Creating Kubernetes cluster sre-lab..."

kind create cluster `
    --config $ConfigFile `
    --name sre-lab `
    --wait 5m

if ($LASTEXITCODE -ne 0) {
    throw "Cluster creation failed."
}

Write-Host "Cluster sre-lab created successfully."
